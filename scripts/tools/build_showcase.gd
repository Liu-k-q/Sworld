extends SceneTree
## 一次性：把 assets/models 里的低多边形资产按 1 米网格摆成一个观察场景，
## 叠在 test_ground 上（自带 45° 相机 / 天空 / 平行光 / 角色）。
##
## 用脚本生成而不是手写 .tscn：GLB 的实例化引用与 owner 链手写极易错，
## 交给引擎自己写（见 AGENTS.md 里 pack() 的 owner 规则）。
##
## ⚠️ pack() 是**快照**语义，不是引用。
## 它会把 test_ground.tscn 整棵内联进产物（连它内部的地面 ShaderMaterial 参数都复制一份）。
## 后果：**改过 test_ground.tscn 之后必须重跑这个脚本**，否则 showcase.tscn 里还是旧参数。
## 踩过一次 —— 改了地面配色但画面没变，查了半天才发现是这里。
##
## 跑法：
##   godot_console.exe --headless --path . --script res://scripts/tools/build_showcase.gd

const LEVEL := "res://scenes/levels/test_ground.tscn"
const OUT := "res://scenes/levels/showcase.tscn"
## 广角版本：地形起伏必须从广角才看得出来（游戏视角只看得到 24 米，跨不到半个丘）
const OUT_WIDE := "res://scenes/levels/showcase_wide.tscn"
const MODEL_DIR := "res://assets/models"

## 摆放表：模型名 -> [[x, z], ...]。坐标都是 1 米网格的整数格点，
## 与 grid_ground.gdshader 的 cell_size=1.0 对齐。
## 密度是调过的：第一版塞了 40 多棵树，画面变成「一片树冠」，读不出这是个建造游戏。
## 参考游戏的构图是「开阔地面 + 一栋建筑 + 四周有树」，所以中间必须留空。
const LAYOUT := {
	"tree_oak_01": [[-6, -4], [3, 8], [-12, -2]],
	"tree_oak_02": [[-5, -7], [8, 4], [-10, 6]],
	"tree_oak_03": [[8, 6], [-8, 2], [13, -4]],
	"tree_pine_01": [[9, -3], [-7, -4], [5, 10], [-12, 5]],
	"tree_pine_02": [[6, 7], [10, 0], [-3, -11]],
	"rock_01": [[-3, 3], [6, -3], [-8, -1], [9, 9]],
	"rock_02": [[-2, 4], [4, -5], [10, -1], [0, -6], [-11, 8]],
}

## 地基平台：4x4 底座 + 居中 2x2 抬升。
## 为什么不做「3 层」：之前那版三层是 4x4 / 2x4 / 2x2，叠出来是一道**脊**而不是台阶，
## 看起来像建模事故。同心两层读起来才是「有意的台子」。
## 只做一层时它平贴在地面上，45 度俯视下读起来像块地毯 —— 必须有可见的立面。
## 整数格点 => 每块占地 [-0.5, +0.5]，正好无缝拼接；放在玩家右前方不挡出生点。
const FOUNDATION_HEIGHT := 0.19
const FOUNDATION_LAYERS := [
	[[2, -2], [3, -2], [4, -2], [5, -2],
	 [2, -1], [3, -1], [4, -1], [5, -1],
	 [2, 0], [3, 0], [4, 0], [5, 0],
	 [2, 1], [3, 1], [4, 1], [5, 1]],
	[[3, -1], [4, -1],
	 [3, 0], [4, 0]],
]

## 地表杂物。**靠材质做不出「地面不是一张平面」——必须有真实几何。**
##
## ⚠️ 必须交给运行时构建（ClutterScatter），不能烘进这个场景：
##   `pack()` 不保存 MultiMesh 的实例数据，几百个实例会整段丢失且不报错。
##   详见 scripts/components/clutter_scatter.gd 顶部说明。
const CLUTTER_SCRIPT := "res://scripts/components/clutter_scatter.gd"
## [模型名, 数量, 最小缩放, 最大缩放, 种子]
const CLUTTER := [
	["grass_tuft", 2000, 1.1, 2.4, 11],
	["pebble_01", 300, 0.8, 1.8, 23],
]

## 撒布范围（以原点为中心的正方形边长，米）。
## 要覆盖广角视图（正交视野 64 时约看到 90 米地面），否则广角里只有中心一小块有草。
const CLUTTER_AREA := 90.0

## 不撒杂物的区域。Rect2 的 x/y 对应世界 x/z。
## 地台与出生点周围要留空，否则草会长在地板和脸上。
const CLUTTER_KEEPOUT := [
	Rect2(1.0, -3.0, 5.0, 5.0),
	Rect2(-2.0, -2.0, 4.0, 4.0),
]

## 地形节点。所有摆件都要贴到地面上，否则树会长在半空或埋进山里。
var _terrain: Node = null


func _initialize() -> void:
	print("=== 生成观察场景 ===")
	var level_scene: PackedScene = load(LEVEL)
	if level_scene == null:
		push_error("载入 %s 失败" % LEVEL)
		quit(1)
		return

	var root: Node3D = level_scene.instantiate()
	root.name = "Showcase"

	_terrain = root.get_node_or_null("Terrain")
	if _terrain == null:
		push_error("关卡里没有 Terrain 节点，摆件会全部落在 y=0")
	else:
		print("  地形已就位")

	var placed: int = 0
	for model_name in LAYOUT:
		var scene: PackedScene = _load_model(model_name)
		if scene == null:
			continue
		for cell in LAYOUT[model_name]:
			var inst: Node3D = scene.instantiate()
			inst.name = "%s_%d_%d" % [model_name, cell[0], cell[1]]
			inst.position = Vector3(float(cell[0]), _ground_y(float(cell[0]), float(cell[1])),
					float(cell[1]))
			# 让重复实例朝向不同，避免一眼看出是克隆体
			inst.rotation_degrees = Vector3(0.0, float((cell[0] * 47 + cell[1] * 29) % 360), 0.0)
			root.add_child(inst)
			inst.owner = root
			placed += 1

	var found_scene: PackedScene = _load_model("foundation_1x1")
	if found_scene != null:
		for i in FOUNDATION_LAYERS.size():
			placed += _place_tiles(root, found_scene, FOUNDATION_LAYERS[i],
					FOUNDATION_HEIGHT * float(i))

	placed += _add_clutter(root)

	# 出两个版本：游戏内视角看手感，广角看地形。
	var cam: Camera3D = root.get_node_or_null("Camera")
	var ok: bool = _save_variant(root, OUT, cam, 17.0)
	if not _save_variant(root, OUT_WIDE, cam, 64.0):
		ok = false
	root.free()
	if not ok:
		quit(1)
		return
	print("已摆放 %d 个资产实例 -> %s / %s" % [placed, OUT, OUT_WIDE])
	print("=== 完成 ===")
	quit(0)


## 用同一棵树写出一份场景，只改正交视野大小。
func _save_variant(root: Node3D, path: String, cam: Camera3D, ortho: float) -> bool:
	if cam != null:
		cam.set("ortho_size", ortho)
	var packed := PackedScene.new()
	var err: int = packed.pack(root)
	if err != OK:
		push_error("pack 失败: %s" % error_string(err))
		return false
	err = ResourceSaver.save(packed, path)
	if err != OK:
		push_error("保存失败 %s: %s" % [path, error_string(err)])
		return false
	print("  已写出 %s（正交视野 %.0f）" % [path, ortho])
	return true


func _load_model(model_name: String) -> PackedScene:
	var path: String = "%s/%s.glb" % [MODEL_DIR, model_name]
	if not ResourceLoader.exists(path):
		push_error("模型不存在: %s（先跑一次 --import）" % path)
		return null
	var scene: PackedScene = load(path)
	if scene == null:
		push_error("载入失败: %s" % path)
	return scene


## 把一批格点铺成地基。y 用来叠楼层。
func _place_tiles(root: Node3D, scene: PackedScene, cells: Array, y: float) -> int:
	var n: int = 0
	for cell in cells:
		var cx: int = int(cell[0])
		var cz: int = int(cell[1])
		var tile: Node3D = scene.instantiate()
		tile.name = "foundation_%d_%d_y%d" % [cx, cz, int(round(y * 100.0))]
		tile.position = Vector3(float(cx), _ground_y(float(cx), float(cz)) + y, float(cz))
		root.add_child(tile)
		tile.owner = root
		n += 1
	return n


## 世界坐标处的地面高度。没有地形时退回 0。
## ⚠️ M2 会需要更讲究的处理：相邻格若高度不同，地基之间会出现台阶与缝。
## 现在这块地台落在出生点的压平区里（半径 10 米内高度恒为 0），所以是平的。
func _ground_y(x: float, z: float) -> float:
	if _terrain == null:
		return 0.0
	return float(_terrain.call("height_at", x, z))


## 挂上杂物散布器。所有散布逻辑都在 clutter_scatter.gd 里，运行时执行。
func _add_clutter(root: Node3D) -> int:
	var script: GDScript = load(CLUTTER_SCRIPT) as GDScript
	if script == null:
		push_error("载入 %s 失败" % CLUTTER_SCRIPT)
		return 0

	var keepout: Array[Rect2] = []
	for r in CLUTTER_KEEPOUT:
		keepout.append(r as Rect2)

	var total: int = 0
	for spec in CLUTTER:
		var model_name: String = str(spec[0])
		var n := Node3D.new()
		n.name = "Clutter_" + model_name
		n.set_script(script)
		# 用 set() 而不是点号：这些属性来自运行时挂上的脚本，静态类型系统看不到
		# （同 AGENTS.md「不使用 class_name」那一条）
		n.set("model_path", "res://assets/models/%s.glb" % model_name)
		n.set("count", int(spec[1]))
		n.set("area", CLUTTER_AREA)
		n.set("scale_min", float(spec[2]))
		n.set("scale_max", float(spec[3]))
		n.set("instance_seed", int(spec[4]))
		n.set("keepout", keepout)
		root.add_child(n)
		n.owner = root
		total += int(spec[1])
		print("  杂物 %-12s x%d（运行时构建）" % [model_name, int(spec[1])])
	return total

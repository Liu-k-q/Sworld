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
const MODEL_DIR := "res://assets/models"

## 摆放表：模型名 -> [[x, z], ...]。坐标都是 1 米网格的整数格点，
## 与 grid_ground.gdshader 的 cell_size=1.0 对齐。
const LAYOUT := {
	"tree_oak_01": [[-5, -4], [-7, 1]],
	"tree_oak_02": [[-4, -6], [6, 3]],
	"tree_oak_03": [[7, 4], [-8, 2]],
	"tree_pine_01": [[8, -2], [-6, -3]],
	"tree_pine_02": [[5, 6], [9, 0]],
	"rock_01": [[-3, 3], [6, -3], [1, 6]],
	"rock_02": [[-2, 4], [4, -5], [10, -1], [-8, -1]],
}

## 3×3 地基平台铺在这些格点上（整数格点 => 每块占地 [-0.5, +0.5]，正好无缝拼接）
const FOUNDATION_CELLS := [[2, -1], [3, -1], [4, -1], [2, 0], [3, 0], [4, 0], [2, 1], [3, 1], [4, 1]]


func _initialize() -> void:
	print("=== 生成观察场景 ===")
	var level_scene: PackedScene = load(LEVEL)
	if level_scene == null:
		push_error("载入 %s 失败" % LEVEL)
		quit(1)
		return

	var root: Node3D = level_scene.instantiate()
	root.name = "Showcase"

	var placed: int = 0
	for model_name in LAYOUT:
		var scene: PackedScene = _load_model(model_name)
		if scene == null:
			continue
		for cell in LAYOUT[model_name]:
			var inst: Node3D = scene.instantiate()
			inst.name = "%s_%d_%d" % [model_name, cell[0], cell[1]]
			inst.position = Vector3(float(cell[0]), 0.0, float(cell[1]))
			# 让重复实例朝向不同，避免一眼看出是克隆体
			inst.rotation_degrees = Vector3(0.0, float((cell[0] * 47 + cell[1] * 29) % 360), 0.0)
			root.add_child(inst)
			inst.owner = root
			placed += 1

	var found_scene: PackedScene = _load_model("foundation_1x1")
	if found_scene != null:
		for cell in FOUNDATION_CELLS:
			var tile: Node3D = found_scene.instantiate()
			tile.name = "foundation_%d_%d" % [cell[0], cell[1]]
			tile.position = Vector3(float(cell[0]), 0.0, float(cell[1]))
			root.add_child(tile)
			tile.owner = root
			placed += 1

	# 相机稍微拉远一点，把整片景物收进来
	var cam: Camera3D = root.get_node_or_null("Camera")
	if cam != null:
		cam.set("ortho_size", 16.0)

	var packed := PackedScene.new()
	var err: int = packed.pack(root)
	if err != OK:
		push_error("pack 失败: %s" % error_string(err))
		root.free()
		quit(1)
		return
	err = ResourceSaver.save(packed, OUT)
	root.free()
	if err != OK:
		push_error("保存失败: %s" % error_string(err))
		quit(1)
		return
	print("已摆放 %d 个资产实例 -> %s" % [placed, OUT])
	print("=== 完成 ===")
	quit(0)


func _load_model(model_name: String) -> PackedScene:
	var path: String = "%s/%s.glb" % [MODEL_DIR, model_name]
	if not ResourceLoader.exists(path):
		push_error("模型不存在: %s（先跑一次 --import）" % path)
		return null
	var scene: PackedScene = load(path)
	if scene == null:
		push_error("载入失败: %s" % path)
	return scene

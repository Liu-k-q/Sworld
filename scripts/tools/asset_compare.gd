extends Node
## 素材对比台：把一批候选模型按网格摆好，用**游戏自己的相机与光照**渲染成一张图。
##
## 为什么不能只看素材包的官方宣传图：
##   宣传图用的是作者自己的镜头和打光。决定「这批素材能不能用」的是
##   **它在我们的光照与视角下长什么样**，以及它与现有资产的风格是否一致。
##   经验：参考游戏的美常常来自它的镜头，换个镜头就完全不是那回事。
##
## 做法：
##   1. 扫若干目录里所有 .glb / .gltf，按「目录名/文件名」排序
##   2. 逐个实例化，按 AABB **归一化到同一高度**（否则大小不一的模型没法比风格）
##   3. 铺成居中网格，摆到地形上；**正中那一格留给玩家**当比例尺，不放模型
##   4. 等若干帧后截图，并打印「格子序号 -> 模型名」清单供标注用
##
## 跑法：
##   godot_console.exe --path . res://scenes/tools/asset_compare.tscn -- \
##       <目录[,目录...]> <输出png> [正交视野（省略=自动）]

const WAIT_FRAMES := 30
const TARGET_SIZE := 3.2        ## 归一化目标：最大边长（米）
const SPACING := 4.5            ## 格子间距（米）
const MARGIN := 2.0             ## 视野外扩（米）
## 45 度俯角下，屏幕垂直方向对应的地面纵深 ≈ ortho_size × 1.41
const DEPTH_PER_ORTHO := 1.41

var _dirs: Array[String] = []
var _out: String = "user://compare.png"
var _ortho: float = 0.0         ## <=0 = 自动
var _frames: int = 0
var _done: bool = false
var _placed: Array[String] = []
var _cols: int = 1
var _rows: int = 1

var _terrain: Node = null
var _acc: AABB
var _acc_started: bool = false


func _ready() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	if args.size() > 0:
		for d in args[0].split(",", false):
			_dirs.append(d.strip_edges())
	if args.size() > 1:
		_out = args[1]
	if args.size() > 2 and args[2].strip_edges() != "":
		_ortho = float(args[2])

	_terrain = _find_terrain()
	_place_all()
	print("[compare] 共 %d 个模型，%d 列 x %d 行，输出 %s" % [_placed.size(), _cols, _rows, _out])


func _process(_delta: float) -> void:
	if _done:
		return
	_frames += 1
	if _frames == 1:
		_apply_ortho()
	if _frames < WAIT_FRAMES:
		return
	_done = true
	var tex: ViewportTexture = get_viewport().get_texture()
	if tex == null:
		print("[compare] FAIL: 取不到 viewport texture")
		get_tree().quit(1)
		return
	var img: Image = tex.get_image()
	if img == null:
		print("[compare] FAIL: 取不到图像")
		get_tree().quit(1)
		return
	var err: int = img.save_png(_out)
	if err != OK:
		print("[compare] FAIL: save_png -> %s" % error_string(err))
		get_tree().quit(1)
		return
	print("[compare] OK %dx%d -> %s" % [img.get_width(), img.get_height(),
			ProjectSettings.globalize_path(_out)])
	get_tree().quit(0)


# ---------------------------------------------------------------- 摆放

func _collect() -> Array[String]:
	## 返回 "显示名|完整路径" 的列表。显示名带目录前缀，便于辨认来源。
	var out: Array[String] = []
	for dir in _dirs:
		var d := DirAccess.open(dir)
		if d == null:
			push_error("[compare] 打不开目录: %s" % dir)
			continue
		var files: Array[String] = []
		for f in d.get_files():
			var low := f.to_lower()
			if low.ends_with(".glb") or low.ends_with(".gltf"):
				files.append(f)
		files.sort()
		for f in files:
			out.append(f.get_basename() + "|" + dir.path_join(f))
	return out


func _place_all() -> void:
	var all: Array[String] = _collect()
	if all.is_empty():
		push_error("[compare] 一个模型都没找到: %s" % str(_dirs))
		return

	# 列数取奇数：正中留一格给玩家当比例尺，否则玩家会挡住一个模型
	var cols: int = int(ceil(sqrt(float(all.size()))))
	if cols % 2 == 0:
		cols += 1
	_cols = cols
	_rows = int(ceil(float(all.size()) / float(cols)))
	if _rows % 2 == 0:
		_rows += 1
	var center_idx: int = (_rows / 2) * _cols + (_cols / 2)

	var host := Node3D.new()
	host.name = "Candidates"
	add_child(host)

	for i in all.size():
		var parts: PackedStringArray = all[i].split("|", false)
		var slot: int = i if i < center_idx else i + 1   # 跳过正中那一格
		var col: int = slot % _cols
		var row: int = slot / _cols
		var x: float = (float(col) - float(_cols - 1) * 0.5) * SPACING
		var z: float = (float(row) - float(_rows - 1) * 0.5) * SPACING

		var ps: PackedScene = load(parts[1])
		if ps == null:
			push_error("[compare] 载入失败: %s" % parts[1])
			continue
		var inst: Node3D = ps.instantiate()
		host.add_child(inst)          # 先入树，AABB 才量得准
		inst.position = Vector3(x, 0.0, z)
		_normalize(inst)
		inst.position.y = _ground_y(x, z)
		_placed.append(parts[0])
		print("  [%2d] r%d c%d  %s" % [i, row, col, parts[0]])


## 按 AABB 把模型缩放到统一大小。
##
## ⚠️ 归一化基准必须取**最大边长**，不能取高度。
##   实测踩过：桥、栅栏、石板这类扁平件高度只有几厘米，按高度归一化会放大几十倍，
##   整张对比图被几块巨大的板子占满，什么也看不出来。
##   用最大边长对「高瘦的树」和「扁平的地砖」都成立。
##
## 归一化本身是刻意的：不同素材包原始尺寸差很多（有的按米、有的按厘米），
## 不归一化的话图上只能看出「谁大谁小」，看不出风格。
func _normalize(inst: Node3D) -> void:
	var box: AABB = _subtree_aabb(inst)
	var longest: float = maxf(box.size.x, maxf(box.size.y, box.size.z))
	if longest < 0.001:
		print("      WARN: %s 量不到尺寸，跳过归一化" % inst.name)
		return
	var k: float = TARGET_SIZE / longest
	inst.scale = Vector3(k, k, k)


## 整棵子树的包围盒，在 **inst 自己的局部空间**里。
## 用累加器而不是返回值：GDScript 没有 out 参数，递归里靠返回值拼 AABB 会写得很绕。
func _subtree_aabb(inst: Node3D) -> AABB:
	_acc = AABB()
	_acc_started = false
	for c in inst.get_children():
		_walk_aabb(c, Transform3D.IDENTITY)
	return _acc


func _walk_aabb(n: Node, parent_xf: Transform3D) -> void:
	var here: Transform3D = parent_xf
	if n is Node3D:
		here = parent_xf * (n as Node3D).transform
	if n is VisualInstance3D:
		var b: AABB = (n as VisualInstance3D).get_aabb()
		b = here * b
		if _acc_started:
			_acc = _acc.merge(b)
		else:
			_acc = b
			_acc_started = true
	for c in n.get_children():
		_walk_aabb(c, here)


# ---------------------------------------------------------------- 地形 / 相机

func _ground_y(x: float, z: float) -> float:
	if _terrain == null:
		return 0.0
	return float(_terrain.call("height_at", x, z))


func _find_terrain() -> Node:
	# 从自己往下找，而不是从 get_parent() 开始 —— 后者的终点是场景树的根（Window）
	return _deep_terrain(self)


func _deep_terrain(n: Node) -> Node:
	if String(n.name) == "Terrain" and n.has_method("height_at"):
		return n
	for c in n.get_children():
		var r: Node = _deep_terrain(c)
		if r != null:
			return r
	return null


func _apply_ortho() -> void:
	var cam: Camera3D = get_viewport().get_camera_3d()
	if cam == null:
		print("[compare] WARN: 没有活动相机")
		return
	var want: float = _ortho
	if want <= 0.0:
		# 两个方向都要装得下，取大的那个
		var need_depth: float = float(_rows) * SPACING + MARGIN * 2.0
		var need_width: float = float(_cols) * SPACING + MARGIN * 2.0
		var vp := get_viewport().get_visible_rect().size
		var aspect: float = vp.x / max(1.0, vp.y)
		want = maxf(need_depth / DEPTH_PER_ORTHO, need_width / aspect)
		want = ceilf(want)
	if cam.has_method("set_zoom"):
		# 相机会跟随玩家（在原点），网格也以原点为中心，所以能框住
		cam.call("set_zoom", want)
	else:
		cam.size = want
	print("[compare] 相机正交视野 = %.1f" % cam.size)

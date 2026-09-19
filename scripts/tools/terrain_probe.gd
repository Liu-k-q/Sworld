extends Node
## 地形候选探针：用**真实高程图**重建关卡并截图，供人工比较。
##
## 为什么不能在 Python 里看山体阴影就定案：
##   山体阴影只反映「坡度方向」，看不出我们的 45° 正交视角下的剪影、
##   看不出地形着色器（草/土/岩按高度与坡度混合）的效果、
##   也看不出树木与地形的比例关系。
##   实测经验：素材/地形的官图或二维预览几乎总会骗人，必须在游戏相机里看。
##
## 为什么先设属性再入树：
##   `_ready()` 在节点**入树时**才跑，而地形是在 `_ready()` 里按导出参数构建的。
##   先 `add_child` 再改 `heightmap` 已经晚了 —— 建出来的还是默认噪声地形。
##
## 跑法：
##   godot_console.exe --path . res://scenes/tools/terrain_probe.tscn -- \
##       <高程图路径> <base高程> <高度跨度> <输出png> [正交视野]

var _heightmap_path: String = ""
var _base_elev: float = 0.0
var _height_range: float = 20.0
var _out: String = "user://terrain_probe.png"
var _ortho: float = 0.0
var _frames: int = 0
var _done: bool = false
var _cam: Camera3D = null


func _ready() -> void:
	var a: PackedStringArray = OS.get_cmdline_user_args()
	if a.size() > 0:
		_heightmap_path = a[0].strip_edges()
	if a.size() > 1:
		_base_elev = float(a[1])
	if a.size() > 2:
		_height_range = float(a[2])
	if a.size() > 3:
		_out = a[3].strip_edges()
	if a.size() > 4 and a[4].strip_edges() != "":
		_ortho = float(a[4])

	var ps: PackedScene = load("res://scenes/levels/level_01.tscn")
	if ps == null:
		push_error("[probe] 载入 level_01 失败")
		get_tree().quit(1)
		return
	var root: Node = ps.instantiate()

	var t: Node = _find_terrain(root)
	if t == null:
		push_error("[probe] 场景里没有 Terrain 节点")
		get_tree().quit(1)
		return

	var tex: Texture2D = load(_heightmap_path)
	if tex == null:
		push_error("[probe] 高程图载入失败: %s" % _heightmap_path)
		get_tree().quit(1)
		return

	# 这些赋值必须在 add_child 之前 —— 见文件头的说明
	t.set("heightmap", tex)
	t.set("heightmap_world_size", 256.0)
	t.set("heightmap_height_min", _base_elev)
	t.set("heightmap_height_base", _base_elev)
	t.set("heightmap_height_range", _height_range)
	t.set("size_cells", 256)
	t.set("cell_size", 1.0)
	# 真实地貌不需要人工压平：窗口本来就是对准真实平地块取的
	t.set("spawn_flat_radius", 0.0)
	t.set("spawn_blend_radius", 0.0)
	t.set("height_low", 0.0)
	t.set("height_high", maxf(4.0, _height_range))

	add_child(root)
	print("[probe] %s  base=%.1f range=%.1f ortho=%.1f" % [
			_heightmap_path.get_file(), _base_elev, _height_range, _ortho])


func _process(_delta: float) -> void:
	if _done:
		return
	_frames += 1
	if _frames == 1:
		_apply_camera()
	if _frames < 40:
		return
	_done = true
	var tex: ViewportTexture = get_viewport().get_texture()
	var img: Image = tex.get_image() if tex != null else null
	if img == null:
		print("[probe] FAIL 取不到图像")
		get_tree().quit(1)
		return
	var err: int = img.save_png(_out)
	if err != OK:
		print("[probe] FAIL save_png: %s" % error_string(err))
		get_tree().quit(1)
		return
	print("[probe] OK %dx%d -> %s" % [img.get_width(), img.get_height(),
			ProjectSettings.globalize_path(_out)])
	get_tree().quit(0)


func _apply_camera() -> void:
	_cam = get_viewport().get_camera_3d()
	if _cam == null:
		print("[probe] WARN 没有活动相机")
		return
	if _ortho > 0.01:
		if _cam.has_method("set_zoom"):
			_cam.call("set_zoom", _ortho)
		else:
			_cam.size = _ortho
	print("[probe] 相机正交视野 %.1f" % _cam.size)


func _find_terrain(root: Node) -> Node:
	if root.has_method("height_at"):
		return root
	for c in root.get_children():
		var r: Node = _find_terrain(c)
		if r != null:
			return r
	return null

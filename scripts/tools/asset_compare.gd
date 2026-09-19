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
##   4. 每个模型头上挂一个 **屏幕空间编号+名称标签**（通过 unproject_position 投影）
##   5. 等若干帧后截图，并写出 JSON 清单
##
## 关于标签为什么用 Control 叠层而不是 Label3D：
##   Label3D 的 `fixed_size` + `pixel_size` 在正交相机下要反复试参才能得到
##   稳定字号；用 `Camera3D.unproject_position()` 把世界坐标直接映射成屏幕像素，
##   字号就是像素、所见即所得，也不会被正交视野大小影响。
##
## 文件命名约定（由 .workbuddy/tools/stage_assets.py 生成）：
##   `NN_tag_modelname.ext` —— NN 决定渲染顺序，tag 是素材包代号。
##   同一 tag 的标签同色，一眼看出哪个包占了多少格。
##
## 跑法：
##   godot_console.exe --path . res://scenes/tools/asset_compare.tscn -- \
##       <目录[,目录...]> <输出png> [正交视野（省略=自动）] [JSON输出路径]

const WAIT_FRAMES := 30
const TARGET_SIZE := 2.9        ## 归一化目标：最大边长（米）
## 格距要**明显大于** TARGET_SIZE。二者太接近时，45° 俯视下相邻两排在屏幕上会
## 贴到一起，标签直接压住上一排的模型（实测 4.5/3.2 就是这样，整张图没法读）。
## 现在 5.6/2.9 ≈ 1.93，留出的空隙刚好够放一行编号。
const SPACING := 5.6            ## 格子间距（米）
const MARGIN := 2.0             ## 视野外扩（米）
## 45 度俯角下，屏幕垂直方向对应的地面纵深 ≈ ortho_size × 1.41
const DEPTH_PER_ORTHO := 1.41

## 每个素材包一个标签颜色，用于在图上区分来源。
##
## ⚠️ tag 里**不能有下划线**。文件名格式是 `NN_tag_name.ext`，
##   扫描时用 `split("_")` 取 tag，tag 内含下划线会把 `kk_proto_xxx`
##   切成 tag=kk / name=proto_xxx，标签颜色和名字全错位。
const TAG_COLORS := {
	"own": Color(0.62, 0.70, 0.80),        # 自建 —— 灰蓝
	"kn": Color(0.42, 0.85, 0.55),         # Kenney —— 绿
	"kmed": Color(1.00, 0.78, 0.32),       # KayKit 中世纪 —— 金
	"kcity": Color(1.00, 0.55, 0.78),      # KayKit 城市 —— 粉
	"kproto": Color(0.70, 0.55, 1.00),     # KayKit 原型 —— 紫
	"qtsurv": Color(0.35, 0.80, 1.00),     # Quaternius 生存 —— 青
	"qtnat": Color(0.55, 0.95, 0.85),      # Q 自然 —— 薄荷
}

var _dirs: Array[String] = []
var _out: String = "user://compare.png"
var _ortho: float = 0.0         ## <=0 = 自动
var _json_out: String = ""
var _frames: int = 0
var _done: bool = false
var _placed: Array[String] = []
var _cols: int = 1
var _rows: int = 1

## 每个模型一项：{label, tag, head(世界坐标)}
var _labels: Array[Dictionary] = []
var _overlay: CanvasLayer = null
var _label_nodes: Array[Label] = []
var _cam: Camera3D = null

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
	if args.size() > 3:
		_json_out = args[3].strip_edges()

	_terrain = _find_terrain()
	_place_all()
	_build_overlay()
	print("[compare] 共 %d 个模型，%d 列 x %d 行，输出 %s" % [_placed.size(), _cols, _rows, _out])


func _process(_delta: float) -> void:
	if _done:
		return
	_frames += 1
	if _frames == 1:
		_apply_ortho()
	_sync_labels()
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
	if _json_out != "":
		_dump_json()
	get_tree().quit(0)


# ---------------------------------------------------------------- 标签叠层

func _build_overlay() -> void:
	if _labels.is_empty():
		return
	_overlay = CanvasLayer.new()
	_overlay.name = "Labels"
	# 让标签画在截图里，但不受场景光照影响
	add_child(_overlay)
	for info in _labels:
		var lb := Label.new()
		lb.text = String(info["label"])
		# 图上只放**编号**：两三个字符不会横向打架，也不容易压住上一排。
		# 名字交给 compose_asset_sheet.py 在图片下方排成图例 ——
		# 三维里排长文本怎么调都会和模型/相邻标签撞。
		lb.add_theme_font_size_override("font_size", 19)
		lb.add_theme_color_override("font_color", TAG_COLORS.get(info["tag"],
				Color.WHITE))
		lb.add_theme_color_override("font_outline_color", Color(0.03, 0.04, 0.06, 0.95))
		lb.add_theme_constant_override("outline_size", 6)
		lb.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		# 以自身中心为锚点，方便直接放到投影点上
		lb.set_anchors_preset(Control.PRESET_TOP_LEFT)
		_overlay.add_child(lb)
		_label_nodes.append(lb)


func _sync_labels() -> void:
	if _cam == null:
		_cam = get_viewport().get_camera_3d()
	if _cam == null or _label_nodes.is_empty():
		return
	for i in _label_nodes.size():
		var lb: Label = _label_nodes[i]
		var head: Vector3 = _labels[i]["head"]
		var sp: Vector2 = _cam.unproject_position(head)
		lb.position = sp - Vector2(lb.size.x * 0.5, lb.size.y)


# ---------------------------------------------------------------- 摆放

func _collect() -> Array[String]:
	## 返回 "显示名|完整路径|tag" 的列表。
	## 文件名约定 `NN_tag_name.ext`，显示名去掉序号与 tag 前缀，tag 用来上色。
	##
	## 支持的格式：glTF(.gltf/.glb) 与 **FBX**。
	##   ⚠️ 最初这里只写了 .glb/.gltf，结果 Quaternius 全部素材（只有 FBX 版）
	##   在对比图上**一个都没出现**，而且不报任何错 —— 只是安安静静少了一半格子。
	##   排查成本远高于当初顺手加一个扩展名的成本。
	const EXTS := [".glb", ".gltf", ".fbx"]
	var out: Array[String] = []
	for dir in _dirs:
		var d := DirAccess.open(dir)
		if d == null:
			push_error("[compare] 打不开目录: %s" % dir)
			continue
		var files: Array[String] = []
		for f in d.get_files():
			var low := f.to_lower()
			for e in EXTS:
				if low.ends_with(e):
					files.append(f)
					break
		files.sort()
		for f in files:
			var base := f.get_basename()
			var parts: PackedStringArray = base.split("_", false)
			var tag: String = parts[1] if parts.size() > 1 else "?"
			var disp: String = base
			if parts.size() > 2:
				disp = "_".join(Array(parts).slice(2))
			out.append(disp + "|" + dir.path_join(f) + "|" + tag)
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
		var box: AABB = _subtree_aabb(inst)
		var k: float = _normalize(inst, box)

		# 落脚点与标签挂点都必须用**完整**的 AABB，不能只用 size。
		#   AABB 的 position.y 通常不是 0（模型常以原点为中心建模），
		#   漏掉它会让模型悬空半个身高、标签再往上飘半个身高 ——
		#   标签于是正好落到上一排的位置，看起来像标错了模型。
		#   底部：把 AABB 下沿对齐地面；顶部：AABB 上沿再抬一点。
		var bottom: float = box.position.y * k
		var top: float = (box.position.y + box.size.y) * k
		inst.position.y = _ground_y(x, z) - bottom

		_placed.append(parts[0])
		var tag: String = parts[2] if parts.size() > 2 else "?"
		_labels.append({
			"label": str(i),
			"tag": tag,
			"head": Vector3(x, inst.position.y + top + 0.30, z),
		})
		print("  [%2d] r%d c%d  %s" % [i, row, col, parts[0]])


## 按 AABB 把模型缩放到统一大小，返回缩放系数 k。
##
## ⚠️ 归一化基准必须取**最大边长**，不能取高度。
##   实测踩过：桥、栅栏、石板这类扁平件高度只有几厘米，按高度归一化会放大几十倍，
##   整张对比图被几块巨大的板子占满，什么也看不出来。
##   用最大边长对「高瘦的树」和「扁平的地砖」都成立。
##
## 归一化本身是刻意的：不同素材包原始尺寸差很多（有的按米、有的按厘米），
## 不归一化的话图上只能看出「谁大谁小」，看不出风格。
## 代价：**图上不能用来判断真实尺寸**，尺寸问题要在实际摆放时单独验。
func _normalize(inst: Node3D, box: AABB) -> float:
	var longest: float = maxf(box.size.x, maxf(box.size.y, box.size.z))
	if longest < 0.001:
		print("      WARN: %s 量不到尺寸，跳过归一化" % inst.name)
		return 1.0
	var k: float = TARGET_SIZE / longest
	inst.scale = Vector3(k, k, k)
	return k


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
	_cam = cam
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


func _dump_json() -> void:
	var items: Array = []
	for i in _labels.size():
		items.append({
			"i": i,
			"label": _labels[i]["label"],
			"tag": _labels[i]["tag"],
			"name": _placed[i],
		})
	var doc := {
		"cols": _cols,
		"rows": _rows,
		"spacing": SPACING,
		"target_size": TARGET_SIZE,
		"ortho": _cam.size if _cam != null else 0.0,
		"items": items,
	}
	var f := FileAccess.open(_json_out, FileAccess.WRITE)
	if f == null:
		print("[compare] WARN: 写不了 JSON %s" % _json_out)
		return
	f.store_string(JSON.stringify(doc, " "))
	f.close()
	print("[compare] 清单 -> %s" % ProjectSettings.globalize_path(_json_out))

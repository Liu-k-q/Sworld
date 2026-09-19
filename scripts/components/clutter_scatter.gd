extends Node3D
## 地表杂物散布器（草丛、石子…）。
##
## ⚠️ 为什么在**运行时**构建，而不是烘焙进场景：
##   `PackedScene.pack()` + `ResourceSaver.save()` **不保存 MultiMesh 的实例数据**。
##   实测产物里只有 `transform_format` / `instance_count` / `mesh`，
##   那 700 个实例的 `buffer` **整段丢失**（.tscn 只有 23KB，700 个矩阵不可能这么小）。
##   结果是场景加载后地面上空空如也，而且**不报任何错**。
##   改成运行时构建既绕开这个坑，也让同一套逻辑能直接用在真实关卡里。
##
## 用 MultiMesh 而不是几百个 MeshInstance3D：几百个实例只占 1 个绘制批次。
##
## 摆放是**确定性**的（哈希而非 RandomNumberGenerator）：
## 同一组参数每次得到完全一样的结果，截图前后对比才有意义。

const ModelScale = preload("res://scripts/world/model_scale.gd")

## 要散布的模型（.glb）。取它里面第一个 MeshInstance3D 的网格。
@export_file("*.glb") var model_path: String = ""
@export var count: int = 400
## 散布范围：以本节点为原心的正方形边长（米）
@export var area: float = 34.0
## 尺寸抖动范围（倍率）。**会乘到尺寸标定表的系数上** ——
## 这里填的应该只是「同类之间的大小差异」，不是「绝对尺寸」。
## 绝对尺寸由 assets/models/scale_catalog.json 决定（草 0.5 米、石子 0.45 米）。
@export var scale_min: float = 1.0
@export var scale_max: float = 1.6
## 换个种子就换一套布局。确定性，不是随机的。
@export var instance_seed: int = 1
## 不撒的区域，相对本节点。用来避开建筑占地和出生点。
@export var keepout: Array[Rect2] = []
## 是否贴合地形高度。关掉的话全部落在 y=0（地形有起伏时草会浮空或埋掉）
@export var follow_terrain: bool = true

var _terrain: Node = null


func _ready() -> void:
	if follow_terrain:
		_terrain = _find_terrain()

	var mesh: Mesh = _load_mesh()
	if mesh == null:
		push_error("ClutterScatter: 载入网格失败 -> %s" % model_path)
		return
	var xforms: Array[Transform3D] = _make_transforms()
	if xforms.is_empty():
		return

	# ⚠️ 先算出真正要用的变换，再定 instance_count。
	# 若按 count 开好再跳过被排除的格子，那些格子会停在单位变换 ——
	# 表现为原点堆着一大坨。
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = mesh
	mm.instance_count = xforms.size()
	for i in xforms.size():
		mm.set_instance_transform(i, xforms[i])

	var mmi := MultiMeshInstance3D.new()
	mmi.name = "Instances"
	mmi.multimesh = mm
	add_child(mmi)


## 从自己往上找带 height_at 的 Terrain 节点。用 has_method 判断而不是检查类型，
## 避免和 terrain.gd 产生硬耦合（也绕开 class_name 在 headless 下读不到的问题）。
##
## ⚠️ 必须带**深度兜底**：关卡通常是「基础地形场景 + 摆件 / 杂物」两层结构
## （见 scenes/levels/level_01.tscn），此时 Terrain 不是本节点的兄弟，
## 而是在被实例进来的基础场景里面 —— 只查同级会静默找不到，
## 于是所有杂物全部落在 y=0（地形有起伏时表现为浮空或埋进地里，且不报错）。
func _find_terrain() -> Node:
	var p: Node = get_parent()
	while p != null:
		var t: Node = p.get_node_or_null("Terrain")
		if t != null and t.has_method("height_at"):
			return t
		t = _deep_find(p)
		if t != null:
			return t
		p = p.get_parent()
	return null


func _deep_find(root: Node) -> Node:
	for c in root.get_children():
		if c.name == "Terrain" and c.has_method("height_at"):
			return c
		var r: Node = _deep_find(c)
		if r != null:
			return r
	return null


func _make_transforms() -> Array[Transform3D]:
	var out: Array[Transform3D] = []
	var half: float = area * 0.5
	var guard: int = count * 8      # 留空比例高时也能凑够数，同时不会死循环
	# 绝对尺寸来自标定表；scale_min/max 只是同类之间的大小差异（倍率）
	var base_k: float = ModelScale.factor_for_path(model_path)
	var i: int = 0
	while out.size() < count and i < guard:
		i += 1
		var x: float = (_hash01(i, 1) * 2.0 - 1.0) * half
		var z: float = (_hash01(i, 2) * 2.0 - 1.0) * half
		if _blocked(x, z):
			continue
		var s: float = base_k * lerpf(scale_min, scale_max, _hash01(i, 3))
		var yaw: float = _hash01(i, 4) * TAU
		var y: float = 0.0
		if _terrain != null:
			y = float(_terrain.call("height_at", x, z))
		out.append(Transform3D(
			Basis(Vector3.UP, yaw).scaled(Vector3(s, s, s)), Vector3(x, y, z)))
	return out


func _blocked(x: float, z: float) -> bool:
	var p := Vector2(x, z)
	for r in keepout:
		if r.has_point(p):
			return true
	return false


## 确定性哈希 -> 0..1。每一步都掩码，避免整数溢出（GDScript 是 64 位，超了会回绕）。
func _hash01(i: int, salt: int) -> float:
	var h: int = (i * 374761393 + salt * 668265263 + instance_seed * 2654435761) & 0x3FFFFFFF
	h = ((h ^ (h >> 13)) * 1274126177) & 0x3FFFFFFF
	h = (h ^ (h >> 16)) & 0x3FFFFFFF
	return float(h) / float(0x3FFFFFFF)


## 取出 .glb 里第一个 MeshInstance3D 的 **Mesh 资源**。
## 必须返回资源而不是节点：取完要 free 掉临时实例，返回节点的话拿到的是已释放对象，
## `== null` 会判真，表现为「明明有网格却说找不到」。
func _load_mesh() -> Mesh:
	if model_path == "":
		return null
	var ps: PackedScene = load(model_path)
	if ps == null:
		push_error("ClutterScatter: 载入 %s 失败（先跑一次 --import）" % model_path)
		return null
	var inst: Node = ps.instantiate()
	var mi: MeshInstance3D = _find_mesh_in(inst)
	var m: Mesh = null
	if mi != null:
		m = mi.mesh
	inst.free()
	return m


func _find_mesh_in(n: Node) -> MeshInstance3D:
	if n is MeshInstance3D:
		return n as MeshInstance3D
	for c in n.get_children():
		var r: MeshInstance3D = _find_mesh_in(c)
		if r != null:
			return r
	return null

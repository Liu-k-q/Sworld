extends SceneTree
## 一次性：打印指定 glb 导入后的节点树，用来确认结构（排查 MultiMesh 找不到网格源用）。


func _initialize() -> void:
	for name in ["grass_tuft", "pebble_01", "tree_oak_01", "foundation_1x1"]:
		var path: String = "res://assets/models/%s.glb" % name
		print("=== ", name, " ===")
		print("  exists: ", ResourceLoader.exists(path))
		var ps: PackedScene = load(path)
		if ps == null:
			print("  load 返回 null")
			continue
		var inst: Node = ps.instantiate()
		_dump(inst, "  ")
		inst.free()
	quit(0)


func _dump(n: Node, indent: String) -> void:
	var extra: String = ""
	if n is MeshInstance3D:
		var m: MeshInstance3D = n as MeshInstance3D
		var cnt: int = -1
		if m.mesh != null:
			cnt = m.mesh.get_surface_count()
		extra = "   mesh=%s surfaces=%d" % [str(m.mesh), cnt]
	print(indent, n.name, " [", n.get_class(), "]", extra)
	for c in n.get_children():
		_dump(c, indent + "  ")

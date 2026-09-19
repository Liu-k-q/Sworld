extends SceneTree
## 一次性：把地形要用到的**枚举常量名**和建网格 API 打出来。
## 本项目纪律：不能猜，直接问引擎 —— 曾在 Camera3D 常量名上连错两次。


func _initialize() -> void:
	print("== FastNoiseLite 整数常量 ==")
	for c in ClassDB.class_get_integer_constant_list("FastNoiseLite", true):
		var v: int = ClassDB.class_get_integer_constant("FastNoiseLite", c)
		print("   %-34s = %d" % [c, v])

	print()
	print("== Mesh 里和 add_surface 相关的方法 ==")
	for m in ClassDB.class_get_method_list("Mesh", true):
		var n: String = str(m["name"])
		if "surface" in n or "aabb" in n:
			var args := []
			for a in m["args"]:
				args.append("%s:%d" % [str(a["name"]), int(a["type"])])
			print("   %s(%s) -> %d" % [n, ", ".join(args), int(m["return"]["type"])])

	print()
	print("== ArrayMesh 里和 add_surface 相关的方法 ==")
	for m in ClassDB.class_get_method_list("ArrayMesh", true):
		var n: String = str(m["name"])
		if "surface" in n:
			var args := []
			for a in m["args"]:
				args.append("%s:%d" % [str(a["name"]), int(a["type"])])
			print("   %s(%s) -> %d" % [n, ", ".join(args), int(m["return"]["type"])])

	print()
	print("== ARRAY_* 数组槽位常量（ArrayMesh / Mesh）==")
	for cls in ["Mesh", "ArrayMesh"]:
		for c in ClassDB.class_get_integer_constant_list(cls, true):
			if c.begins_with("ARRAY_"):
				print("   %-30s = %d" % [c, ClassDB.class_get_integer_constant(cls, c)])

	print()
	print("== HeightMapShape3D 是否还有别的属性（含继承）==")
	for p in ClassDB.class_get_property_list("HeightMapShape3D", true):
		print("   %-30s type=%d" % [str(p["name"]), int(p["type"])])
	quit(0)

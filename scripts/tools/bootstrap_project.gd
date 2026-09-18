extends SceneTree
## 一次性工程引导脚本（脚手架用，跑完可以删）
##
## 为什么用脚本生成而不是手写 .tscn / project.godot：
## InputMap 的 InputEventKey 序列化格式冗长易错，DirectionalLight3D 的 rotation
## 在 .tscn 里存的是 3x3 basis 列向量，手算极易写错方向。交给引擎自己写最可靠。
##
## 跑法：
##   F:/Programs/Godot/godot_console.exe --headless --path . --script res://scripts/tools/bootstrap_project.gd

const PLAYER_SCRIPT := "res://scripts/characters/player.gd"
const CAMERA_SCRIPT := "res://scripts/camera/iso_camera.gd"
const PLAYER_SCENE_PATH := "res://scenes/characters/player.tscn"
const LEVEL_SCENE_PATH := "res://scenes/levels/test_ground.tscn"

## 键位用物理键码（physical_keycode）。中文输入法会吞掉按字母的 keycode 事件，
## 物理键码不受影响 —— 这是踩过的坑，别改回 keycode。
const ACTIONS := {
	"move_forward": [KEY_W, KEY_UP],
	"move_back": [KEY_S, KEY_DOWN],
	"move_left": [KEY_A, KEY_LEFT],
	"move_right": [KEY_D, KEY_RIGHT],
	"sprint": [KEY_SHIFT],
	"jump": [KEY_SPACE],
}

const LAYER_NAMES := {
	"world": 1,
	"player": 2,
	"enemy": 3,
	"building": 4,
	"interactable": 5,
	"projectile": 6,
}


func _initialize() -> void:
	print("=== Sworld 工程引导 ===")
	# 防误跑：场景已存在就拒绝执行。这个脚本会无条件覆盖两个 tscn，
	# 一旦场景被手工改过，重跑会把改动抹掉。
	if FileAccess.file_exists(PLAYER_SCENE_PATH) or FileAccess.file_exists(LEVEL_SCENE_PATH):
		push_error("场景已存在，拒绝覆盖。确实要重新生成，请先删除 %s 与 %s"
			% [PLAYER_SCENE_PATH, LEVEL_SCENE_PATH])
		quit(1)
		return
	_setup_input_map()
	_setup_display()
	_setup_physics_layers()
	var ok_player: bool = _build_player_scene()
	var ok_level: bool = _build_test_level()
	_finalize_project_settings()
	_report_effective_settings()

	print("player.tscn : ", "OK" if ok_player else "FAILED")
	print("test_ground.tscn : ", "OK" if ok_level else "FAILED")
	print("=== 引导结束 ===")
	quit(0 if (ok_player and ok_level) else 1)


func _setup_input_map() -> void:
	for action_name in ACTIONS:
		var events: Array[InputEvent] = []
		for keycode in ACTIONS[action_name]:
			var ev := InputEventKey.new()
			# device 必须显式设成 -1（DEVICE_ID_ALL）。
			# 不设的话 new() 出来的是个非 -1 的值，写进 project.godot 后按键匹配不上。
			ev.device = -1
			ev.physical_keycode = keycode
			ev.pressed = false
			events.append(ev)
		ProjectSettings.set_setting("input/" + action_name, {"deadzone": 0.2, "events": events})
		print("input/", action_name, " -> ", events.size(), " events")


func _setup_display() -> void:
	ProjectSettings.set_setting("display/window/size/viewport_width", 1920)
	ProjectSettings.set_setting("display/window/size/viewport_height", 1080)
	ProjectSettings.set_setting("display/window/stretch/mode", "canvas_items")
	ProjectSettings.set_setting("display/window/stretch/aspect", "expand")
	ProjectSettings.set_setting("display/window/size/resizable", true)


func _setup_physics_layers() -> void:
	for layer_name in LAYER_NAMES:
		var key: String = "layer_names/3d_physics/layer_%d" % LAYER_NAMES[layer_name]
		ProjectSettings.set_setting(key, layer_name)
	ProjectSettings.set_setting("physics/3d/default_gravity", 24.0)


func _finalize_project_settings() -> void:
	ProjectSettings.set_setting("application/config/name", "Sworld")
	ProjectSettings.set_setting("application/config/version", "0.1.0")
	ProjectSettings.set_setting("application/run/main_scene", LEVEL_SCENE_PATH)
	ProjectSettings.set_setting("rendering/renderer/rendering_method", "forward_plus")
	ProjectSettings.set_setting("rendering/anti_aliasing/quality/msaa_3d", 1)
	var err: int = ProjectSettings.save()
	print("ProjectSettings.save() -> ", error_string(err))


## 自检：把关键设置的实际生效值打出来，肉眼过一遍
func _report_effective_settings() -> void:
	print("--- 生效值自检 ---")
	print("renderer        : ",
		ProjectSettings.get_setting("rendering/renderer/rendering_method", "<未设置>"))
	print("msaa_3d         : ",
		ProjectSettings.get_setting("rendering/anti_aliasing/quality/msaa_3d", "<未设置>"))
	print("main_scene      : ",
		ProjectSettings.get_setting("application/run/main_scene", "<未设置>"))
	print("default_gravity : ",
		ProjectSettings.get_setting("physics/3d/default_gravity", "<未设置>"))
	for action_name in ACTIONS:
		var value: Variant = ProjectSettings.get_setting("input/" + action_name, {})
		var count: int = 0
		var devices: Array[int] = []
		if value is Dictionary:
			var evs: Variant = (value as Dictionary).get("events", [])
			if evs is Array:
				count = (evs as Array).size()
				for e in evs:
					if e is InputEventKey:
						devices.append((e as InputEventKey).device)
		print("input/", action_name, " : ", count, " events, devices=", devices)


func _build_player_scene() -> bool:
	var root := CharacterBody3D.new()
	root.name = "Player"
	root.collision_layer = 1 << 1
	root.collision_mask = (1 << 0) | (1 << 3)
	root.set_script(load(PLAYER_SCRIPT))

	# 胶囊中心抬到 0.9，这样节点原点落在脚底，摆到地面上不用心算偏移
	var shape := CapsuleShape3D.new()
	shape.radius = 0.4
	shape.height = 1.8
	var collision := CollisionShape3D.new()
	collision.name = "Collision"
	collision.shape = shape
	collision.position = Vector3(0.0, 0.9, 0.0)
	root.add_child(collision)
	collision.owner = root

	var body_mesh := CapsuleMesh.new()
	body_mesh.radius = 0.4
	body_mesh.height = 1.8
	var material := StandardMaterial3D.new()
	material.albedo_color = Color(0.36, 0.58, 0.42)
	material.roughness = 0.75
	body_mesh.material = material
	var body := MeshInstance3D.new()
	body.name = "Body"
	body.mesh = body_mesh
	body.position = Vector3(0.0, 0.9, 0.0)
	root.add_child(body)
	body.owner = root

	# 朝向标记：胶囊是轴对称的，没有这个看不出角色转向
	var nose_mesh := BoxMesh.new()
	nose_mesh.size = Vector3(0.18, 0.18, 0.42)
	var nose_material := StandardMaterial3D.new()
	nose_material.albedo_color = Color(0.92, 0.80, 0.42)
	nose_mesh.material = nose_material
	var nose := MeshInstance3D.new()
	nose.name = "FacingMarker"
	nose.mesh = nose_mesh
	nose.position = Vector3(0.0, 1.15, 0.42)
	root.add_child(nose)
	nose.owner = root

	var packed := PackedScene.new()
	var pack_err: int = packed.pack(root)
	if pack_err != OK:
		print("pack player failed: ", error_string(pack_err))
		root.free()
		return false
	var save_err: int = ResourceSaver.save(packed, PLAYER_SCENE_PATH)
	root.free()
	if save_err != OK:
		print("save player failed: ", error_string(save_err))
		return false
	return true


func _build_test_level() -> bool:
	var root := Node3D.new()
	root.name = "TestGround"

	# 关键：PackedScene.pack() 只收录 owner 指向「打包根」的节点。
	# 手搭的子树必须把每个后代都 adopt 给 root，否则子节点的 CollisionShape / Mesh
	# 会被静默丢弃（实测：Ground 只剩一个空 StaticBody3D，角色直接穿地掉下去）。
	var env := _make_environment()
	root.add_child(env)
	_adopt(env, root)

	var sun := _make_sun()
	root.add_child(sun)
	_adopt(sun, root)

	var ground := _make_ground()
	root.add_child(ground)
	_adopt(ground, root)

	var player_scene: PackedScene = load(PLAYER_SCENE_PATH)
	if player_scene == null:
		print("player.tscn 载入失败")
		root.free()
		return false
	var player: Node3D = player_scene.instantiate()
	player.name = "Player"
	player.position = Vector3(0.0, 0.1, 0.0)
	root.add_child(player)
	# 实例化进来的子场景只设根节点 owner —— 往内部递归会把它内联展开，丢掉 instance 引用
	player.owner = root

	var camera := Camera3D.new()
	camera.name = "Camera"
	camera.set_script(load(CAMERA_SCRIPT))
	camera.set("follow_target", player)
	root.add_child(camera)
	camera.owner = root

	var packed := PackedScene.new()
	var pack_err: int = packed.pack(root)
	if pack_err != OK:
		print("pack level failed: ", error_string(pack_err))
		root.free()
		return false
	var save_err: int = ResourceSaver.save(packed, LEVEL_SCENE_PATH)
	root.free()
	if save_err != OK:
		print("save level failed: ", error_string(save_err))
		return false
	return true


## 把整棵子树的 owner 都指向打包根，缺一个就会在 pack() 时被丢掉
func _adopt(node: Node, owner_root: Node) -> void:
	node.owner = owner_root
	for child in node.get_children():
		_adopt(child, owner_root)


func _make_environment() -> WorldEnvironment:
	var sky_material := ProceduralSkyMaterial.new()
	var sky := Sky.new()
	sky.sky_material = sky_material
	var env := Environment.new()
	env.background_mode = Environment.BG_SKY
	env.sky = sky
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.tonemap_mode = Environment.TONE_MAPPER_AGX
	env.ssao_enabled = true
	env.fog_enabled = false
	var node := WorldEnvironment.new()
	node.name = "WorldEnvironment"
	node.environment = env
	return node


func _make_sun() -> DirectionalLight3D:
	var sun := DirectionalLight3D.new()
	sun.name = "Sun"
	sun.light_energy = 1.1
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 120.0
	# 用 rotation_degrees 而不是手写 basis：让引擎自己算旋转矩阵
	sun.rotation_degrees = Vector3(-50.0, -35.0, 0.0)
	return sun


func _make_ground() -> StaticBody3D:
	var body := StaticBody3D.new()
	body.name = "Ground"
	body.collision_layer = 1 << 0
	body.collision_mask = 0

	var box := BoxMesh.new()
	box.size = Vector3(80.0, 1.0, 80.0)
	var material := StandardMaterial3D.new()
	material.albedo_color = Color(0.30, 0.34, 0.28)
	material.roughness = 0.95
	box.material = material
	var mesh_node := MeshInstance3D.new()
	mesh_node.name = "GroundMesh"
	mesh_node.mesh = box
	mesh_node.position = Vector3(0.0, -0.5, 0.0)
	body.add_child(mesh_node)

	var shape := BoxShape3D.new()
	shape.size = Vector3(80.0, 1.0, 80.0)
	var collision := CollisionShape3D.new()
	collision.name = "GroundCollision"
	collision.shape = shape
	collision.position = Vector3(0.0, -0.5, 0.0)
	body.add_child(collision)

	return body

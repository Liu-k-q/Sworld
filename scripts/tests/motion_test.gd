extends Node
## M1 无头验收：落地 + 相机相对移动
##
## 验收项：
##   A. 相机脚本挂上了、投影是正交、俯角 45°
##   B. 角色在重力下落到地面（碰撞生效），且停在地面高度
##   C. 按下 move_forward，角色沿相机前方（yaw=0 时即 -Z）位移足够距离
##   D. 位移的侧向分量很小（说明没有斜着走）
##
## 跑法：
##   godot_console.exe --headless --path . res://scenes/tests/motion_test.tscn

const SETTLE_FRAMES := 40
const MOVE_FRAMES := 70
const MIN_FORWARD_TRAVEL := 2.0
const MAX_SIDE_DRIFT := 1.0

var _player: CharacterBody3D
var _camera: Camera3D
var _frame: int = 0
var _phase: int = 0
var _rest_pos: Vector3 = Vector3.ZERO
var _failures: int = 0


func _ready() -> void:
	_player = get_node_or_null("Level/Player") as CharacterBody3D
	_camera = get_node_or_null("Level/Camera") as Camera3D
	print("=== M1 运动验收 ===")
	if _player == null:
		_fail("找不到 Level/Player")
	if _camera == null:
		_fail("找不到 Level/Camera")


func _physics_process(_delta: float) -> void:
	_frame += 1
	match _phase:
		0:
			_check_camera()
			_phase = 1
			_frame = 0
		1:
			if _frame >= SETTLE_FRAMES:
				_check_landing()
				_rest_pos = _player.global_position
				_press("move_forward")
				_phase = 2
				_frame = 0
		2:
			if _frame >= MOVE_FRAMES:
				_release("move_forward")
				_check_forward_travel()
				_phase = 3
				_frame = 0
		3:
			_finish()


func _check_camera() -> void:
	var has_script: bool = _camera != null and _camera.get_script() != null
	print("[A] 相机脚本挂载 : ", "OK" if has_script else "FAIL")
	if not has_script:
		_fail("相机没有挂 iso_camera.gd")
	var is_ortho: bool = _camera != null and _camera.projection == Camera3D.PROJECTION_ORTHOGONAL
	print("[A] 正交投影     : ", "OK" if is_ortho else "FAIL")
	if not is_ortho:
		_fail("相机不是正交投影")
	var pitch: float = absf(_camera.rotation_degrees.x)
	var pitch_ok: bool = absf(pitch - 45.0) < 1.0
	print("[A] 俯角 %.1f°    : %s" % [pitch, "OK" if pitch_ok else "FAIL"])
	if not pitch_ok:
		_fail("俯角不是 45°")


func _check_landing() -> void:
	var y: float = _player.global_position.y
	var on_floor: bool = _player.is_on_floor()
	# 胶囊原点在脚底，站在 y=0 的地面上时角色 y 应接近 0
	var landed: bool = on_floor and absf(y) < 0.5
	print("[B] 落地 y=%.3f on_floor=%s : %s" % [y, on_floor, "OK" if landed else "FAIL"])
	if not landed:
		_fail("角色没有正常落到地面")


func _check_forward_travel() -> void:
	var delta: Vector3 = _player.global_position - _rest_pos
	var forward: float = -delta.z
	var side: float = absf(delta.x)
	var ok: bool = forward >= MIN_FORWARD_TRAVEL and side <= MAX_SIDE_DRIFT
	print("[C] 前进位移 dz=%.3f（应 >= %.1f）: %s" % [-delta.z, MIN_FORWARD_TRAVEL, "OK" if forward >= MIN_FORWARD_TRAVEL else "FAIL"])
	print("[C] 侧向漂移 dx=%.3f（应 <= %.1f）: %s" % [side, MAX_SIDE_DRIFT, "OK" if side <= MAX_SIDE_DRIFT else "FAIL"])
	if not ok:
		_fail("前进位移不符合预期")


func _press(action: String) -> void:
	var ev := InputEventKey.new()
	ev.device = -1
	ev.pressed = true
	ev.physical_keycode = KEY_W if action == "move_forward" else 0
	Input.parse_input_event(ev)


func _release(action: String) -> void:
	var ev := InputEventKey.new()
	ev.device = -1
	ev.pressed = false
	ev.physical_keycode = KEY_W if action == "move_forward" else 0
	Input.parse_input_event(ev)


func _fail(reason: String) -> void:
	_failures += 1
	print("  !! FAIL: ", reason)


func _finish() -> void:
	if _failures == 0:
		print("=== 验收通过：5/5 ===")
	else:
		print("=== 验收不通过：%d 项失败 ===" % _failures)
	get_tree().quit(0 if _failures == 0 else 1)

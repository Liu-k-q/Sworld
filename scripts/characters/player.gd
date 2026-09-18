extends CharacterBody3D
## 玩家角色（45° 俯视 · 相机相对移动）
##
## 为什么用相机相对而不是世界轴：
## 俯视游戏后续很可能让玩家转视角（yaw 从 0 调到 45 之类）。如果移动直接绑世界轴，
## 一转视角「前进」就会变成斜着走。这里每帧从当前相机的朝向取水平前方向，视角怎么转都跟手。
##
## 注意：取相机朝向时**必须把 y 压平**。相机是 45° 俯视的，直接用它的前进方向
## 会有向下的分量，人就会往地里钻。

@export_group("移动")
@export var walk_speed: float = 6.0
@export var sprint_speed: float = 10.0
## 加速/减速的插值系数。越大越干脆，越小越滑。
@export_range(1.0, 40.0, 0.5) var acceleration: float = 14.0
@export_range(1.0, 40.0, 0.5) var deceleration: float = 18.0

@export_group("跳跃")
@export var jump_velocity: float = 8.0

@export_group("朝向")
## 是否让角色转向移动方向。俯视角下能明确看出人在往哪走。
@export var face_movement_direction: bool = true
@export_range(0.0, 30.0, 0.5) var turn_smoothing: float = 12.0

@export_group("世界约束")
## 掉到这个高度以下就判定跌落，重置回出生点。
@export var fall_limit_y: float = -20.0

@onready var _spawn_position: Vector3 = global_position

var _gravity: float = 24.0


func _ready() -> void:
	_gravity = float(ProjectSettings.get_setting("physics/3d/default_gravity", 24.0))
	EventBus.player_spawned.emit(self)


func _physics_process(delta: float) -> void:
	_apply_gravity(delta)
	_apply_horizontal_movement(delta)
	_apply_jump()
	_apply_facing(delta)

	move_and_slide()

	if global_position.y < fall_limit_y:
		_respawn()


## 只取相机的水平前方向。相机俯视角度再大，这里也只会得到地面上的方向。
func _camera_relative_direction(input: Vector2) -> Vector3:
	if input.length_squared() < 0.0001:
		return Vector3.ZERO

	var cam: Camera3D = get_viewport().get_camera_3d()
	if cam == null:
		return Vector3(input.x, 0.0, input.y).normalized()

	var cam_forward: Vector3 = -cam.global_transform.basis.z
	cam_forward.y = 0.0
	if cam_forward.length_squared() < 0.0001:
		return Vector3(input.x, 0.0, input.y).normalized()
	cam_forward = cam_forward.normalized()

	var cam_right: Vector3 = cam_forward.cross(Vector3.UP).normalized()
	return (cam_right * input.x + cam_forward * input.y).normalized()


func _read_move_input() -> Vector2:
	# 注意 Input.get_axis(负动作, 正动作) —— 参数顺序是「负在前」。
	# 写成 get_axis("move_forward", "move_back") 的话，按前进键会得到 -1，方向整个反掉。
	return Vector2(
		Input.get_axis("move_left", "move_right"),
		Input.get_axis("move_back", "move_forward")
	)


func _apply_gravity(delta: float) -> void:
	if not is_on_floor():
		velocity.y -= _gravity * delta
	elif velocity.y < 0.0:
		velocity.y = 0.0


func _apply_horizontal_movement(delta: float) -> void:
	var direction: Vector3 = _camera_relative_direction(_read_move_input())
	var speed: float = sprint_speed if Input.is_action_pressed("sprint") else walk_speed
	var target: Vector3 = direction * speed

	var rate: float = acceleration if direction.length_squared() > 0.0 else deceleration
	var weight: float = 1.0 - exp(-rate * delta)

	velocity.x = lerpf(velocity.x, target.x, weight)
	velocity.z = lerpf(velocity.z, target.z, weight)


func _apply_jump() -> void:
	if is_on_floor() and Input.is_action_just_pressed("jump"):
		velocity.y = jump_velocity


func _apply_facing(delta: float) -> void:
	if not face_movement_direction:
		return
	var flat := Vector3(velocity.x, 0.0, velocity.z)
	if flat.length_squared() < 0.25:
		return
	var target_yaw: float = atan2(flat.x, flat.z)
	var weight: float = 1.0 - exp(-turn_smoothing * delta)
	rotation.y = lerp_angle(rotation.y, target_yaw, weight)


func _respawn() -> void:
	velocity = Vector3.ZERO
	global_position = _spawn_position

extends Camera3D
## 45° 俯视跟随相机
##
## 设计取舍（改之前先读）：
##
## 1. 正交投影（PROJECTION_ORTHOGRAPHIC），不是透视。
##    45° 俯视 + 网格建造玩法里，正交能让屏幕任意位置的格子大小一致，
##    玩家判断「这块地放不放得下」不用心算透视缩放。代价是没有近大远小的空间感。
##    想看透视效果就把 projection 改成 PROJECTION_PERSPECTIVE 并调 fov。
##
## 2. yaw 默认 0°，网格在世界坐标轴上与屏幕对齐，建造时墙线是横平竖直的。
##    把 yaw_degrees 调成 45 会得到经典等距（菱形网格）观感，但所有格子边界都变成斜线，
##    建造对准的读数难度会明显上升。默认选 0 是为建造玩法服务的。
##
## 3. 相机不能挂成玩家的子节点 —— 那样会继承玩家的旋转，视角会跟着人转乱掉。
##    这里用独立节点 + 每物理帧平滑跟随。

@export_group("跟随")
## 跟谁。在场景里指到玩家节点。
@export var follow_target: Node3D

## 平滑系数。越大越跟手，越小越飘。0 表示硬跟随（不插值）。
@export_range(0.0, 30.0, 0.1) var follow_smoothing: float = 8.0

@export_group("视角")
## 俯角（度）。45 是标准俯视角。调大更接近正上方顶视，调小更接近平视。
@export_range(10.0, 89.0, 1.0) var pitch_degrees: float = 45.0

## 绕 Y 轴旋转（度）。0 = 网格与屏幕对齐；45 = 经典等距菱形网格。
@export_range(-180.0, 180.0, 1.0) var yaw_degrees: float = 0.0

## 相机到焦点的距离。正交投影下这个值只影响裁剪，不影响画面大小。
@export_range(5.0, 200.0, 1.0) var distance: float = 40.0

@export_group("正交")
## 正交视野大小（垂直方向覆盖的世界单位）。越小画面越近。
## 45° 俯角下，屏幕垂直方向对应的地面纵深约为 ortho_size / sin(45°) ≈ ortho_size × 1.41，
## 所以 10 相当于看到约 14 米纵深，1.8 米高的角色占屏高约 13% —— 这是反复调过的可玩尺度，
## 别随手往大调：22 的时候角色只占 6%，看着像一颗芝麻。
## ⚠️ 视野必须与世界尺寸匹配。实测踩过：模型做完尺寸标定之后树高 7~8 米，
##   而这里还是 10 米 —— 一棵树就占满整个屏幕，玩家看不到自己的营地。
##   现在的取值让屏幕大约装下 30 米宽的地面，正好是「营地 + 周围一圈」的构图。
@export_range(2.0, 120.0, 0.5) var ortho_size: float = 26.0

@export_group("焦点")
## 焦点相对目标的高度偏移，抬高一点看人更舒服，避免角色贴在屏幕下缘。
@export var focus_height_offset: float = 1.0

var _focus: Vector3 = Vector3.ZERO
var _initialized: bool = false


func _ready() -> void:
	# Godot 4.7 把 PROJECTION_ORTHOGRAPHIC 改名成了 PROJECTION_ORTHOGONAL（实测 ClassDB 确认）
	projection = Camera3D.PROJECTION_ORTHOGONAL
	size = ortho_size
	rotation_degrees = Vector3(-pitch_degrees, yaw_degrees, 0.0)
	_snap_to_target()


func _physics_process(delta: float) -> void:
	if follow_target == null or not is_instance_valid(follow_target):
		return

	_focus = _target_focus()
	if not _initialized:
		_snap_to_target()
		return

	if follow_smoothing <= 0.0:
		global_position = _camera_position_for(_focus)
	else:
		var goal: Vector3 = _camera_position_for(_focus)
		# 指数平滑，与帧率无关
		var weight: float = 1.0 - exp(-follow_smoothing * delta)
		global_position = global_position.lerp(goal, weight)


## 立刻对齐到目标，不做插值。切场景 / 传送后调用。
func snap_to_target() -> void:
	_snap_to_target()


## 设置正交缩放（拉近拉远）。留给后续滚轮缩放用。
func set_zoom(new_ortho_size: float) -> void:
	ortho_size = clampf(new_ortho_size, 2.0, 120.0)
	size = ortho_size


func _snap_to_target() -> void:
	if follow_target == null or not is_instance_valid(follow_target):
		return
	_focus = _target_focus()
	global_position = _camera_position_for(_focus)
	_initialized = true


func _target_focus() -> Vector3:
	var p: Vector3 = follow_target.global_position
	return Vector3(p.x, p.y + focus_height_offset, p.z)


## 由俯角/偏航/距离算出相机应处的世界坐标。
## 用显式三角函数而不是 basis.z，避免设置 rotation 与读取 transform 的先后顺序踩坑。
func _camera_position_for(focus: Vector3) -> Vector3:
	var pitch: float = deg_to_rad(pitch_degrees)
	var yaw: float = deg_to_rad(yaw_degrees)
	var horizontal: float = distance * cos(pitch)
	var offset := Vector3(
		sin(yaw) * horizontal,
		distance * sin(pitch),
		cos(yaw) * horizontal
	)
	return focus + offset

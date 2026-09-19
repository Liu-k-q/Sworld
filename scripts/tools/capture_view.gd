extends Node
## 截图工具：渲染若干帧后把 viewport 存成 PNG 再退出。
##
## 为什么不能用 --headless 跑：headless 会把渲染驱动切成 dummy，截出来是全黑/空白图。
## 必须用真实渲染驱动（窗口会短暂出现一下），所以这个脚本专门用来"看一眼现在长什么样"。
##
## 跑法：
##   godot_console.exe --path . res://scenes/tools/capture_level.tscn -- <输出png> [正交视野]
##   省略路径则存到 user://capture.png；省略视野则用场景里相机的原值。
##
## ⚠️ 截图一定要截**真正的可玩关卡**（level_01.tscn），不要另建一个「观察场景」。
##   实测栽过：截图场景与玩家启动的场景是两份内容 —— 截图里满屏树木，
##   玩家一键启动后只有光秃秃的地面。同一个场景才不可能走偏。

const DEFAULT_WAIT_FRAMES := 30

## 等这么多帧再截。太少会截到还没完成首帧渲染的画面。
@export var wait_frames: int = DEFAULT_WAIT_FRAMES

## 截完是否退出。调试时关掉可以连续截图。
@export var exit_after_capture: bool = true

var _frames: int = 0
var _target_path: String = "user://capture.png"
## 命令行第二参数：正交视野大小。用来从**同一个关卡**拍「游戏内视角」与「广角鸟瞰」，
## 不必再维护一份独立的广角场景。
var _ortho_override: float = 0.0
var _override_done: bool = false


func _ready() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	if args.size() > 0 and args[0].strip_edges() != "":
		_target_path = args[0]
	if args.size() > 1 and args[1].strip_edges() != "":
		_ortho_override = float(args[1])
	print("[capture] 目标文件: ", _target_path)
	print("[capture] 等待 ", wait_frames, " 帧后截图")


func _process(_delta: float) -> void:
	# 视野覆盖放在第一帧做，不放在 _ready：
	# 相机要靠入树后的第一帧才注册成 current，_ready 里可能还取不到。
	if not _override_done:
		_override_done = true
		_apply_ortho_override()

	_frames += 1
	if _frames < wait_frames:
		return

	var texture: ViewportTexture = get_viewport().get_texture()
	if texture == null:
		print("[capture] FAIL: viewport 没有 texture")
		_quit(1)
		return

	var image: Image = texture.get_image()
	if image == null:
		print("[capture] FAIL: 取不到图像")
		_quit(1)
		return

	var err: int = image.save_png(_target_path)
	if err != OK:
		print("[capture] FAIL: save_png -> ", error_string(err))
		_quit(1)
		return

	print("[capture] OK ", image.get_width(), "x", image.get_height(),
		" -> ", ProjectSettings.globalize_path(_target_path))
	_quit(0)


func _apply_ortho_override() -> void:
	if _ortho_override <= 0.0:
		return
	var cam: Camera3D = get_viewport().get_camera_3d()
	if cam == null:
		print("[capture] WARN: 找不到活动相机，视野覆盖未生效")
		return
	# iso_camera.gd 自己带 set_zoom()，它同时改 export 值和实际 size。
	# 直接写 cam.size 会在相机脚本下一帧重算时被打回去，所以优先走它的接口。
	if cam.has_method("set_zoom"):
		cam.call("set_zoom", _ortho_override)
	else:
		cam.size = _ortho_override
	print("[capture] 正交视野 = ", cam.size)


func _quit(code: int) -> void:
	if exit_after_capture:
		get_tree().quit(code)

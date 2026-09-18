extends Node
## 截图工具：渲染若干帧后把 viewport 存成 PNG 再退出。
##
## 为什么不能用 --headless 跑：headless 会把渲染驱动切成 dummy，截出来是全黑/空白图。
## 必须用真实渲染驱动（窗口会短暂出现一下），所以这个脚本专门用来"看一眼现在长什么样"。
##
## 跑法：
##   godot_console.exe --path . res://scenes/tools/capture_view.tscn -- <输出png的绝对路径>
##   省略路径则存到 user://capture.png

const DEFAULT_WAIT_FRAMES := 30

## 等这么多帧再截。太少会截到还没完成首帧渲染的画面。
@export var wait_frames: int = DEFAULT_WAIT_FRAMES

## 截完是否退出。调试时关掉可以连续截图。
@export var exit_after_capture: bool = true

var _frames: int = 0
var _target_path: String = "user://capture.png"


func _ready() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	if args.size() > 0 and args[0].strip_edges() != "":
		_target_path = args[0]
	print("[capture] 目标文件: ", _target_path)
	print("[capture] 等待 ", wait_frames, " 帧后截图")


func _process(_delta: float) -> void:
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


func _quit(code: int) -> void:
	if exit_after_capture:
		get_tree().quit(code)

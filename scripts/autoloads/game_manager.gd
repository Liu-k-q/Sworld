extends Node
## 全局游戏状态（Autoload 名：GameManager）
##
## 保持小：只放全局状态与场景/暂停控制。具体逻辑放到独立类里，由这里调用。

signal scene_changed(scene_path: String)
signal game_paused(is_paused: bool)

var current_level: String = ""
var is_paused: bool = false


func change_scene(path: String) -> void:
	current_level = path
	scene_changed.emit(path)
	get_tree().change_scene_to_file(path)


func set_paused(paused: bool) -> void:
	is_paused = paused
	get_tree().paused = paused
	game_paused.emit(paused)


func quit_game() -> void:
	get_tree().quit()

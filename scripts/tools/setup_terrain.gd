extends SceneTree
## 一次性：把 test_ground.tscn 里那块 80x80 的平面地面换成程序化地形。
##
## 为什么不手改 .tscn：地形节点的脚本是运行时挂上去的，导出的属性一堆，
## 手写节点块和 sub_resource 极易出错。交给引擎序列化（同 AGENTS.md 的做法）。
##
## 幂等：已经有 Terrain 节点时只更新参数，不重复添加。
##
## 跑法：
##   godot_console.exe --headless --path . --script res://scripts/tools/setup_terrain.gd

const LEVEL := "res://scenes/levels/test_ground.tscn"
const TERRAIN_SCRIPT := "res://scripts/world/terrain.gd"
const TERRAIN_SHADER := "res://assets/shaders/terrain.gdshader"

## 地形参数。改这里然后重跑本脚本即可。
##
## 波长必须和**相机视野**匹配（首次踩的坑）：
##   相机 ortho_size=17 时约看到 24 米地面。第一版 frequency 0.011 -> 波长约 90 米，
##   结果是 128 米的图里只有一两个起伏，加上出生点压平，画面里根本看不到地形。
##   现在 0.030 -> 波长约 33 米，视野里能跨到半个丘。
##   调地形时永远先问：相机一次能看多远？
const PARAMS := {
	"size_cells": 128,
	"cell_size": 1.0,
	"terrain_seed": 20260919,
	# 起伏：波长约 1/frequency 米
	"amplitude": 12.0,
	"frequency": 0.040,
	"octaves": 4,
	"flat_frequency": 0.020,
	"flat_bias": 0.0,
	"detail_amplitude": 0.5,
	"detail_frequency": 0.13,
	# 出生点压平。半径必须**明显小于相机视野**，否则视野中心整片被压掉，看不到任何地形。
	# 相机 ortho=17 时只看得到约 24 米纵深，所以压平半径 6 + 过渡到 13 是上限。
	"spawn_flat_radius": 6.0,
	"spawn_blend_radius": 13.0,
	# 材质。第一版整体过艳、岩石过亮（陡坡露出大片近白的岩）。
	# 山地的观感靠的是「草偏暗 + 岩偏冷灰」，草地一旦过亮，起伏就被亮度盖掉了。
	"grass_low": Color(0.06, 0.13, 0.03),
	"grass_mid": Color(0.10, 0.20, 0.05),
	"grass_high": Color(0.24, 0.27, 0.09),
	"rock_color": Color(0.25, 0.25, 0.27),
	"dirt_color": Color(0.38, 0.26, 0.12),
	"height_low": -10.0,
	"height_high": 10.0,
	"rock_slope_start": 0.28,
	"rock_slope_end": 0.52,
	"rock_max": 0.70,
	"dirt_blend": 0.28,
	"grain_strength": 0.16,
	"bump_amplitude": 0.006,
	# 0 = 地形上不画建造网格。
	# 网格是建造模式的操作反馈，不该常驻：它会把地面读成「贴了格线的平板」，
	# 用户反馈的「还是能看见地面上有网格」就是这一项造成的。
	"grid_alpha": 0.0,
}


func _initialize() -> void:
	print("=== 换装程序化地形 ===")
	var scene: PackedScene = load(LEVEL)
	if scene == null:
		push_error("载入失败: %s" % LEVEL)
		quit(1)
		return
	var root: Node3D = scene.instantiate()

	# 拆掉旧平面地面
	var old: Node = root.get_node_or_null("Ground")
	if old != null:
		root.remove_child(old)
		old.free()
		print("  移除旧平面地面 Ground")

	var script: GDScript = load(TERRAIN_SCRIPT) as GDScript
	var shader: Shader = load(TERRAIN_SHADER) as Shader
	if script == null or shader == null:
		push_error("载入地形脚本或 shader 失败")
		root.free()
		quit(1)
		return

	var t: Node3D = root.get_node_or_null("Terrain") as Node3D
	if t == null:
		t = Node3D.new()
		t.name = "Terrain"
		t.set_script(script)
		root.add_child(t)
		t.owner = root
		print("  新建 Terrain 节点")
	else:
		print("  已有 Terrain 节点，只更新参数")

	# 用 set() 而不是点号：这些属性来自运行时挂上的脚本，静态类型系统看不到
	t.set("terrain_shader", shader)
	for key in PARAMS:
		t.set(key, PARAMS[key])

	print("  地形参数 %d 项已写入" % PARAMS.size())
	print("  场景子节点:", _child_names(root))

	var packed := PackedScene.new()
	var pack_err: int = packed.pack(root)
	if pack_err != OK:
		push_error("pack 失败: %s" % error_string(pack_err))
		root.free()
		quit(1)
		return
	var save_err: int = ResourceSaver.save(packed, LEVEL)
	root.free()
	if save_err != OK:
		push_error("保存失败: %s" % error_string(save_err))
		quit(1)
		return
	print("已写回 %s" % LEVEL)
	print("=== 完成 ===")
	quit(0)


func _child_names(n: Node) -> String:
	var out: Array = []
	for c in n.get_children():
		out.append(String(c.name))
	return ", ".join(out)

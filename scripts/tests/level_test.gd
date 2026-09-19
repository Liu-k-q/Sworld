extends Node
## 关卡组成验收：确认**玩家一键启动后真正看到的那个场景**里，该有的东西都在。
##
## ⚠️ 它从 ProjectSettings 读 `application/run/main_scene`，**不写死路径**。
##   这是刻意的：写死路径的测试会和「玩家启动的场景」悄悄脱节，
##   而脱节的后果实测栽过一次 —— 截图里满屏树木和地台，
##   玩家一键启动后只有光秃秃的地面（因为截图用的是另一个场景，
##   那个场景只服务于截图，从没进过 run/main_scene）。
##   从 ProjectSettings 读，这个测试就不可能和启动场景不一致。
##
## 验收项：
##   A. 主场景能载入，且里面有 Terrain / 玩家 / 相机
##   B. 地形 height_at 可用，出生点高度为 0
##   C. 摆件已摆放（prop_layout 的产出 > 0）
##   D. 地表杂物 MultiMesh 有实例（=0 说明又踩到 pack() 不保存实例数据那个坑）
##   E. 角色在重力下落到地面
##
## 跑法：
##   godot_console.exe --headless --path . res://scenes/tests/level_test.tscn

const SETTLE_FRAMES := 40
const MIN_PROPS := 10
const MIN_CLUTTER := 100
const PROP_SCRIPT := "prop_layout.gd"

var _root: Node = null
var _player: CharacterBody3D = null
var _frame: int = 0
var _phase: int = 0
var _failures: int = 0
var _checks: int = 0


func _ready() -> void:
	print("=== 关卡组成验收 ===")
	var path: String = str(ProjectSettings.get_setting("application/run/main_scene", ""))
	print("  主场景 = ", path if path != "" else "(未设置)")
	if path == "":
		_fail("ProjectSettings 里没有 application/run/main_scene")
		_finish()
		return
	var ps: PackedScene = load(path)
	if ps == null:
		_fail("主场景载入失败: %s" % path)
		_finish()
		return
	# add_child 会立刻触发整棵子树的 _ready，所以摆件与杂物此时已经构建完了
	_root = ps.instantiate()
	add_child(_root)


func _physics_process(_delta: float) -> void:
	_frame += 1
	match _phase:
		0:
			_check_composition()
			_phase = 1
			_frame = 0
		1:
			if _frame >= SETTLE_FRAMES:
				_check_landing()
				_phase = 2
		2:
			_finish()


# ---------------------------------------------------------------- 各项检查

func _check_composition() -> void:
	var terrain: Node = _find_by_name(_root, "Terrain")
	_ok(terrain != null, "找得到 Terrain 节点")
	if terrain != null:
		_ok(terrain.has_method("height_at"), "Terrain 有 height_at 接口")
		if terrain.has_method("height_at"):
			var h: float = float(terrain.call("height_at", 0.0, 0.0))
			_ok(absf(h) < 0.01, "出生点地面高度 %.3f（应为 0，出生点被压平）" % h)

	_player = _find_player(_root)
	_ok(_player != null, "找得到玩家（CharacterBody3D）")

	var cam: Node = _find_camera(_root)
	_ok(cam != null, "找得到相机")

	var props: Node = _find_by_script(_root, PROP_SCRIPT)
	if props == null:
		_fail("找不到挂着 %s 的节点 —— 摆件根本没进关卡" % PROP_SCRIPT)
	else:
		var n: int = props.get_child_count()
		_ok(n >= MIN_PROPS, "摆件实例 %d 个（应 >= %d）" % [n, MIN_PROPS])

	var inst: int = _count_multimesh_instances(_root)
	_ok(inst >= MIN_CLUTTER, "地表杂物实例 %d 个（应 >= %d）" % [inst, MIN_CLUTTER])


func _check_landing() -> void:
	if _player == null:
		return
	var y: float = _player.global_position.y
	var landed: bool = _player.is_on_floor() and absf(y) < 0.5
	_ok(landed, "角色落地 y=%.3f on_floor=%s" % [y, _player.is_on_floor()])


# ---------------------------------------------------------------- 工具

func _ok(cond: bool, label: String) -> void:
	_checks += 1
	print("  [%s] %s" % ["OK" if cond else "FAIL", label])
	if not cond:
		_failures += 1


func _fail(reason: String) -> void:
	_checks += 1
	_failures += 1
	print("  [FAIL] ", reason)


func _find_by_name(root: Node, target: String) -> Node:
	if root == null:
		return null
	if String(root.name) == target:
		return root
	for c in root.get_children():
		var r: Node = _find_by_name(c, target)
		if r != null:
			return r
	return null


func _find_player(root: Node) -> CharacterBody3D:
	if root == null:
		return null
	if root is CharacterBody3D:
		return root as CharacterBody3D
	for c in root.get_children():
		var r: CharacterBody3D = _find_player(c)
		if r != null:
			return r
	return null


func _find_camera(root: Node) -> Node:
	if root == null:
		return null
	if root is Camera3D:
		return root
	for c in root.get_children():
		var r: Node = _find_camera(c)
		if r != null:
			return r
	return null


## 按脚本文件名找节点。用文件名而不是 class_name ——
## 新加的 class_name 在 headless 下读不到（见 AGENTS.md）。
func _find_by_script(root: Node, script_file: String) -> Node:
	if root == null:
		return null
	var s: Script = root.get_script() as Script
	if s != null and s.resource_path.ends_with(script_file):
		return root
	for c in root.get_children():
		var r: Node = _find_by_script(c, script_file)
		if r != null:
			return r
	return null


func _count_multimesh_instances(root: Node) -> int:
	if root == null:
		return 0
	var n: int = 0
	if root is MultiMeshInstance3D:
		var mmi: MultiMeshInstance3D = root as MultiMeshInstance3D
		if mmi.multimesh != null:
			n += mmi.multimesh.instance_count
	for c in root.get_children():
		n += _count_multimesh_instances(c)
	return n


func _finish() -> void:
	if _failures == 0:
		print("=== 验收通过：%d/%d ===" % [_checks, _checks])
	else:
		print("=== 验收不通过：%d/%d 项失败 ===" % [_failures, _checks])
	get_tree().quit(0 if _failures == 0 else 1)

extends SceneTree
## 尺寸审计 + 标定表生成。
##
## ## 为什么需要「目标尺寸」而不是「每包一个系数」
## 实测各素材包的量纲互不相同，而且**同一包内也不自洽**：
##   - Kenney Nature 的树高 1.71 米（比 1.8 米的玩家还矮），适合当模型摆件，
##     不是按米建的；
##   - KayKit 六边形包的民房只有 0.93 米高，而同一作者的 KayKit 原型件
##     却是标准的 1 unit = 1 米（4×4 米模块墙、1.6×2.8 米的门、1 米的桶）。
##   也就是说「作者」「素材包」都不能作为量纲的依据，必须**逐个模型声明它想长多大**。
##
## ## 做法
## 给每个模型一条 `目标真实尺寸 + 用哪个轴对齐`，工具量出模型当前的 AABB，
## 算出缩放系数写进 `assets/models/scale_catalog.json`；
## 摆放时（prop_layout / clutter_scatter）读这张表自动缩放。
##
##   轴的选择很要紧：树按高度对齐，石头按最大边长对齐，
##   地基/地板/石板这类扁平件高度几乎为 0，**必须**按水平边长对齐，
##   否则会被放大几百倍（实测踩过：按高度归一化的桥变成一块占满屏幕的板子）。
##
## 跑法：
##   godot_console.exe --headless --path . --script res://scripts/tools/measure_scales.gd

const K := "res://assets/models/thirdparty/kenney_nature/"

## 模型 -> [目标米数, 对齐轴]。轴：y=高度，xz=水平最大边长，max=最大边长。
## 目标值取自真实世界的常识（人 1.8 米、门 2.1 米、单层民房檐高 4 米、
## 温带阔叶乔木 7~9 米），并保证彼此之间的比例关系成立。
const TARGETS := {
	# --- 自建 ---
	"foundation_1x1": [1.0, "xz"],
	"tree_oak_01": [8.0, "y"],
	"tree_pine_02": [9.0, "y"],
	"rock_01": [1.2, "max"],
	"grass_tuft": [0.35, "y"],
	# --- Kenney Nature ---
	"tree_oak": [8.0, "y"],
	"tree_default": [7.0, "y"],
	"tree_detailed": [5.5, "y"],
	"tree_fat": [9.0, "y"],
	"tree_cone": [6.5, "y"],
	"rock_largeA": [1.6, "max"],
	"rock_tallA": [2.2, "y"],
	"rock_smallFlatA": [0.8, "xz"],
	"rock_smallA": [0.45, "max"],
	"plant_bush": [1.1, "y"],
	"plant_bushLarge": [1.8, "y"],
	"grass_large": [0.8, "y"],
	"grass": [0.5, "y"],
	"flower_redA": [0.5, "y"],
	"flower_yellowA": [0.5, "y"],
	"mushroom_red": [0.3, "y"],
	"stump_round": [0.9, "y"],
	"tent_smallOpen": [2.4, "y"],
	"campfire_logs": [1.2, "xz"],
	"pot_large": [0.5, "y"],
	"log_stack": [1.2, "y"],
	"path_stone": [0.9, "xz"],
	"fence_simple": [1.1, "y"],
	"bridge_wood": [3.0, "xz"],
	# --- KayKit 中世纪（六边形包，整体偏小约 4.3 倍）---
	"building_home_A_blue": [4.0, "y"],
	"building_home_B_blue": [4.2, "y"],
	"building_castle_blue": [17.0, "y"],
	"building_church_blue": [9.0, "y"],
	"building_tavern_blue": [6.0, "y"],
	"building_market_blue": [5.0, "y"],
	"building_mine_blue": [5.5, "y"],
	"building_lumbermill_blue": [6.0, "y"],
	"building_watermill_blue": [7.0, "y"],
	"building_windmill_blue": [9.0, "y"],
	"building_tower_A_blue": [9.0, "y"],
	"building_tower_base_blue": [6.0, "y"],
	"building_well_blue": [2.5, "y"],
	"building_blacksmith_blue": [4.5, "y"],
	"building_barracks_blue": [5.0, "y"],
	"building_archeryrange_blue": [4.5, "y"],
	"wall_straight": [3.0, "y"],
	"wall_corner_A_outside": [3.0, "y"],
	"wall_straight_gate": [3.6, "y"],
	"fence_wood_straight": [1.3, "y"],
	"building_bridge_A": [8.0, "xz"],
	"building_scaffolding": [5.0, "y"],
	"building_stage_A": [4.0, "xz"],
	"projectile_catapult": [3.5, "xz"],
	"tree_single_A": [6.0, "y"],
	"trees_A_large": [7.0, "y"],
	"tree_single_A_cut": [3.0, "y"],
	"rock_single_A": [1.4, "max"],
	"rock_single_C": [1.8, "max"],
	"waterlily_A": [0.8, "xz"],
	"mountain_A_grass": [12.0, "xz"],
	# --- KayKit 原型件（作者的标准尺度：1 unit = 1 米，模块 4 米）---
	"Barrel_A": [0.9, "y"],
	"Box_A": [0.7, "max"],
	"Pallet_Large": [1.2, "xz"],
	"table_medium": [1.4, "xz"],
	"Floor": [4.0, "xz"],
	"Wall": [4.0, "xz"],
	"Door_A": [2.1, "y"],
	"Primitive_Stairs": [2.0, "y"],
	"Coin_A": [0.2, "max"],
	"target": [1.0, "y"],
	# --- Quaternius 生存包 ---
	"Bonfire": [0.9, "xz"],
	"Tent": [2.4, "y"],
	"FirstAidKit": [0.4, "xz"],
	"Backpack": [0.5, "y"],
	"Axe": [0.7, "max"],
	"Knife": [0.3, "max"],
	"Shovel": [1.1, "max"],
	"WaterBottle_1": [0.25, "y"],
	"Can_Closed": [0.15, "y"],
	"WoodLog": [1.0, "max"],
	"Pot": [0.35, "xz"],
	"Pan": [0.3, "xz"],
	"Torch": [0.5, "max"],
	"BearTrap_Open": [0.5, "xz"],
	"Radio": [0.3, "max"],
	"PropaneTank": [0.4, "y"],
	"Raft": [2.2, "xz"],
	"Compass_Open": [0.12, "max"],
	"Matchbox": [0.06, "max"],
	"FlareGun": [0.25, "max"],
	# --- Quaternius 自然包 ---
	"CommonTree_1": [8.0, "y"],
	"CommonTree_Autumn_1": [8.0, "y"],
	"BirchTree_1": [9.0, "y"],
	"PineTree_1": [10.0, "y"],
	"Willow_1": [7.0, "y"],
	"CommonTree_Dead_1": [7.0, "y"],
	"Bush_1": [1.2, "y"],
	"Cactus_1": [1.6, "y"],
	"Rock_1": [1.2, "max"],
	"Grass": [0.5, "y"],
	"TreeStump": [0.7, "y"],
	"Rock_Moss_1": [1.0, "max"],
}

## 扫描这些目录，按文件名匹配 TARGETS
const SCAN_DIRS := [
	"res://assets/models",
	"res://assets/models/thirdparty/kenney_nature",
	"res://assets/models/thirdparty/kenney_survival",
]
const OUT := "res://assets/models/scale_catalog.json"


func _initialize() -> void:
	var rows: Array = []
	var missed: Array[String] = []
	var by_name := {}

	for dir in SCAN_DIRS:
		var d := DirAccess.open(dir)
		if d == null:
			continue
		for f in d.get_files():
			var low := f.to_lower()
			if not (low.ends_with(".glb") or low.ends_with(".gltf")):
				continue
			var base := f.get_basename()
			if by_name.has(base):
				continue
			var path: String = dir.path_join(f)
			var res = load(path)
			if res == null or not (res is PackedScene):
				continue
			var inst: Node = (res as PackedScene).instantiate()
			var box := _aabb(inst)
			inst.free()
			by_name[base] = true

			var t = TARGETS.get(base, null)
			if t == null:
				missed.append(base)
				continue
			var target: float = float(t[0])
			var axis: String = String(t[1])
			var cur: float = _axis_size(box, axis)
			if cur < 1e-4:
				missed.append(base + "(量不到)")
				continue
			var k: float = target / cur
			rows.append({
				"model": base, "path": path, "axis": axis,
				"target_m": target, "measured_m": round(cur * 1000.0) / 1000.0,
				"scale": round(k * 10000.0) / 10000.0,
			})

	rows.sort_custom(func(a, b): return String(a["model"]) < String(b["model"]))
	print("%-24s %5s %9s %9s %8s" % ["模型", "轴", "现状(m)", "目标(m)", "系数"])
	print("-".repeat(62))
	for r in rows:
		print("%-24s %5s %9.3f %9.2f %8.2f"
				% [r["model"], r["axis"], r["measured_m"], r["target_m"], r["scale"]])
	if not missed.is_empty():
		print("\n未列入标定表的模型 %d 个（保持 1.0 倍，用模型自带尺度）：" % missed.size())
		print("  ", ", ".join(missed.slice(0, 40)))

	var fh := FileAccess.open(OUT, FileAccess.WRITE)
	if fh == null:
		push_error("写不了 %s" % OUT)
	else:
		fh.store_string(JSON.stringify({"note":
			"由 measure_scales.gd 生成：每个模型的缩放系数 = 目标真实尺寸 / 实测尺寸。"
			+ "摆放时读这张表自动缩放，改目标尺寸只需重跑工具。",
			"catalog": rows}, " ", false))
		fh.close()
		print("\n标定表 -> %s（%d 条）" % [OUT, rows.size()])
		print("总检查 %d 个模型" % by_name.size())
	quit(0)


func _axis_size(box: AABB, axis: String) -> float:
	match axis:
		"y":
			return box.size.y
		"xz":
			return maxf(box.size.x, box.size.z)
		_:
			return maxf(box.size.x, maxf(box.size.y, box.size.z))


func _aabb(root: Node) -> AABB:
	var acc := AABB()
	var started := false
	var stack: Array = [[root, Transform3D.IDENTITY]]
	while not stack.is_empty():
		var item: Array = stack.pop_back()
		var n: Node = item[0]
		var xf: Transform3D = item[1]
		if n is Node3D:
			xf = xf * (n as Node3D).transform
		if n is VisualInstance3D:
			var b: AABB = xf * (n as VisualInstance3D).get_aabb()
			if started:
				acc = acc.merge(b)
			else:
				acc = b
				started = true
		for c in n.get_children():
			stack.append([c, xf])
	return acc

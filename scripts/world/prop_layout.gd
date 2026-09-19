extends Node3D
## 场景摆件：把 assets/models 里的低多边形资产按 1 米网格摆到地面上。
##
## ⚠️ 为什么是**运行时组件**，而不是「用工具生成一份 .tscn」：
##   生成式的做法（`PackedScene.pack()` + `ResourceSaver.save()`）是**快照**语义 ——
##   它会把整个基础关卡内联进产物，于是「用来截图的场景」和「玩家启动的场景」
##   变成了两个不同的东西。
##   实测栽过：截图里满屏树木和地台，玩家一键启动后只有光秃秃的地面，
##   因为 `run/main_scene` 指向的那个场景里根本没有这些摆件。
##   做成运行时组件之后，**关卡只有一个**，截图与游戏永远是同一份内容。
##
##   顺带也绕开了另两个坑：pack() 不保存 MultiMesh 实例数据（见 clutter_scatter.gd）；
##   以及 pack() 会把子场景整棵内联、改一次基础场景就得重跑一次生成脚本。
##
## 摆放数据放在 `groups` 的**导出默认值**里，而不是散在 _ready 里的字面量：
## 这样既能直接跑，也能在 Inspector 里按关卡覆盖（将来的手作关卡会覆盖它）。
##
## ⚠️ 摆件目前**没有碰撞体**。M2 做建造系统时再按建筑件一起加。

const MODEL_DIR := "res://assets/models"
## 第三方素材在本项目里的相对路径前缀（`MODEL_DIR` 之下）。
## 2026-09-19 起树木/岩石/植被/道具全部改用 Kenney Nature Kit（CC0），
## 项目配色也以 Kenney 为准 —— 详见 AGENTS.md「第三方素材」一节。
const KENNEY := "thirdparty/kenney_nature/"

## 尺寸标定表。**每个模型按「目标真实尺寸」自动缩放**，不再用模型自带的量纲。
##
## ⚠️ 曾经这里是裸的 `inst.scale = Vector3.ONE`，结果是 Kenney 的树只有 1.71 米 ——
##    比 1.8 米的玩家还矮。标定表由 scripts/tools/measure_scales.gd 生成。
const ModelScale = preload("res://scripts/world/model_scale.gd")

## 摆放分组。每组一个字典：
##   model        String  —— assets/models 下的模型名（不带 .glb）
##   cells        Array   —— [[x, z], ...]，**1 米网格的整数格点**，与该格对齐
##   y            float   —— 额外抬高（米）。用来叠地基楼层，默认 0
##   jitter_yaw   bool    —— 是否给实例加朝向抖动，默认 true
##                           ⚠️ 需要**严丝合缝拼接**的东西（地基、墙）必须设 false。
##                           实测栽过：给地基块也加了抖动，4x4 的地台被转成歪斜的一堆，
##                           互相重叠还漏缝，看起来像建模事故。
##                           抖动只适合树、石头这类天然散乱的东西。
##
## 密度是调过的：第一版塞了 40 多棵树，画面变成「一片树冠」，读不出这是个建造游戏。
## 参考游戏的构图是「开阔地面 + 一栋建筑 + 四周有树」，所以中间必须留空。
## 密度与间距都是跟着**标定后的真实尺寸**调的，不是跟着模型原始尺寸。
##
## ⚠️ 间距必须 ≥ 物件尺寸，否则会互相穿插。实测踩过：树的原始模型只有 1.7 米，
##    手工摆位就按 1~2 米格距写的；做完尺寸标定树变成 7~8 米之后，
##    同一份坐标把十几棵树叠成一坨，看起来像建模事故。
##    现在树间距 9~14 米、灌木 3~5 米、营地道具各自留出真实占位。
@export var groups: Array[Dictionary] = [
	# ---------- 树木（Kenney Nature Kit，CC0）：间距 9~14 米 ----------
	{"model": KENNEY + "tree_oak", "cells": [[-14, 9], [-24, -6], [16, 18]]},
	{"model": KENNEY + "tree_default", "cells": [[-11, -16], [19, 9], [-27, 14]]},
	{"model": KENNEY + "tree_detailed", "cells": [[17, 13], [-18, 4], [26, -9]]},
	{"model": KENNEY + "tree_fat", "cells": [[20, -7], [-16, -8], [11, 21], [-26, 0]]},
	{"model": KENNEY + "tree_cone", "cells": [[13, 15], [22, 0], [-9, -22]]},
	{"model": KENNEY + "tree_cone", "cells": [[29, 6], [-31, 8]]},
	# ---------- 岩石：间距 4~8 米 ----------
	{"model": KENNEY + "rock_largeA", "cells": [[-6, 7], [13, -6], [-17, 3], [19, 19]]},
	{"model": KENNEY + "rock_tallA", "cells": [[-4, 10], [9, -11], [21, -3], [1, -13], [-23, 18]]},
	{"model": KENNEY + "rock_smallFlatA", "cells": [[-8, 3], [15, -13], [5, 13], [25, 7]]},
	# ---------- 植被：间距 3~5 米 ----------
	{"model": KENNEY + "plant_bush", "cells": [[-3, -6], [12, 7], [-19, -11]]},
	{"model": KENNEY + "plant_bushLarge", "cells": [[10, -16], [-28, 3]]},
	{"model": KENNEY + "grass_large", "cells": [[8, 6], [-13, 15], [25, -13]]},
	{"model": KENNEY + "flower_redA", "cells": [[2, -4], [14, 10], [-9, -17]]},
	{"model": KENNEY + "flower_yellowA", "cells": [[-5, -2], [18, 4], [6, -10]]},
	{"model": KENNEY + "mushroom_red", "cells": [[-10, 10], [4, -7], [21, 14]]},
	{"model": KENNEY + "stump_round", "cells": [[-14, 0], [12, 3], [23, -5]]},
	# ---------- 营地：帐篷/篝火/锅/木堆，占位按真实尺寸留 ----------
	{"model": KENNEY + "tent_smallOpen", "cells": [[-9, 4]]},
	{"model": KENNEY + "campfire_logs", "cells": [[-5, 5]]},
	{"model": KENNEY + "pot_large", "cells": [[-12, 7]]},
	{"model": KENNEY + "log_stack", "cells": [[-3, 9], [7, -4]]},
	# ---------- 石板小径：通向地基台，节距 = 石板尺寸 ----------
	{"model": KENNEY + "path_stone", "jitter_yaw": false,
		"cells": [[3, -5], [3, -4], [3, -3], [4, -2]]},
	# ---------- 木栅栏：节距 = 栅栏段宽度，必须严丝合缝 ----------
	{"model": KENNEY + "fence_simple", "jitter_yaw": false,
		"cells": [[-14, 8], [-13, 8], [-12, 8], [-12, 9]]},
	# ---------- 地基平台：**仍是本项目自己的 1 米模块** ----------
	# 4x4 底座 + 居中 2x2 抬升，叠成有台阶的高台。
	# 为什么不做「3 层」：三层叠出来是一道**脊**而不是台阶，看起来像建模事故；
	# 同心两层读起来才是「有意的台子」。只做一层时它平贴地面，45 度俯视下像块地毯 ——
	# 必须有可见的立面。放在玩家右前方，不挡出生点。
	# jitter_yaw = false：地基必须严格对齐网格，转一点点就拼不上了。
	{"model": "foundation_1x1", "jitter_yaw": false, "cells": [
		[1, -1], [2, -1], [3, -1], [4, -1],
		[1, 0], [2, 0], [3, 0], [4, 0],
		[1, 1], [2, 1], [3, 1], [4, 1],
		[1, 2], [2, 2], [3, 2], [4, 2],
	]},
	{"model": "foundation_1x1", "jitter_yaw": false, "y": 0.19,
		"cells": [[2, 0], [3, 0], [2, 1], [3, 1]]},
]

## 是否把 y 吸附到地形高度。关掉则全部落在 y = 0（地形有起伏时树会浮空或埋掉）
@export var follow_terrain: bool = true
## 朝向抖动的总开关（单组可用 jitter_yaw 覆盖）。
## 用格子坐标做哈希，确定性 —— 截图对比才有意义
@export var yaw_jitter: bool = true

var _terrain: Node = null


func _ready() -> void:
	if follow_terrain:
		_terrain = _find_terrain()

	var total: int = 0
	for g in groups:
		total += _place_group(g)
	print("[props] 摆放 %d 个实例（%d 组）" % [total, groups.size()])


func _place_group(g: Dictionary) -> int:
	var model: String = String(g.get("model", ""))
	var cells: Array = g.get("cells", [])
	var y_off: float = float(g.get("y", 0.0))
	if model == "" or cells.is_empty():
		push_error("[props] 分组缺少 model 或 cells: %s" % str(g))
		return 0

	var path: String = "%s/%s.glb" % [MODEL_DIR, model]
	if not ResourceLoader.exists(path):
		push_error("[props] 模型不存在: %s（先跑一次 --import）" % path)
		return 0
	var ps: PackedScene = load(path)
	if ps == null:
		push_error("[props] 载入失败: %s" % path)
		return 0

	var jitter: bool = yaw_jitter and bool(g.get("jitter_yaw", true))
	var k: float = ModelScale.factor_for_path(model)
	# 注意用 get_file()：标定表的键是**文件名**，传完整路径会查不到，
	# 于是明明登记过的模型也报「未标定」（缩放其实是对的，只有警告误报）。
	if not ModelScale.has_entry(model.get_file()):
		push_warning("[props] %s 不在尺寸标定表里，按 1.0 倍摆放（尺度可能与其它物件不搭）"
				% model)

	var n: int = 0
	for cell in cells:
		var cx: int = int(cell[0])
		var cz: int = int(cell[1])
		var inst: Node3D = ps.instantiate()
		inst.name = "%s_%d_%d" % [model, cx, cz]
		inst.scale = Vector3(k, k, k)
		inst.position = Vector3(float(cx), _ground_y(float(cx), float(cz)) + y_off, float(cz))
		if jitter:
			# 让重复实例朝向不同，避免一眼看出是克隆体。
			# 用格子坐标算而不是随机数：同一份数据每次结果一致，截图对比才有意义。
			inst.rotation_degrees = Vector3(0.0, float((cx * 47 + cz * 29) % 360), 0.0)
		add_child(inst)
		n += 1
	return n


## 世界坐标处的地面高度。没有地形时退回 0。
##
## ⚠️ M2 做建造系统时要处理得更讲究：相邻格高度不同时，地基之间会出现台阶与缝。
## 现在这块地台整个落在出生点的压平区里（半径 6 米内高度恒为 0），所以是平的 ——
## 但**只要把地台往外挪就会暴露这个问题**。
func _ground_y(x: float, z: float) -> float:
	if _terrain == null:
		return 0.0
	return float(_terrain.call("height_at", x, z))


## 从自己往上找带 height_at 的 Terrain 节点。用 has_method 判断而不是检查类型，
## 避免和 terrain.gd 产生硬耦合（也绕开 class_name 在 headless 下读不到的问题）。
##
## ⚠️ 必须带**深度兜底**：关卡是「基础地形场景 + 摆件」两层结构
## （见 scenes/levels/level_01.tscn），Terrain 不在本节点的兄弟层级，
## 而是在被实例进来的基础场景里面 —— 只查同级会静默找不到，
## 于是摆件全部落在 y=0（地形有起伏时表现为树浮在半空或埋进山里，且不报错）。
func _find_terrain() -> Node:
	var p: Node = get_parent()
	while p != null:
		var t: Node = p.get_node_or_null("Terrain")
		if t != null and t.has_method("height_at"):
			return t
		t = _deep_find(p)
		if t != null:
			return t
		p = p.get_parent()
	return null


func _deep_find(root: Node) -> Node:
	for c in root.get_children():
		if c.name == "Terrain" and c.has_method("height_at"):
			return c
		var r: Node = _deep_find(c)
		if r != null:
			return r
	return null

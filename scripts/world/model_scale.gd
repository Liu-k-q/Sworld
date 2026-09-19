extends RefCounted
## 模型尺寸标定：读 `assets/models/scale_catalog.json`，给出每个模型该缩放多少倍。
##
## ## 为什么要有这一层
## 实测各素材包的量纲互不相同，**同一包内也不自洽**。
## 最刺眼的例子：项目里在用的 Kenney 树实测只有 1.71 米高，
## 而玩家胶囊是 1.8 米 —— **树比人矮**。这不是美术风格问题，是没做标定。
##
## Kenney Nature 里各模型的实测系数从 1.71（花）到 7.82（胖树）不等，
## 所以「每包一个系数」也不成立，必须逐个模型声明目标真实尺寸。
## 标定表由 `scripts/tools/measure_scales.gd` 生成：系数 = 目标米数 / 实测米数。
##
## ## 用法
##     const ModelScale = preload("res://scripts/world/model_scale.gd")
##     var k := ModelScale.factor_for("tree_oak")   # 没有登记则返回 1.0
##
## 刻意**不用 class_name**：类名注册写进 .godot/global_script_class_cache.cfg，
## 只有编辑器导入流程会刷新；用 `--headless --script` 跑工具时读不到，
## 会报 "Could not find type" 并连带让引用它的脚本编译失败。preload + 静态函数没有这个问题。

const CATALOG_PATH := "res://assets/models/scale_catalog.json"

static var _cache: Dictionary = {}
static var _loaded: bool = false


static func _ensure() -> void:
	if _loaded:
		return
	_loaded = true
	if not FileAccess.file_exists(CATALOG_PATH):
		push_warning("[ModelScale] 找不到标定表 %s，全部按 1.0 倍处理" % CATALOG_PATH)
		return
	var f := FileAccess.open(CATALOG_PATH, FileAccess.READ)
	if f == null:
		push_warning("[ModelScale] 打不开标定表")
		return
	var txt := f.get_as_text()
	f.close()
	var doc = JSON.parse_string(txt)
	if typeof(doc) != TYPE_DICTIONARY or not doc.has("catalog"):
		push_warning("[ModelScale] 标定表格式不对")
		return
	for row in doc["catalog"]:
		_cache[String(row["model"])] = float(row["scale"])


## 传入模型**文件名（不含扩展名）**，返回缩放系数。未登记返回 1.0。
static func factor_for(model_name: String) -> float:
	_ensure()
	return float(_cache.get(model_name, 1.0))


## 传入形如 "thirdparty/kenney_nature/tree_oak" 的路径，自动取末段做查询。
static func factor_for_path(res_path: String) -> float:
	return factor_for(res_path.get_file())


static func has_entry(model_name: String) -> bool:
	_ensure()
	return _cache.has(model_name)


static func size() -> int:
	_ensure()
	return _cache.size()

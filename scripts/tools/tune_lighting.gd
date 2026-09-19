extends SceneTree
## 一次性：把 test_ground.tscn 的灯光 / 环境 / 地面材质调到对齐 Len's Island 的实测值，
## 然后让引擎自己把文件写回去。
##
## 为什么不手改 .tscn：
##   光照的 rotation 在文件里存成 12 个浮点，方向极易写反，
##   而「太阳从地下照上来」这种错编译不报、运行也不报，只表现为画面莫名其妙。
##   所以统一由引擎序列化（同 AGENTS.md 里 pack()/InputMap 的做法）。
##
## ⚠️ 校验时注意：.tscn 里 Transform3D 的 9 个数是**行主序**
##   （m00,m01,m02, m10,m11,m12, m20,m21,m22），不是三根轴向量。
##   轴向量要按列取：(m00,m10,m20) 才是 X 轴。按行读会把高度角算反号，
##   实测踩过：同一个文件按行读得 +36.0 度（正确）、按列读得 -23.2 度（假的"太阳从地下照"）。
##   判据很简单 —— 引擎写入时你指定的高度角是多少，哪种读法还原得出来就是哪种。
##
## 目标值来自 analyze_style.py 对 Len's Island 官方截图的实测：
##   饱和度 0.51 / 暗部占比 40% / 明度标准差 0.17 / 动态范围 0.52
## 本项目改造前：0.17 / 5.5% / 0.083 / 0.278
##
## 跑法：
##   godot_console.exe --headless --path . --script res://scripts/tools/tune_lighting.gd

const LEVEL := "res://scenes/levels/test_ground.tscn"

# 太阳高度角越低，阴影越长、暗部越多。36 度是「有明确投影但不夸张」的位置。
const SUN_ELEVATION_DEG := 36.0
const SUN_AZIMUTH_DEG := 48.0
const SUN_ENERGY := 2.8
# 阴影边缘软一点。纯硬边在风格化画面里会显得廉价。
const SUN_ANGULAR_DISTANCE := 0.6

# 环境光能量是「暗部占比」的主开关：0.55 -> 0.20 才能让阴影真正变暗。
# 第一轮用 0.25，暗部到 24.6%（目标 39.8%），所以再压一档。
const AMBIENT_ENERGY := 0.2
# Filmic 的默认值是 1.0。旧的 3.0 把高光整个压没了（实测亮部占比 0.0%）。
const TONEMAP_WHITE := 1.0

# 地面改成「土 × 草」斑驳混合。两个色的 HSL 饱和度都在 0.50~0.55，
# 对齐参考的 0.51；旧版的单一橄榄绿只有 0.173。
const GROUND_PARAMS := {
	# 两次实测的结论：
	#   土色 0.42/草 0.16 -> 明度几乎相同，明度标准差上不去（对比 0.136）
	#   土色 0.52/草 0.11 -> 对比上去了（0.156）但整幅过亮、饱和度被稀释到 0.437
	# 取中间：相对亮度 0.338 vs 0.194（差 1.74 倍），既拉开明度又不过曝。
	"grass_color": Color(0.12, 0.23, 0.06),
	"dirt_color": Color(0.46, 0.32, 0.16),
	"minor_line_color": Color(0.09, 0.16, 0.045),
	"major_line_color": Color(0.54, 0.45, 0.26),
	# 0.055 时一个基础波长约 18 米，视野里只有一两个斑块 —— 看起来还是「一片平涂」。
	# 提到 0.14（约 7 米一个波长）才能在 20 米视野里看出真正的斑驳。
	"patch_scale": 0.14,
	# 1.9 会让草地边界硬到读成「迷彩漆」，1.35 才像植被的自然过渡。
	"patch_contrast": 1.35,
	"macro_scale": 0.32,
	"macro_strength": 0.14,
	"grain_scale": 2.6,
	"grain_strength": 0.16,
	# 法线起伏：这是「不再是平面贴图」的关键一层。只写 ALBEDO 的话，
	# 程序化噪声在光照里完全不可见，渲染出来就是一张画了花纹的平板。
	"bump_scale": 7.0,
	"bump_amplitude": 0.010,
	"bump_strength": 1.0,
	"cell_size": 1.0,
	"major_every": 10.0,
	# 线宽改成世界单位（米）。原来用像素，抗锯齿好看但没法参与法线计算。
	"minor_width": 0.018,
	"major_width": 0.030,
	"groove_slope": 0.6,
}


func _initialize() -> void:
	print("=== 调整灯光 / 环境 / 地面材质 ===")
	var scene: PackedScene = load(LEVEL)
	if scene == null:
		push_error("载入失败: %s" % LEVEL)
		quit(1)
		return
	var root: Node3D = scene.instantiate()

	_tune_environment(root)
	_tune_sun(root)
	_tune_ground(root)
	_report(root)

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


func _tune_environment(root: Node3D) -> void:
	var we: WorldEnvironment = root.get_node_or_null("WorldEnvironment") as WorldEnvironment
	if we == null or we.environment == null:
		push_error("找不到 WorldEnvironment 或 environment 为空")
		return
	var env: Environment = we.environment
	env.ambient_light_source = 3        # AMBIENT_SOURCE_SKY：用天空色给暗部补冷调
	env.ambient_light_energy = AMBIENT_ENERGY
	env.tonemap_mode = 2                # TONE_MAPPER_FILMIC（AGX 会大幅去饱和，风格化不该用）
	env.tonemap_white = TONEMAP_WHITE
	env.ssao_enabled = true
	env.ssao_radius = 3.0
	env.ssao_intensity = 3.0
	env.ssao_power = 2.0
	env.adjustment_enabled = true
	env.adjustment_saturation = 1.12    # 只做微调，主体靠材质本身，别靠后置拉
	env.adjustment_contrast = 1.05
	print("  环境: 环境光 %.2f | tonemap_white %.1f | SSAO 半径 %.1f 强度 %.1f | 后置饱和 x%.2f"
			% [env.ambient_light_energy, env.tonemap_white,
			   env.ssao_radius, env.ssao_intensity, env.adjustment_saturation])


func _tune_sun(root: Node3D) -> void:
	var sun: DirectionalLight3D = root.get_node_or_null("Sun") as DirectionalLight3D
	if sun == null:
		push_error("找不到 Sun")
		return
	sun.rotation_degrees = Vector3(-SUN_ELEVATION_DEG, SUN_AZIMUTH_DEG, 0.0)
	sun.light_energy = SUN_ENERGY
	sun.shadow_enabled = true
	sun.light_angular_distance = SUN_ANGULAR_DISTANCE
	sun.directional_shadow_max_distance = 120.0
	print("  太阳: 高度角 %.0f 度 | 方位 %.0f 度 | 能量 %.1f | 边缘柔度 %.1f"
			% [SUN_ELEVATION_DEG, SUN_AZIMUTH_DEG, SUN_ENERGY, SUN_ANGULAR_DISTANCE])


func _tune_ground(root: Node3D) -> void:
	var mesh: MeshInstance3D = root.get_node_or_null("Ground/GroundMesh") as MeshInstance3D
	if mesh == null:
		# 地面已换成程序化地形（Terrain 节点），它的材质参数由 terrain.gd 自己管，
		# 在 setup_terrain.gd 里调。这里安静跳过，不是错误。
		print("  地面: 无 GroundMesh（已换成程序化地形），跳过")
		return
	var mat: ShaderMaterial = mesh.material_override as ShaderMaterial
	if mat == null:
		push_error("地面没有 ShaderMaterial")
		return
	for key in GROUND_PARAMS:
		mat.set_shader_parameter(key, GROUND_PARAMS[key])
	print("  地面: 已写入 %d 个 shader 参数" % GROUND_PARAMS.size())


func _report(root: Node3D) -> void:
	print("  ---- 自检 ----")
	var sun: DirectionalLight3D = root.get_node_or_null("Sun") as DirectionalLight3D
	if sun != null:
		# 灯沿自身 -Z 照射。y 分量为负才说明是从上方照下来。
		var dir: Vector3 = -sun.global_transform.basis.z
		print("    太阳照射方向 = (%.3f, %.3f, %.3f)  y 必须为负" % [dir.x, dir.y, dir.z])
		print("    等效高度角 = %.1f 度" % rad_to_deg(asin(-dir.y)))
	var mesh: MeshInstance3D = root.get_node_or_null("Ground/GroundMesh") as MeshInstance3D
	if mesh != null:
		var mat: ShaderMaterial = mesh.material_override as ShaderMaterial
		if mat != null:
			var g: Variant = mat.get_shader_parameter("grass_color")
			var d: Variant = mat.get_shader_parameter("dirt_color")
			print("    地面草色 = %s | 土色 = %s" % [str(g), str(d)])

extends Node3D
## 程序化地形：高度场 -> 平滑着色的三角网格 + HeightMapShape3D 碰撞。
##
## 为什么是「连续高度场」而不是台阶式：
##   用户明确要「有斜面、有平滑，陡处也不要台阶」。参考 Len's Island 的做法是
##   「大块台面 + 倒角边缘」，观感是连续斜面。这里用 1 米采样的高度场，
##   顶点**共享** + 解析法线，得到连续过渡的坡面；剪影仍是低多边形的硬边，
##   与项目其它资产的美术语言一致。
##
## 为什么在**运行时**生成，不烘进场景：
##   129x129 的网格有 1.6 万顶点，烘进 .tscn 会让场景文件涨到近 MB；
##   而且起伏/频率/种子都是可调参数，烘焙就等于每改一次都要重跑构建脚本。
##
## 给 M2 建造系统的接口（这是设计这个类时最要紧的部分）：
##   height_at(x, z)  —— 世界坐标处的地面高度。**纯函数**，节点还没入树也能调
##   normal_at(x, z)  —— 世界坐标处的地面法线
##   slope_at(x, z)   —— 0 = 水平，1 = 垂直
##   建造系统靠这三个把地基贴到地面上、并判断某格能不能建。

@export_group("高程图（真实数据，优先于噪声）")
## 公有领域的真实高程数据（.workbuddy/tools/dem_terrain.py 从 USGS 3DEP / SRTM 导出）。
##
## 为什么必须用真实数据而不是噪声：
##   fbm / 值噪声能做出「起伏」，但做不出真实地貌的**结构** ——
##   支流按分形汇入主河的排水网络、山脊的分支与鞍部、河谷两侧的阶地。
##   噪声的坡度分布是均匀且各向同性的，所以整张图「哪儿都一样」，
##   一眼就能看出是数学函数而不是地方。
##
## 设了这张图就**完全不再走噪声分支**。为空则退回程序化地形（保留旧行为，
## 也给测试场景用）。
@export var heightmap: Texture2D
## 高程图覆盖的世界边长（米）。应与 `size_cells * cell_size` 一致，
## 不一致会导致地形被拉伸（不会报错，只是比例不对）。
@export var heightmap_world_size: float = 256.0
## 高程图里 0 对应的绝对高程（米）。
##
## ⚠️ 高度**不能在这里重新归一化到 0..range**。窗口是对准平地块中心取的，
##    导出时刻意让「出生点地面」落在标注的高程上；再按 min/max 归一化会把
##    出生点整体抬离 y=0，玩家一开局就埋进地里或悬在空中。
@export var heightmap_height_min: float = -40.0
## 高程图覆盖的高度跨度（米）
@export var heightmap_height_range: float = 60.0
## 基准高程（米）= 高程图中心处的地面海拔。
##
## 高程图里存的是**绝对海拔**（实测 413~525 米这种量级），
## 而游戏世界里出生点必须落在 y=0。这个值就是两者的差值来源：
## 实际高度 = 海拔 - 基准高程，于是「窗口中心」正好是 0 米。
## 取值直接抄导出时生成的 .json 里的 center_elev_m。
@export var heightmap_height_base: float = 0.0

@export_group("范围")
## 地形覆盖多少格。实际边长 = size_cells * cell_size 米
@export var size_cells: int = 128
## 采样间距。**必须与建造网格一致**，否则地基会对不上地面
@export var cell_size: float = 1.0
@export var terrain_seed: int = 20260919

@export_group("起伏")
## 主要起伏高度（米）。山脊到谷底的量级
@export var amplitude: float = 7.0
## 主频。波长约 1/frequency 米。0.011 -> 约 90 米
@export var frequency: float = 0.011
@export var octaves: int = 4
## 平坦度掩码的频率：决定「多大一片是平地、多大一片是丘」
@export var flat_frequency: float = 0.009
## 掩码偏置。往正走 = 更多起伏，往负走 = 更多平地
@export var flat_bias: float = 0.0
## 细碎起伏
@export var detail_amplitude: float = 0.45
@export var detail_frequency: float = 0.11

@export_group("出生点")
## 完全压平的半径：玩家要有平地开局，也让 M1 的落地验收仍然成立
##
## ⚠️ 用真实高程图时应当设为 0。高程窗口在挑选阶段就已经**对准了一块真实存在的
##    平地块的中心**（见 dem_terrain.py 的找平地块 + 重新居中），
##    再人工压平反而会把真实地貌切出一个突兀的圆盘。
@export var spawn_flat_radius: float = 10.0
## 从压平过渡到自然地形的半径
@export var spawn_blend_radius: float = 26.0

@export_group("材质")
@export var terrain_shader: Shader
@export var grass_low: Color = Color(0.10, 0.20, 0.05)
@export var grass_mid: Color = Color(0.15, 0.30, 0.08)
@export var grass_high: Color = Color(0.36, 0.40, 0.13)
@export var rock_color: Color = Color(0.34, 0.35, 0.37)
@export var dirt_color: Color = Color(0.44, 0.31, 0.15)
@export var height_low: float = -6.0
@export var height_high: float = 7.0
@export var rock_slope_start: float = 0.28
@export var rock_slope_end: float = 0.55
@export var rock_max: float = 0.85
@export var dirt_blend: float = 0.35
@export var grain_strength: float = 0.16
@export var bump_amplitude: float = 0.006
## 建造网格线的显示强度。**默认 0 = 地形上不画网格。**
##
## 网格是「建造模式」的操作反馈，不是地表纹理。常驻显示会让地面读成
## 「贴了格线的平板」，把刚做出来的地形起伏整个盖掉（已实测确认）。
## M2 进入建造模式时临时拉到 0.6~1.0，退出时归零。
@export var grid_alpha: float = 0.0

var _n_base: FastNoiseLite
var _n_flat: FastNoiseLite
var _n_detail: FastNoiseLite

## 高程表：n×n 的浮点数组，单位米。非空时 height_at 走这张表的双线性插值。
var _field := PackedFloat32Array()
var _fn: int = 0
var _field_half: float = 0.0
var _field_step: float = 1.0


func _ready() -> void:
	_build()


# ---------------------------------------------------------------- 高程表

## 载入高程图到一张浮点表。世界坐标 -> 表坐标是线性映射，
## 采样用双线性插值，保证 `height_at` 是连续的（M1 的落地验收与 M2 的地基贴合都依赖这一点）。
##
## 高度用 **RGB 三通道存 16 位**（R = 高字节，G = 低字节，B 未用）：
##   只存 8 位灰度的话，20 米高度只有 256 级 = 每级 7.8 厘米。
##   而 5° 缓坡在 1 米格距上每格只升 8.7 厘米 —— 量化误差和真实坡降同量级，
##   会在缓坡上踩出**肉眼可见的台阶**，等于把刚消掉的「台阶感」又请回来。
##   16 位是 65536 级（0.03 厘米），彻底不会成为瓶颈。
##
## ⚠️ 读像素用 `Image.get_pixel` 会很慢（每顶点一次属性访问）。这里一次性
## 把整张图摊进 PackedFloat32Array，采样时只做数组索引。
func _ensure_field() -> void:
	if not _field.is_empty() or heightmap == null:
		return
	var img: Image = heightmap.get_image()
	if img == null:
		push_error("[terrain] 高程图取不到图像，退回噪声")
		return
	img = img.duplicate()
	img.convert(Image.FORMAT_RGB8)
	var w: int = img.get_width()
	var h: int = img.get_height()
	_field.resize(w * h)
	var raw := PackedFloat32Array()
	raw.resize(w * h)
	for j in h:
		for i in w:
			var px: Color = img.get_pixel(i, j)
			var hi_b: int = int(round(px.r * 255.0))
			var lo_b: int = int(round(px.g * 255.0))
			raw[j * w + i] = float(hi_b * 256 + lo_b)   # 0 .. 65535
	# 线性映射到**相对于基准高程**的高度，不做 min/max 归一化
	# （理由见 heightmap_height_min / heightmap_height_base 的说明）。
	# 减掉 base 之后，窗口中心（也就是出生点脚下）正好是 y = 0。
	var k_scale: float = heightmap_height_range / 65535.0
	var offset: float = heightmap_height_min - heightmap_height_base
	for k in raw.size():
		_field[k] = offset + raw[k] * k_scale
	_fn = w
	_field_half = heightmap_world_size * 0.5
	_field_step = heightmap_world_size / float(max(1, w - 1))
	print("[terrain] 高程图 %d x %d 已载入，世界边长 %.0f 米，"
			% [w, h, heightmap_world_size])
	print("[terrain]   绝对海拔 %.1f ~ %.1f 米，基准高程 %.1f 米；"
			% [heightmap_height_min, heightmap_height_min + heightmap_height_range,
			   heightmap_height_base])
	print("[terrain]   世界内高度 %.1f ~ %.1f 米（中心为 0）"
			% [offset, offset + heightmap_height_range])


## 从高程表双线性插值取高度。边界外按边缘夹取。
func _sample_field(x: float, z: float) -> float:
	var fx: float = (x + _field_half) / _field_step
	var fz: float = (z + _field_half) / _field_step
	fx = clampf(fx, 0.0, float(_fn - 1))
	fz = clampf(fz, 0.0, float(_fn - 1))
	var i0: int = int(fx)
	var j0: int = int(fz)
	var i1: int = mini(i0 + 1, _fn - 1)
	var j1: int = mini(j0 + 1, _fn - 1)
	var tx: float = fx - float(i0)
	var tz: float = fz - float(j0)
	var a: float = _field[j0 * _fn + i0]
	var b: float = _field[j0 * _fn + i1]
	var c: float = _field[j1 * _fn + i0]
	var d: float = _field[j1 * _fn + i1]
	return lerpf(lerpf(a, b, tx), lerpf(c, d, tx), tz)


# ---------------------------------------------------------------- 噪声与高度

func _make_noise(s: int, freq: float, oct_n: int) -> FastNoiseLite:
	var n := FastNoiseLite.new()
	n.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
	n.seed = s
	n.frequency = freq
	n.fractal_type = FastNoiseLite.FRACTAL_FBM
	n.fractal_octaves = oct_n
	n.fractal_gain = 0.5
	n.fractal_lacunarity = 2.0
	return n


func _ensure_noise() -> void:
	if _n_base != null:
		return
	_n_base = _make_noise(terrain_seed, frequency, octaves)
	_n_flat = _make_noise(terrain_seed + 977, flat_frequency, 2)
	_n_detail = _make_noise(terrain_seed + 4231, detail_frequency, 2)


## 世界坐标处的地面高度。纯函数 —— 节点没入树、没建网格也能调。
##
## 有高程图就用真实地貌；否则走噪声。
##
## ⚠️ 噪声分支里的那个「平坦度掩码」很关键：直接拿噪声乘 amplitude 只会得到
## **均匀起伏**，永远没有真正的平地。必须再用一路更低频的噪声决定
## 「这一片是平地还是丘」，在掩码为 0 的地方高度归零，才会出现大块平地和成片山丘。
## 但即使加了掩码，也做不出排水网络与山脊分支 —— 那才是「像函数」的根因，
## 只能靠真实高程数据解决。
func height_at(x: float, z: float) -> float:
	if heightmap != null:
		_ensure_field()
		if not _field.is_empty():
			return _sample_field(x, z)
	_ensure_noise()
	var m: float = _n_flat.get_noise_2d(x, z)
	var relief: float = smoothstep(-0.10 + flat_bias, 0.40 + flat_bias, m)
	var h: float = _n_base.get_noise_2d(x, z) * relief * amplitude
	h += _n_detail.get_noise_2d(x, z) * detail_amplitude * (0.30 + 0.70 * relief)
	if spawn_blend_radius > 0.01:
		var d: float = sqrt(x * x + z * z)
		h *= smoothstep(spawn_flat_radius, spawn_blend_radius, d)
	return h


func normal_at(x: float, z: float) -> Vector3:
	var e: float = cell_size * 0.5
	var hx: float = height_at(x + e, z) - height_at(x - e, z)
	var hz: float = height_at(x, z + e) - height_at(x, z - e)
	return Vector3(-hx, 2.0 * e, -hz).normalized()


func slope_at(x: float, z: float) -> float:
	return clampf(1.0 - normal_at(x, z).y, 0.0, 1.0)


# ---------------------------------------------------------------- 构建

func _build() -> void:
	var t0: int = Time.get_ticks_msec()
	var n: int = size_cells + 1
	var half: float = float(size_cells) * cell_size * 0.5

	# 先把高度采样到一张表里，之后法线、碰撞全都复用这张表 ——
	# 若每个顶点都重新调 height_at 反算梯度，噪声求值次数会翻 5 倍。
	# 而且从表里差分出的法线与网格**完全一致**，不会出现着色与几何对不上。
	var hs := PackedFloat32Array()
	hs.resize(n * n)
	for j in n:
		for i in n:
			hs[j * n + i] = height_at(-half + float(i) * cell_size,
					-half + float(j) * cell_size)

	var verts := PackedVector3Array()
	var norms := PackedVector3Array()
	var uvs := PackedVector2Array()
	verts.resize(n * n)
	norms.resize(n * n)
	uvs.resize(n * n)
	var inv_cells: float = 1.0 / float(max(1, size_cells))

	for j in n:
		for i in n:
			var idx: int = j * n + i
			var x: float = -half + float(i) * cell_size
			var z: float = -half + float(j) * cell_size
			verts[idx] = Vector3(x, hs[idx], z)
			# 中心差分；边界处夹住索引，避免越界
			var im: int = max(0, i - 1)
			var ip: int = min(n - 1, i + 1)
			var jm: int = max(0, j - 1)
			var jp: int = min(n - 1, j + 1)
			var dhx: float = (hs[j * n + ip] - hs[j * n + im]) / (float(ip - im) * cell_size)
			var dhz: float = (hs[jp * n + i] - hs[jm * n + i]) / (float(jp - jm) * cell_size)
			norms[idx] = Vector3(-dhx, 1.0, -dhz).normalized()
			uvs[idx] = Vector2(float(i) * inv_cells, float(j) * inv_cells)

	# 绕序：实测 (a,b,c)/(b,d,c) 才是**正面朝上**。
	# 先前按 cross(b-a, c-a) 推出来的 +Y 结论是反的 —— 配 cull_back 时整片地形被剔除，
	# 而且**不报任何错**，表现为"地表那块棕色其实是天空材质的地面半球"。
	# 排查手法记一下：把 ALBEDO 临时设成纯红，再全图统计红色像素占比（结果：0.07%，等于没画）。
	var idxs := PackedInt32Array()
	idxs.resize(size_cells * size_cells * 6)
	var k: int = 0
	for j in size_cells:
		for i in size_cells:
			var a: int = j * n + i
			var b: int = a + 1
			var c: int = a + n
			var d: int = c + 1
			idxs[k] = a
			idxs[k + 1] = b
			idxs[k + 2] = c
			idxs[k + 3] = b
			idxs[k + 4] = d
			idxs[k + 5] = c
			k += 6

	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = verts
	arrays[Mesh.ARRAY_NORMAL] = norms
	arrays[Mesh.ARRAY_TEX_UV] = uvs
	arrays[Mesh.ARRAY_INDEX] = idxs

	var am := ArrayMesh.new()
	am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	if terrain_shader != null:
		am.surface_set_material(0, _make_material())

	var mi := MeshInstance3D.new()
	mi.name = "TerrainMesh"
	mi.mesh = am
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	add_child(mi)
	var ab: AABB = am.get_aabb()
	print("[terrain] AABB 位置 %.1f,%.1f,%.1f 尺寸 %.1f x %.1f x %.1f"
			% [ab.position.x, ab.position.y, ab.position.z, ab.size.x, ab.size.y, ab.size.z])

	# 碰撞：HeightMapShape3D 用同一张高度表。
	# 注意它**没有** map_scale（4.7 实测），采样间距固定 1 个世界单位 ——
	# 所以 cell_size 必须是 1.0，否则碰撞与画面会错位。
	var body := StaticBody3D.new()
	body.name = "TerrainBody"
	body.collision_layer = 1
	body.collision_mask = 0
	var cs := CollisionShape3D.new()
	cs.name = "TerrainShape"
	var hm := HeightMapShape3D.new()
	hm.map_width = n
	hm.map_depth = n
	hm.map_data = hs
	cs.shape = hm
	body.add_child(cs)
	add_child(body)

	var mn: float = 1e9
	var mx: float = -1e9
	for v in hs:
		mn = minf(mn, v)
		mx = maxf(mx, v)

	# 坡度统计。M2 要靠「坡度阈值」判断哪些格能建 —— 现在就把数打出来，
	# 否则等到做建造系统时才发现整张图没几块平地就晚了。
	var slope_sum: float = 0.0
	var buildable: int = 0
	var steep: int = 0
	for i in norms.size():
		var s: float = 1.0 - norms[i].y
		slope_sum += s
		if s < 0.10:
			buildable += 1
		if s > rock_slope_start:
			steep += 1
	var cnt: float = float(norms.size())
	print("[terrain] %d x %d 格，边长 %.0f 米，高度 %.2f ~ %.2f 米，%d 面，用时 %d ms"
			% [n, n, float(size_cells) * cell_size, mn, mx,
			   size_cells * size_cells * 2, Time.get_ticks_msec() - t0])
	print("[terrain] 平均坡度 %.3f | 可建(坡度<0.10) %.1f%% | 陡坡(露出岩) %.1f%%"
			% [slope_sum / cnt, float(buildable) / cnt * 100.0, float(steep) / cnt * 100.0])
	print("[terrain] 原点高度 %.3f（应为 0，出生点被压平）" % height_at(0.0, 0.0))


func _make_material() -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = terrain_shader
	m.set_shader_parameter("grass_low", grass_low)
	m.set_shader_parameter("grass_mid", grass_mid)
	m.set_shader_parameter("grass_high", grass_high)
	m.set_shader_parameter("rock_color", rock_color)
	m.set_shader_parameter("dirt_color", dirt_color)
	m.set_shader_parameter("height_low", height_low)
	m.set_shader_parameter("height_high", height_high)
	m.set_shader_parameter("rock_slope_start", rock_slope_start)
	m.set_shader_parameter("rock_slope_end", rock_slope_end)
	m.set_shader_parameter("rock_max", rock_max)
	m.set_shader_parameter("dirt_blend", dirt_blend)
	m.set_shader_parameter("grain_strength", grain_strength)
	m.set_shader_parameter("bump_amplitude", bump_amplitude)
	m.set_shader_parameter("grid_alpha", grid_alpha)
	return m

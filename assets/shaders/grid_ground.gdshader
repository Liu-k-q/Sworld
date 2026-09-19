shader_type spatial;
render_mode cull_back, diffuse_burley, specular_disabled;

// 程序化网格地面。用世界坐标算格子，所以地面网格怎么拉伸/移动，格子都跟着世界走。
// 好处：不需要贴图资产就能看清地面平面、45° 俯角与尺度；
// 而且这套格子日后就是建造系统的对位基准（cell_size 与建造网格保持一致）。
//
// 为什么不只用一个平涂色（2026-09-19 改）：
//   旧的单一橄榄绿实测 HSL 饱和度只有 0.173，而整幅画面测出来是 0.170 —— 说明
//   整个屏幕的色彩就是这一块地面的色彩。参考游戏（Len's Island）实测 0.51。
//   改成「土色 × 草色」按低频噪声斑驳混合后，色相不再集中在一个扇区，
//   同时噪声本身提供了表面细节，不需要任何贴图资产。
//
// ⚠️ 线宽单位是「像素」不是「格子」。
// grid_mask 里 d 已经除以 fwidth，量纲是像素；若再除以"以格子为单位"的宽度（如 0.035），
// 线宽会掉到亚像素级别，网格看起来完全没画出来 —— 这是踩过的坑。

uniform vec3 grass_color : source_color = vec3(0.17, 0.27, 0.09);
uniform vec3 dirt_color : source_color = vec3(0.40, 0.28, 0.15);
uniform vec3 minor_line_color : source_color = vec3(0.13, 0.20, 0.07);
uniform vec3 major_line_color : source_color = vec3(0.46, 0.40, 0.24);

// 斑驳尺度：0.14 约等于 7 米一个基础波长，20 米视野里能看出 3 个斑块。
uniform float patch_scale : hint_range(0.005, 1.0) = 0.14;
// 斑驳对比：越大土/草边界越硬。第一版 1.9 会让草地读成"迷彩漆"，1.35 才像植被过渡。
uniform float patch_contrast : hint_range(0.2, 4.0) = 1.35;
// 中频起伏：大尺度明暗。没有它地面就是一整块均匀中间调，画面的明度标准差上不去。
uniform float macro_scale : hint_range(0.02, 2.0) = 0.32;
uniform float macro_strength : hint_range(0.0, 0.5) = 0.14;
// 高频颗粒：**替代贴图的关键层**。参考游戏的表面是有像素级噪点的，纯平涂会像塑料。
uniform float grain_scale : hint_range(0.5, 20.0) = 2.6;
uniform float grain_strength : hint_range(0.0, 0.4) = 0.16;

// 一格对应多少世界单位。建造系统落地后这个值要和 GridMap 的 cell_size 对齐。
uniform float cell_size : hint_range(0.1, 10.0) = 1.0;
// 每隔多少格画一条粗线
uniform float major_every : hint_range(2.0, 32.0) = 10.0;
// 细线线宽（像素）
uniform float minor_width_px : hint_range(0.3, 4.0) = 1.0;
// 粗线线宽（像素）
uniform float major_width_px : hint_range(0.5, 6.0) = 1.8;

varying vec3 world_position;

void vertex() {
	world_position = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

float hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

// 值噪声。选它不选 simplex：成本低、够用，而且不需要外部贴图资产。
float value_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);          // smoothstep 插值，避免格点出现方块感
	float a = hash21(i);
	float b = hash21(i + vec2(1.0, 0.0));
	float c = hash21(i + vec2(0.0, 1.0));
	float d = hash21(i + vec2(1.0, 1.0));
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float fbm3(vec2 p) {
	float v = 0.0;
	float amp = 0.5;
	for (int i = 0; i < 3; i++) {
		v += amp * value_noise(p);
		p *= 2.03;                        // 非整数倍，避免倍频在格点上对齐出网格纹
		amp *= 0.5;
	}
	return v / 0.875;                     // 归一到 0..1 附近
}

// 用屏幕空间导数做抗锯齿的网格线，返回 0..1 的线条强度。
// width_px 的单位必须是像素：下面的 d 已经除以 fwidth 归一化到像素了。
float grid_mask(vec2 coord, float width_px) {
	vec2 d = abs(fract(coord - 0.5) - 0.5) / fwidth(coord);
	float distance_to_line = min(d.x, d.y);
	return 1.0 - clamp(distance_to_line / width_px, 0.0, 1.0);
}

void fragment() {
	vec2 wp = world_position.xz;

	// 1. 大块斑驳：土色 与 草色 按低频噪声混合
	float p = fbm3(wp * patch_scale);
	p = clamp((p - 0.5) * patch_contrast + 0.5, 0.0, 1.0);
	p = smoothstep(0.0, 1.0, p);
	vec3 color = mix(dirt_color, grass_color, p);

	// 2. 中频明暗起伏。这一层专治「整块地面是一个中间调」——
	//    明度标准差上不去，画面的对比度就上不去。
	float macro = fbm3(wp * macro_scale);
	color *= 1.0 + macro_strength * (macro * 2.0 - 1.0);

	// 3. 高频颗粒。两个不同频率叠加，避免看出单一噪声的规律性。
	//    1 世界单位在 1080p 下约 64 像素，grain_scale 2.6 的波长约 25 像素。
	float g1 = value_noise(wp * grain_scale);
	float g2 = value_noise(wp * grain_scale * 2.7 + vec2(13.7, 41.3));
	float grain = g1 * 0.65 + g2 * 0.35;
	color *= 1.0 - grain_strength + grain_strength * 2.0 * grain;

	// 4. 建造网格。细线做成「压暗的刻痕」，粗线做成「磨亮的通道」，
	//    两者方向相反才好区分，而且比旧版的"全线都提亮"少一点灰雾感。
	vec2 minor_uv = wp / cell_size;
	vec2 major_uv = wp / (cell_size * major_every);
	float minor = grid_mask(minor_uv, minor_width_px);
	float major = grid_mask(major_uv, major_width_px);
	color = mix(color, minor_line_color, minor);
	color = mix(color, major_line_color, major);

	ALBEDO = color;
	ROUGHNESS = 0.95;
	METALLIC = 0.0;
}

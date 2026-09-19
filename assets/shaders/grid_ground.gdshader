shader_type spatial;
render_mode cull_back, diffuse_burley, specular_disabled;

// 程序化地面。用世界坐标算一切，所以地面网格怎么拉伸/移动，图案都跟着世界走。
//
// 为什么要有「法线起伏」这一层（2026-09-19 加）：
//   旧版只写 ALBEDO，程序化噪声在**光照里完全不可见** —— 渲染出来就是一张
//   画了花纹的平板，用户的原话是「完全的平面贴图」。
//   加了法线扰动之后，同一套噪声才真的接光、才读得出凹凸。
//   这是「平面感」与「有质感」之间最关键的一步，不是换贴图能替代的。
//
// 网格线宽度改成**世界单位（米）**（原来用像素）：
//   像素宽度抗锯齿好看，但没法参与法线计算。现在同一条线既画暗、也做出刻痕的法线，
//   两条线才严丝合缝。抗锯齿改由 fwidth 自适应。
//
// ⚠️ 线宽曾经的坑：量纲必须是像素或世界单位之一，不能是「格」。
//   用「格」为单位会让线宽掉到亚像素级，网格完全看不见且不报错。

// ---- 颜色 ----
uniform vec3 grass_color : source_color = vec3(0.12, 0.23, 0.06);
uniform vec3 dirt_color : source_color = vec3(0.46, 0.32, 0.16);
uniform vec3 minor_line_color : source_color = vec3(0.09, 0.16, 0.045);
uniform vec3 major_line_color : source_color = vec3(0.54, 0.45, 0.26);

// ---- 斑驳（颜色层）----
uniform float patch_scale : hint_range(0.005, 1.0) = 0.14;
uniform float patch_contrast : hint_range(0.2, 4.0) = 1.35;
uniform float macro_scale : hint_range(0.02, 2.0) = 0.32;
uniform float macro_strength : hint_range(0.0, 0.5) = 0.14;
uniform float grain_scale : hint_range(0.5, 20.0) = 2.6;
uniform float grain_strength : hint_range(0.0, 0.4) = 0.16;

// ---- 起伏（法线层）----
// 与颜色层分开控制：颜色需要大块斑驳，凹凸需要更细的频率和很小的幅度。
uniform float bump_scale : hint_range(0.5, 40.0) = 7.0;
// 等效凹凸高度（世界单位）。0.01 米左右才有"土"的手感，再大就成沙丘了。
uniform float bump_amplitude : hint_range(0.0, 0.05) = 0.010;
uniform float bump_strength : hint_range(0.0, 3.0) = 1.0;

// ---- 建造网格 ----
uniform float cell_size : hint_range(0.1, 10.0) = 1.0;
uniform float major_every : hint_range(2.0, 32.0) = 10.0;
uniform float minor_width : hint_range(0.002, 0.2) = 0.018;
uniform float major_width : hint_range(0.002, 0.3) = 0.030;
// 刻痕的法线倾斜强度。0 = 线只是画上去的；0.6 左右才有"缝"的感觉。
uniform float groove_slope : hint_range(0.0, 1.5) = 0.6;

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
	return v / 0.875;
}

// 法线用的高度场。三个倍频，最细的约 3 厘米 —— 正好是"土粒"的尺度。
float bump_field(vec2 p) {
	float a = value_noise(p * bump_scale);
	float b = value_noise(p * bump_scale * 2.31 + vec2(11.7, 5.3));
	float c = value_noise(p * bump_scale * 5.07 + vec2(3.1, 17.9));
	return a * 0.55 + b * 0.30 + c * 0.15;
}

// 返回 (到最近格线的世界距离, 指向该格线的方向 xy)。
// 刻意不写分支：fwidth 在分支边界会失效，而下面要靠它对距离做抗锯齿。
vec3 grid_dist_dir(vec2 wp, float cell) {
	vec2 fr = fract(wp / cell);
	vec2 to_edge = min(fr, 1.0 - fr);
	float use_x = step(to_edge.x, to_edge.y);
	float dist = mix(to_edge.y, to_edge.x, use_x) * cell;
	vec2 dir = vec2(sign(fr.x - 0.5) * use_x, sign(fr.y - 0.5) * (1.0 - use_x));
	return vec3(dist, dir.x, dir.y);
}

void fragment() {
	vec2 wp = world_position.xz;

	// ---------- 1. 颜色：大块斑驳 ----------
	float p = fbm3(wp * patch_scale);
	p = clamp((p - 0.5) * patch_contrast + 0.5, 0.0, 1.0);
	p = smoothstep(0.0, 1.0, p);
	vec3 color = mix(dirt_color, grass_color, p);

	// 中频明暗起伏。这一层专治「整块地面是一个中间调」。
	float macro = fbm3(wp * macro_scale);
	color *= 1.0 + macro_strength * (macro * 2.0 - 1.0);

	// 高频颗粒。两个不同频率叠加，避免看出单一噪声的规律性。
	float g1 = value_noise(wp * grain_scale);
	float g2 = value_noise(wp * grain_scale * 2.7 + vec2(13.7, 41.3));
	color *= 1.0 - grain_strength + grain_strength * 2.0 * (g1 * 0.65 + g2 * 0.35);

	// ---------- 2. 网格：距离与方向（颜色和法线共用）----------
	vec3 gm = grid_dist_dir(wp, cell_size);
	vec3 gM = grid_dist_dir(wp, cell_size * major_every);

	// 抗锯齿宽度跟着屏幕像素走，所以线宽可以用世界单位表达而不闪
	float aa_m = max(fwidth(gm.x), 1e-6) * 1.2;
	float aa_M = max(fwidth(gM.x), 1e-6) * 1.2;
	float minor = 1.0 - smoothstep(minor_width, minor_width + aa_m, gm.x);
	float major = 1.0 - smoothstep(major_width, major_width + aa_M, gM.x);

	color = mix(color, minor_line_color, minor);
	color = mix(color, major_line_color, major);

	// ---------- 3. 法线 ----------
	// 有限差分求梯度。步长要小于最细倍频的波长（约 1/(7*5.07)≈3cm），取 1.2cm。
	float e = 0.012;
	float dx = (bump_field(wp + vec2(e, 0.0)) - bump_field(wp - vec2(e, 0.0))) / (2.0 * e);
	float dz = (bump_field(wp + vec2(0.0, e)) - bump_field(wp - vec2(0.0, e))) / (2.0 * e);
	float k = bump_amplitude * bump_strength;
	vec3 nrm = vec3(-dx * k, 1.0, -dz * k);

	// 刻痕：法线朝最近的格线倾斜，线才会读成「缝」而不是「画上去的线」
	nrm.xz += gm.yz * (minor * groove_slope);
	nrm.xz += gM.yz * (major * groove_slope * 1.4);

	// NORMAL 在片元里是**视图空间**，而我们算的是世界空间，要转一次
	NORMAL = normalize((VIEW_MATRIX * vec4(normalize(nrm), 0.0)).xyz);

	ALBEDO = color;
	ROUGHNESS = 0.95;
	METALLIC = 0.0;
}

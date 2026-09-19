shader_type spatial;
// 用默认的 cull_back，**不要 cull_disabled**：
// 实测 cull_disabled 会让阴影贴图把地形背面也写进去，地形于是把自己的深度挡住 ——
// 表现为整片地形全黑（只吃环境光），而站在上面的树和草却是正常的。
// 这个 bug 极具迷惑性：着色器不报任何错，法线也正确。
render_mode diffuse_burley, specular_disabled;

// 地形材质：按**高度**与**坡度**混合草/土/岩。
//
// 为什么坡度是最关键的一项：
//   低多边形地形能不能读成「山」，靠的不是高度色带，而是**陡坡露出岩色**。
//   只按高度上色，得到的是同心色环（等高线感）；加上坡度分类，
//   山脊和谷壁才会自动显出裸岩，地形立刻有立体感。
//
// 网格线（建造网格）在这一版里刻意调弱：真实地形本身已有信息量，
//   再叠一层强网格会盖住地形的起伏。grid_alpha 可调，M2 需要时可拉回。
//
// 三角形绕序（terrain.gd 里生成）必须让几何法线朝 +Y，否则会被背面剔除掉整片消失。

// ---- 按高度分层 ----
uniform vec3 grass_low : source_color = vec3(0.10, 0.20, 0.05);
uniform vec3 grass_mid : source_color = vec3(0.15, 0.30, 0.08);
uniform vec3 grass_high : source_color = vec3(0.36, 0.40, 0.13);
uniform vec3 rock_color : source_color = vec3(0.34, 0.35, 0.37);
uniform vec3 dirt_color : source_color = vec3(0.44, 0.31, 0.15);

uniform float height_low : hint_range(-30.0, 0.0) = -6.0;
uniform float height_high : hint_range(0.0, 40.0) = 7.0;
// 坡度区间：1-法线.y。0.30 约 45 度，0.55 约 68 度
uniform float rock_slope_start : hint_range(0.05, 0.9) = 0.28;
uniform float rock_slope_end : hint_range(0.1, 1.0) = 0.55;
// 岩色的整体占比上限，避免整座山变成灰色
uniform float rock_max : hint_range(0.0, 1.0) = 0.85;
// 平地上混入土色的比例，制造草皮斑驳
uniform float dirt_blend : hint_range(0.0, 1.0) = 0.35;

// ---- 表面颗粒 ----
uniform float grain_scale : hint_range(0.5, 20.0) = 2.6;
uniform float grain_strength : hint_range(0.0, 0.4) = 0.16;
uniform float bump_scale : hint_range(0.5, 40.0) = 7.0;
uniform float bump_amplitude : hint_range(0.0, 0.05) = 0.006;
uniform float bump_strength : hint_range(0.0, 3.0) = 1.0;

// ---- 建造网格 ----
uniform float cell_size : hint_range(0.1, 10.0) = 1.0;
uniform float major_every : hint_range(2.0, 32.0) = 10.0;
uniform float minor_width : hint_range(0.002, 0.2) = 0.018;
uniform float major_width : hint_range(0.002, 0.3) = 0.030;
uniform float groove_slope : hint_range(0.0, 1.5) = 0.22;
// 0 = 完全不显示网格。地形上叠强网格会盖住起伏，所以默认压低
uniform float grid_alpha : hint_range(0.0, 1.0) = 0.45;

varying vec3 world_position;

void vertex() {
	world_position = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

float hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float value_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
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
		p *= 2.03;
		amp *= 0.5;
	}
	return v / 0.875;
}

float bump_field(vec2 p) {
	float a = value_noise(p * bump_scale);
	float b = value_noise(p * bump_scale * 2.31 + vec2(11.7, 5.3));
	float c = value_noise(p * bump_scale * 5.07 + vec2(3.1, 17.9));
	return a * 0.55 + b * 0.30 + c * 0.15;
}

// 返回 (到最近格线的世界距离, 指向该格线的方向 xy)。
// 不写分支：fwidth 在分支边界会失效，而下面要靠它对距离做抗锯齿。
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
	// 片元里的 NORMAL 是**视图空间**，按高度/坡度分类必须用世界法线
	vec3 wn = normalize((INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).xyz);
	float slope = clamp(1.0 - wn.y, 0.0, 1.0);

	// ---------- 1. 高度分层 ----------
	float t = clamp((world_position.y - height_low) / max(0.001, height_high - height_low),
			0.0, 1.0);
	vec3 col = mix(grass_low, grass_mid, smoothstep(0.0, 0.45, t));
	col = mix(col, grass_high, smoothstep(0.45, 1.0, t));

	// ---------- 2. 平地混土：低海拔的平坦处偏土色 ----------
	// 频率 0.14（波长约 7 米）时，值噪声的格点结构会在广角下显出规则的棋盘块 ——
	// 混两路不同频率的噪声即可打散，只用一路怎么调都能看出周期。
	float flatness = 1.0 - smoothstep(0.02, 0.18, slope);
	float patch = fbm3(wp * 0.33) * 0.65 + fbm3(wp * 0.085 + vec2(31.7, 11.3)) * 0.35;
	float dirt_amt = clamp((patch - 0.5) * 1.35 + 0.5, 0.0, 1.0);
	dirt_amt = smoothstep(0.32, 0.68, dirt_amt) * flatness * dirt_blend;
	col = mix(col, dirt_color, dirt_amt);

	// ---------- 3. 陡坡露岩。这一层是「地形读成山」的关键 ----------
	float rock = smoothstep(rock_slope_start, rock_slope_end, slope) * rock_max;
	// 岩面本身也做一点深浅变化，避免整片死灰
	vec3 rock_v = rock_color * (0.82 + 0.36 * value_noise(wp * 0.9));
	col = mix(col, rock_v, rock);

	// ---------- 4. 表面颗粒 ----------
	float g1 = value_noise(wp * grain_scale);
	float g2 = value_noise(wp * grain_scale * 2.7 + vec2(13.7, 41.3));
	col *= 1.0 - grain_strength + grain_strength * 2.0 * (g1 * 0.65 + g2 * 0.35);

	// ---------- 5. 网格（建造基准）----------
	vec3 gm = grid_dist_dir(wp, cell_size);
	vec3 gM = grid_dist_dir(wp, cell_size * major_every);
	float aa_m = max(fwidth(gm.x), 1e-6) * 1.2;
	float aa_M = max(fwidth(gM.x), 1e-6) * 1.2;
	float minor = (1.0 - smoothstep(minor_width, minor_width + aa_m, gm.x)) * grid_alpha;
	float major = (1.0 - smoothstep(major_width, major_width + aa_M, gM.x)) * grid_alpha;
	col = mix(col, col * 0.45, minor);
	col = mix(col, col * 1.35, major);

	// ---------- 6. 法线：颗粒起伏 + 网格刻痕 ----------
	float e = 0.012;
	float dx = (bump_field(wp + vec2(e, 0.0)) - bump_field(wp - vec2(e, 0.0))) / (2.0 * e);
	float dz = (bump_field(wp + vec2(0.0, e)) - bump_field(wp - vec2(0.0, e))) / (2.0 * e);
	float k = bump_amplitude * bump_strength;
	vec3 nrm = normalize(wn + vec3(-dx * k, 0.0, -dz * k));
	nrm = normalize(nrm + vec3(gm.y * minor * groove_slope, 0.0, gm.z * minor * groove_slope));
	nrm = normalize(nrm + vec3(gM.y * major * groove_slope * 1.4, 0.0,
			gM.z * major * groove_slope * 1.4));

	NORMAL = normalize((VIEW_MATRIX * vec4(nrm, 0.0)).xyz);

	ALBEDO = col;
	ROUGHNESS = 0.95;
	METALLIC = 0.0;
}

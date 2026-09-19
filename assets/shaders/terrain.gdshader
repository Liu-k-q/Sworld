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
// ⚠️ 建造网格**默认完全关闭**（grid_alpha = 0）。
//   网格是「建造模式」的操作反馈，不该是地表纹理。常驻显示会把地面读成
//   「贴了格线的平板」——地形的起伏、草土斑驳全被那层格线盖掉。
//   这不是删功能：M2 进入建造模式时把 grid_alpha 拉到 0.6~1.0、退出时归零即可。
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

// ---- 建造网格（默认关闭）----
uniform float cell_size : hint_range(0.1, 10.0) = 1.0;
uniform float major_every : hint_range(2.0, 32.0) = 10.0;
uniform float minor_width : hint_range(0.002, 0.2) = 0.018;
uniform float major_width : hint_range(0.002, 0.3) = 0.030;
uniform float groove_slope : hint_range(0.0, 1.5) = 0.22;
// 0 = 地形上不画网格（默认）。
// 这一项同时控制格线的颜色与刻痕法线 —— 归零后两者一起消失，不会留下残余的凹痕。
uniform float grid_alpha : hint_range(0.0, 1.0) = 0.0;

varying vec3 world_position;

void vertex() {
	world_position = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

// ---- 换域用的旋转 ----
// 噪声是格点插值，等值线天然沿轴排布。把域转一个角度就能打散这种对齐。
//
// 写法说明：Godot 着色语言**不接受** mat2(f,f,f,f) 四浮点构造 —— 会报
// "Invalid arguments for the built-in function" 并让整份着色器编译失败，
// 所以这里用三个显式函数代替矩阵常量。角度分别 +30 / -37 / +17 度。
vec2 rot_a(vec2 p) { return vec2(0.8660254 * p.x - 0.5000000 * p.y,
		0.5000000 * p.x + 0.8660254 * p.y); }
vec2 rot_b(vec2 p) { return vec2(0.7986355 * p.x + 0.6018150 * p.y,
		-0.6018150 * p.x + 0.7986355 * p.y); }
vec2 rot_c(vec2 p) { return vec2(0.9563048 * p.x - 0.2923717 * p.y,
		0.2923717 * p.x + 0.9563048 * p.y); }

// 梯度噪声（Perlin 式）：格点处取值为 0、没有平台，等值线是圆润的团块。
//
// ⚠️ 这里**不能用 value_noise**（格点插值那种）。值噪声的每个格心都是一块平台，
// 一旦被 smoothstep 量化成「土/草」的硬边界，就会显出成片的**方块** ——
// 实测广角下能清楚看到约 3 米见方的格子，而且旋转域也打不干净
// （旋转只是把方块转个角度，方块还是方块）。根治办法只有换噪声类型。
vec2 hash22(vec2 p) {
	vec2 q = vec2(dot(p, vec2(127.1, 311.7)), dot(p, vec2(269.5, 183.3)));
	return fract(sin(q) * 43758.5453) * 2.0 - 1.0;
}

float grad_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	float a = dot(hash22(i + vec2(0.0, 0.0)), f - vec2(0.0, 0.0));
	float b = dot(hash22(i + vec2(1.0, 0.0)), f - vec2(1.0, 0.0));
	float c = dot(hash22(i + vec2(0.0, 1.0)), f - vec2(0.0, 1.0));
	float d = dot(hash22(i + vec2(1.0, 1.0)), f - vec2(1.0, 1.0));
	return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

// 单层梯度噪声，归一化到 0..1（grad_noise 大致落在 ±0.7）
float n01(vec2 p) {
	return clamp(grad_noise(p) * 0.72 + 0.5, 0.0, 1.0);
}

// 四个倍频的 fbm，返回 0..1。
// **每叠一层就把域转一个角度**：各倍频若共轴，会在同一方向累积出可见纹理。
float fbm4(vec2 p) {
	float v = 0.0;
	float amp = 0.5;
	float norm = 0.0;
	for (int i = 0; i < 4; i++) {
		v += amp * grad_noise(p);
		norm += amp;
		p = rot_a(p) * 2.07;
		amp *= 0.5;
	}
	v /= norm;                              // 约 ±0.7
	return clamp(v * 1.15 + 0.5, 0.0, 1.0); // 映到 0..1
}

// 表面细微起伏场（用法线扰动，不改 ALBEDO）
float bump_field(vec2 p) {
	vec2 q = rot_b(p);
	float a = grad_noise(q * bump_scale);
	float b = grad_noise(q * bump_scale * 2.31 + vec2(11.7, 5.3));
	float c = grad_noise(q * bump_scale * 5.07 + vec2(3.1, 17.9));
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
	// fbm4 内部已逐倍频换域，外面不必再转。两路用不同频率并错开偏移量。
	float flatness = 1.0 - smoothstep(0.02, 0.18, slope);
	float patch = fbm4(wp * 0.33) * 0.65 + fbm4(wp * 0.085 + vec2(31.7, 11.3)) * 0.35;
	float dirt_amt = clamp((patch - 0.5) * 1.35 + 0.5, 0.0, 1.0);
	dirt_amt = smoothstep(0.32, 0.68, dirt_amt) * flatness * dirt_blend;
	col = mix(col, dirt_color, dirt_amt);

	// ---------- 3. 陡坡露岩。这一层是「地形读成山」的关键 ----------
	float rock = smoothstep(rock_slope_start, rock_slope_end, slope) * rock_max;
	// 岩面本身也做一点深浅变化，避免整片死灰
	vec3 rock_v = rock_color * (0.82 + 0.36 * n01(rot_b(wp) * 0.9));
	col = mix(col, rock_v, rock);

	// ---------- 4. 表面颗粒 ----------
	float g1 = n01(rot_a(wp) * grain_scale);
	float g2 = n01(rot_c(wp) * grain_scale * 2.7 + vec2(13.7, 41.3));
	col *= 1.0 - grain_strength + grain_strength * 2.0 * (g1 * 0.65 + g2 * 0.35);

	// ---------- 5. 网格（建造基准）。grid_alpha 默认 0，两项一起归零 ----------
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
	// 网格刻痕按 minor/major 加权；grid_alpha 为 0 时它们本来就是 0，不留残余凹痕
	nrm = normalize(nrm + vec3(gm.y * minor * groove_slope, 0.0, gm.z * minor * groove_slope));
	nrm = normalize(nrm + vec3(gM.y * major * groove_slope * 1.4, 0.0,
			gM.z * major * groove_slope * 1.4));

	NORMAL = normalize((VIEW_MATRIX * vec4(nrm, 0.0)).xyz);

	ALBEDO = col;
	ROUGHNESS = 0.95;
	METALLIC = 0.0;
}

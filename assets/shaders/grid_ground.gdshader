shader_type spatial;
render_mode cull_back, diffuse_burley, specular_disabled;

// 程序化网格地面。用世界坐标算格子，所以地面网格怎么拉伸/移动，格子都跟着世界走。
// 好处：不需要贴图资产就能看清地面平面、45° 俯角与尺度；
// 而且这套格子日后就是建造系统的对位基准（cell_size 与建造网格保持一致）。
//
// ⚠️ 线宽单位是「像素」不是「格子」。
// grid_mask 里 d 已经除以 fwidth，量纲是像素；若再除以"以格子为单位"的宽度（如 0.035），
// 线宽会掉到亚像素级别，网格看起来完全没画出来 —— 这是踩过的坑。

uniform vec3 base_color : source_color = vec3(0.28, 0.32, 0.26);
uniform vec3 minor_line_color : source_color = vec3(0.38, 0.44, 0.35);
uniform vec3 major_line_color : source_color = vec3(0.55, 0.62, 0.47);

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

// 用屏幕空间导数做抗锯齿的网格线，返回 0..1 的线条强度。
// width_px 的单位必须是像素：下面的 d 已经除以 fwidth 归一化到像素了。
float grid_mask(vec2 coord, float width_px) {
	vec2 d = abs(fract(coord - 0.5) - 0.5) / fwidth(coord);
	float distance_to_line = min(d.x, d.y);
	return 1.0 - clamp(distance_to_line / width_px, 0.0, 1.0);
}

void fragment() {
	vec2 minor_uv = world_position.xz / cell_size;
	vec2 major_uv = world_position.xz / (cell_size * major_every);

	float minor = grid_mask(minor_uv, minor_width_px);
	float major = grid_mask(major_uv, major_width_px);

	vec3 color = mix(base_color, minor_line_color, minor);
	color = mix(color, major_line_color, major);

	ALBEDO = color;
	ROUGHNESS = 0.95;
	METALLIC = 0.0;
}

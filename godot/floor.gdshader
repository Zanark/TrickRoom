shader_type spatial;
render_mode unshaded, cull_disabled;

varying vec2 ground;

void vertex() {
	ground = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xz;
}

void fragment() {
	vec2 tile = ground * 2.0;
	vec2 width = max(fwidth(tile), vec2(0.0001));
	vec2 lines = abs(fract(tile + 0.5) - 0.5) / width;
	float grid = 1.0 - smoothstep(0.25, 1.0, min(lines.x, lines.y));
	float radius = length(ground);
	float ring = 1.0 - smoothstep(0.006, 0.006 + fwidth(radius), abs(radius - 1.42));
	float pool = 1.0 - smoothstep(0.0, 4.0, radius);
	vec3 dark = vec3(0.027, 0.060, 0.077);
	vec3 mint = vec3(0.2, 0.92, 0.73);
	ALBEDO = dark + pool * vec3(0.05, 0.105, 0.105) + mint * (grid * (0.08 + 0.13 * pool) + ring * 0.6);
}

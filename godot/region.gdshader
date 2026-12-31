shader_type spatial;
render_mode cull_disabled;

uniform sampler2D roles : filter_nearest, repeat_disable;
uniform sampler2D base_map : source_color, hint_default_white;
uniform vec4 tint : source_color = vec4(1.0);
uniform float roughness = 1.0;
uniform int tracked;
varying float missing;

void vertex() {
	ivec2 cell = ivec2(VERTEX_ID % 1024, VERTEX_ID / 1024);
	int role = int(round(texelFetch(roles, cell, 0).r * 255.0));
	missing = (tracked & (1 << role)) == 0 ? 1.0 : 0.0;
}

void fragment() {
	// Interpolation is zero throughout a triangle only if all three corners are eligible.
	if (missing > 0.0) {
		discard;
	}
	ALBEDO = tint.rgb * texture(base_map, UV).rgb;
	ROUGHNESS = roughness;
}

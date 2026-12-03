shader_type canvas_item;

// Godot 4.7 removed the SCREEN_TEXTURE built-in: it must be declared as a
// uniform with hint_screen_texture (same texture, same behaviour).
uniform sampler2D SCREEN_TEXTURE : hint_screen_texture, filter_linear_mipmap;

// Liquid-glass approximation for Godot (no hyalite on Godot — same look, native way):
// blurred SCREEN_TEXTURE sample + refraction that bends the image near the edges
// + a bright top edge (light catching the material) + a subtle bottom shade.
// The panel reads as glass floating over the map because the map behind it is
// visibly blurred and bent at the borders.
uniform vec4 tint : source_color = vec4(0.07, 0.11, 0.15, 0.42);
uniform float blur_radius : hint_range(0.0, 12.0) = 3.0;
uniform float refract_strength : hint_range(0.0, 0.08) = 0.022;
uniform vec2 panel_size = vec2(100.0, 40.0);
uniform float corner_radius : hint_range(0.0, 48.0) = 16.0;
uniform vec2 screen_size = vec2(1280.0, 720.0);

float sd_round_box(vec2 p, vec2 b, float r) {
	vec2 q = abs(p) - b + r;
	return length(max(q, vec2(0.0))) + min(max(q.x, q.y), 0.0) - r;
}

// 9-tap gaussian-ish blur of the screen behind the panel.
vec3 sample_blur(vec2 uv) {
	vec2 px = blur_radius / screen_size;
	vec3 col = texture(SCREEN_TEXTURE, uv).rgb * 0.227027;
	col += texture(SCREEN_TEXTURE, uv + vec2(px.x, 0.0)).rgb * 0.1945946;
	col += texture(SCREEN_TEXTURE, uv - vec2(px.x, 0.0)).rgb * 0.1945946;
	col += texture(SCREEN_TEXTURE, uv + vec2(0.0, px.y)).rgb * 0.1945946;
	col += texture(SCREEN_TEXTURE, uv - vec2(0.0, px.y)).rgb * 0.1945946;
	col += texture(SCREEN_TEXTURE, uv + vec2(px.x, px.y)).rgb * 0.054054;
	col += texture(SCREEN_TEXTURE, uv + vec2(-px.x, px.y)).rgb * 0.054054;
	col += texture(SCREEN_TEXTURE, uv + vec2(px.x, -px.y)).rgb * 0.054054;
	col += texture(SCREEN_TEXTURE, uv - vec2(px.x, px.y)).rgb * 0.054054;
	return col;
}

void fragment() {
	vec2 p = (UV - vec2(0.5)) * panel_size;
	float d = sd_round_box(p, panel_size * 0.5, corner_radius);
	if (d > 1.0) {
		discard;
	}
	// Refraction: bend the sample outwards, stronger near the border,
	// so map lines visibly curve at the glass edge.
	vec2 dir = UV - vec2(0.5);
	float edge = smoothstep(0.32, 0.5, max(abs(dir.x), abs(dir.y)));
	vec2 suv = SCREEN_UV + dir * edge * refract_strength;
	vec3 blurred = sample_blur(suv);
	// Slight saturation lift so the glass keeps the map's colours alive.
	float lum = dot(blurred, vec3(0.299, 0.587, 0.114));
	blurred = mix(vec3(lum), blurred, 1.18);
	vec3 col = mix(blurred, tint.rgb, tint.a);
	// Bright top edge: light catching the material.
	float top = smoothstep(0.0, 0.012, UV.y) * (1.0 - smoothstep(0.012, 0.05, UV.y));
	col += vec3(1.0) * top * 0.35;
	// Soft inner shade at the bottom.
	float bot = smoothstep(1.0, 0.988, UV.y) * (1.0 - smoothstep(0.988, 0.95, UV.y));
	col *= 1.0 - bot * 0.18;
	// 1px anti-aliased rounded edge.
	float aa = 1.0 - smoothstep(-1.0, 0.5, d);
	COLOR = vec4(col, aa);
}

// Soft dark halo behind text, so it stays readable over a background image.
// Raises only the opacity around bright pixels; the text itself is unchanged.
const float RADIUS = 12.0;   // how far the halo spreads, in pixels
const float STRENGTH = 0.6;  // 0 = off, 1 = solid black next to the letters

float ink(vec2 uv) {
    vec3 c = texture(iChannel0, uv).rgb;
    return smoothstep(0.10, 0.45, max(c.r, max(c.g, c.b)));
}

void mainImage(out vec4 fragColor, in vec2 fragCoord) {
    vec2 uv = fragCoord / iResolution.xy;
    vec2 px = 1.0 / iResolution.xy;
    vec4 base = texture(iChannel0, uv);
    float sum = 0.0;
    float weight = 0.0;
    for (int i = 0; i < 32; i++) {
        float t = (float(i) + 0.5) / 32.0;
        float r = sqrt(t) * RADIUS;
        float a = float(i) * 2.39996;
        float w = 1.0 - 0.75 * t;
        sum += ink(uv + vec2(cos(a), sin(a)) * r * px) * w;
        weight += w;
    }
    float halo = clamp(sum / weight * 3.0, 0.0, 1.0) * STRENGTH;
    fragColor = vec4(base.rgb, max(base.a, halo));
}

// paper.glsl —— 程式生成的紙紋（只在建置/改解析度時算一次）
// r = 紙的高度（凸 1 / 凹 0），g = 細顆粒，b = 纖維方向的長條
out vec4 fragColor;
float h21(vec2 p) { p = fract(p * vec2(233.34, 851.73)); p += dot(p, p + 23.45); return fract(p.x * p.y); }
float vn(vec2 p) {
    vec2 i = floor(p), f = fract(p); vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(mix(h21(i), h21(i + vec2(1, 0)), u.x), mix(h21(i + vec2(0, 1)), h21(i + vec2(1, 1)), u.x), u.y);
}
void main()
{
    vec2 p = gl_FragCoord.xy;
    float tooth = 0.55 * vn(p * 0.55) + 0.30 * vn(p * 1.3 + 7.0) + 0.15 * h21(p);
    float fiber = vn(vec2(p.x * 0.05, p.y * 0.9) + 3.0) * 0.5 + vn(vec2(p.x * 0.9, p.y * 0.04) + 9.0) * 0.5;
    float h = clamp(tooth * 0.8 + fiber * 0.25 - 0.05, 0.0, 1.0);
    fragColor = TDOutputSwizzle(vec4(h, h21(p * 1.7), fiber, 1.0));
}

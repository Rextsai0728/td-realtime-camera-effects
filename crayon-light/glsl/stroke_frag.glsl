// stroke_frag.glsl —— GLSL MAT 像素：一筆蠟筆的樣子
// 直的、兩端漸細、邊緣毛毛的、壓力不均，紙紋凸的地方才沾到蠟（凹的地方留白點 = paper tooth）
uniform sampler2D sPaper;   // 紙紋高度（r）
uniform vec4 uF;            // x Grain, y 輸出寬, z 輸出高, w -

in Vertex {
    vec2 local;
    vec2 sizeH;
    vec3 color;
    float alpha;
    float seed;
} iVert;

layout(location = 0) out vec4 fragColor;

float h11(float p) { return fract(sin(p * 127.1) * 43758.5453); }
float n1(float x) { float i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f); return mix(h11(i), h11(i + 1.0), f); }

void main()
{
    vec2 L = iVert.local;
    float s = iVert.seed * 97.0;
    float aspectS = iVert.sizeH.x / max(iVert.sizeH.y, 1e-5);   // 筆觸長寬比
    float along = (L.x + 0.5) * aspectS;                          // 沿著筆的距離（以筆寬為單位）
    // 邊緣毛邊：寬度沿著筆隨機起伏
    float edgeN = n1(along * 1.3 + s) * 0.35 + n1(along * 4.1 + s * 3.0) * 0.15;
    float halfW = 0.5 * (0.62 + edgeN);
    float cov = 1.0 - smoothstep(halfW - 0.10, halfW, abs(L.y + (n1(along * 0.6 + s) - 0.5) * 0.15));
    // 兩端漸細（起筆、收筆）
    float endA = 0.5 - 0.06 - 0.08 * h11(s + 1.0);
    float endB = 0.5 - 0.03 - 0.10 * h11(s + 2.0);
    cov *= 1.0 - smoothstep(endA - 0.08, endA + 0.04, -L.x);
    cov *= 1.0 - smoothstep(endB - 0.08, endB + 0.04, L.x);
    // 壓力：一筆裡有輕有重
    float press = 0.55 + 0.45 * n1(along * 0.35 + s * 5.0);
    // 紙紋：蠟只沾在紙的凸起處；壓力越小、Grain 越大，白點越多
    vec2 suv = gl_FragCoord.xy / uF.yz;
    float paper = texture(sPaper, suv).r;
    float th = mix(0.0, 1.05, uF.x) * (1.2 - press);
    float tooth = smoothstep(th - 0.05, th + 0.05, paper);
    float a = cov * iVert.alpha * mix(1.0, tooth, uF.x) * (0.75 + 0.25 * press);
    if (a < 0.003) discard;
    vec3 c = iVert.color * (0.92 + 0.08 * press);
    fragColor = TDOutputSwizzle(vec4(c * a, a));     // premultiplied（混合用 one / one-minus-src-alpha）
}

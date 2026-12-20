// composite.glsl —— 合成：紙 → 背景層 → 人物色塊層 → 輪廓線層（像蠟一樣疊色），再加 onion skin
// 也負責 Debug 顯示：明暗分區 / 邊緣 / 動作量 / 遮罩 / 四張一起
// 輸入：0 紙紋、1 背景 render、2 色塊 render、3 輪廓 render、4 上一個 boil 格的成品（onion skin）
//       5 分析 A、6 分析 C、7 色票
uniform vec4 uC;   // x Onionskin, y Debugview(0 final,1 tone,2 edge,3 motion,4 mask,5 grid), z Tonelevels, w Highlightcut
uniform vec4 uC2;  // x Grain, y Bgenable
out vec4 fragColor;

vec3 pal(int i) { return texelFetch(sTD2DInputs[7], ivec2(i, 0), 0).rgb; }

vec3 overWax(vec3 dst, vec4 src, float mulK)
{
    // src 是 premultiplied；一般的 over，再混一點 multiply（蠟筆疊色會變深、會透出下面的顏色）
    vec3 over = dst * (1.0 - src.a) + src.rgb;
    vec3 srcCol = src.a > 1e-4 ? src.rgb / src.a : vec3(1.0);
    vec3 mul = dst * mix(vec3(1.0), srcCol, src.a);
    return mix(over, mul, mulK * src.a);
}

vec3 toneView(vec2 uv)
{
    vec4 a = texture(sTD2DInputs[5], uv);
    if (a.g > uC.w) return pal(0);
    float dark = 1.0 - a.g / max(uC.w, 0.05);
    int N = int(clamp(uC.z, 3.0, 7.0));
    float bf = clamp(floor(dark * float(N)), 0.0, float(N - 1)) / float(N - 1);
    float rp = bf * 4.0; int r0 = int(floor(rp)); float rf = rp - float(r0);
    int i0 = r0 == 0 ? 1 : (r0 == 1 ? 2 : (r0 == 2 ? 3 : (r0 == 3 ? 4 : 6)));
    int i1 = r0 >= 3 ? 6 : (r0 == 2 ? 4 : (r0 == 1 ? 3 : 2));
    // 兩色交錯（跟筆觸一樣是一片一色），不要直接混色（紅橘＋藍直接混會變紫灰）
    float dz = fract(sin(dot(floor(uv * vec2(160.0, 90.0)), vec2(12.9898, 78.233))) * 43758.5453);
    vec3 c = dz < rf ? pal(i1) : pal(i0);
    return mix(c * 0.55, c, a.a);            // 背景區暗一點，看得出人在哪
}

vec3 analysisView(int mode, vec2 uv)
{
    vec4 a = texture(sTD2DInputs[5], uv);
    vec4 c = texture(sTD2DInputs[6], uv);
    if (mode == 1) return toneView(uv);
    if (mode == 2) return vec3(a.b);
    if (mode == 3) return vec3(c.z, c.z * 0.6, 0.0) + vec3(0.0, 0.0, 0.15);
    return vec3(a.a);
}

void main()
{
    vec2 uv = vUV.st;
    int mode = int(uC.y + 0.5);
    if (mode >= 1 && mode <= 4) { fragColor = TDOutputSwizzle(vec4(analysisView(mode, uv), 1.0)); return; }
    if (mode == 5) {                          // 2x2：左上分區、右上邊緣、左下動作、右下遮罩
        vec2 g = floor(uv * 2.0), q = fract(uv * 2.0);
        int m = g.y > 0.5 ? (g.x < 0.5 ? 1 : 2) : (g.x < 0.5 ? 3 : 4);
        vec3 c = analysisView(m, q);
        if (min(q.x, q.y) < 0.004 || max(q.x, q.y) > 0.996) c = vec3(1.0, 0.0, 0.4);
        fragColor = TDOutputSwizzle(vec4(c, 1.0));
        return;
    }
    vec4 paperT = texture(sTD2DInputs[0], uv);
    vec3 col = pal(0) * (0.96 + 0.05 * paperT.r - 0.02 * paperT.b * uC2.x);
    vec4 bg = texture(sTD2DInputs[1], uv);
    vec4 fill = texture(sTD2DInputs[2], uv);
    vec4 line = texture(sTD2DInputs[3], uv);
    if (uC2.y > 0.5) col = overWax(col, bg, 0.35);
    col = overWax(col, fill, 0.45);
    col = overWax(col, line, 0.2);
    // onion skin：上一個 boil 格的殘影
    vec3 prev = texture(sTD2DInputs[4], uv).rgb;
    col = mix(col, min(col, prev), uC.x);
    fragColor = TDOutputSwizzle(vec4(col, 1.0));
}

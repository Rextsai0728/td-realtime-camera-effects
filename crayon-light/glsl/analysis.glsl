// analysis.glsl —— 分析層（在降解析度的「hold 過」畫面上算，所以每個 boil 格才變一次）
// 輸入 0：hold_cam（rgb = 畫面，a = 人物遮罩）
// 輸入 1：hold_prev（上一個 boil 格的 hold_cam，用來算動作量）
// 輸入 2：hold_face（r = 臉部遮罩）
// 輸入 3：expo_avg（1x1：r = 人物亮度總和、g = 人物面積、b = 全畫面平均亮度）→ 自動曝光
// uWhich(uA.w) 決定輸出哪一張：
//   0 → A = (亮度(已加對比), 明暗分區值(被 noise 擾動), 邊緣強度, 人物遮罩(羽化))
//   1 → B = (cos2θ*0.5+0.5, sin2θ*0.5+0.5, 方向一致度, 臉部遮罩)   θ = 亮度 gradient 的方向（structure tensor）
//   2 → C = (運動方向 x*0.5+0.5, 運動方向 y*0.5+0.5, 動作量, 飽和度)
uniform vec4 uA;   // x Contrast, y Tonenoise, z Maskfeather, w uWhich
uniform vec4 uB;   // x boil 格號（noise 用）, y Boilseed, z Autoexpose（0~1）
out vec4 fragColor;

float lumOf(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }
float L0(vec2 uv) { return lumOf(texture(sTD2DInputs[0], uv).rgb); }
float L1(vec2 uv) { return lumOf(texture(sTD2DInputs[1], uv).rgb); }

// value noise + fbm（讓分區邊界不是乾淨的等高線）
float h21(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float vnoise(vec2 p) {
    vec2 i = floor(p), f = fract(p); vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(mix(h21(i), h21(i + vec2(1, 0)), u.x), mix(h21(i + vec2(0, 1)), h21(i + vec2(1, 1)), u.x), u.y);
}
float fbm(vec2 p) { float v = 0.0, a = 0.5; for (int i = 0; i < 4; i++) { v += a * vnoise(p); p *= 2.03; a *= 0.5; } return v; }

void main()
{
    vec2 uv = vUV.st;
    vec2 px = uTD2DInfos[0].res.xy;           // 1/寬, 1/高
    float which = uA.w;

    if (which < 0.5) {
        // ---- A：亮度、分區、邊緣、遮罩 ----
        float l = 0.0;                        // 3x3 模糊的亮度
        for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) l += L0(uv + vec2(x, y) * px);
        l /= 9.0;
        // 自動曝光：把人物的平均亮度拉到 0.58 附近（沒偵測到人就用全畫面平均）
        vec4 ex = texture(sTD2DInputs[3], vec2(0.5));
        float mean = ex.g > 0.01 ? ex.r / ex.g : ex.b;
        float pivot = mix(0.5, mean, uB.z);
        float lc = clamp((l - pivot) * uA.x + mix(0.5, 0.58, uB.z), 0.0, 1.0);
        float n = fbm(uv * vec2(7.0, 4.0) + vec2(uB.x * 0.731 + uB.y * 0.13, uB.x * 0.417));
        float tone = clamp(lc + uA.y * 0.16 * (n - 0.5) * 2.0, 0.0, 1.0);
        // Sobel（在模糊後的亮度上，步距 1.5 像素）
        vec2 s = px * 1.5;
        float tl = L0(uv + vec2(-s.x, s.y)), tc = L0(uv + vec2(0, s.y)), tr = L0(uv + vec2(s.x, s.y));
        float ml = L0(uv + vec2(-s.x, 0)), mr = L0(uv + vec2(s.x, 0));
        float bl = L0(uv + vec2(-s.x, -s.y)), bc = L0(uv + vec2(0, -s.y)), br = L0(uv + vec2(s.x, -s.y));
        float gx = (tr + 2.0 * mr + br) - (tl + 2.0 * ml + bl);
        float gy = (tl + 2.0 * tc + tr) - (bl + 2.0 * bc + br);
        float edge = length(vec2(gx, gy)) * 1.6;
        // 人物輪廓也算邊緣
        float m0 = texture(sTD2DInputs[0], uv).a;
        float mx = texture(sTD2DInputs[0], uv + vec2(s.x * 2.0, 0)).a - texture(sTD2DInputs[0], uv - vec2(s.x * 2.0, 0)).a;
        float my = texture(sTD2DInputs[0], uv + vec2(0, s.y * 2.0)).a - texture(sTD2DInputs[0], uv - vec2(0, s.y * 2.0)).a;
        edge = max(edge, length(vec2(mx, my)) * 0.9);
        // 羽化遮罩
        float r = 1.0 + uA.z * 6.0, m = 0.0, wsum = 0.0;
        for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) {
            float w = exp(-float(x * x + y * y) / 4.0);
            m += w * texture(sTD2DInputs[0], uv + vec2(x, y) * px * r).a; wsum += w;
        }
        m /= wsum;
        if (ex.b < 0.02) { lc = 1.0; tone = 1.0; edge = 0.0; m = 0.0; }   // 沒有畫面（攝影機沒開/全黑）→ 整張留白，不要被自動曝光拉成橘色
        fragColor = TDOutputSwizzle(vec4(lc, tone, clamp(edge, 0.0, 1.0), m));
    } else if (which < 1.5) {
        // ---- B：structure tensor（7x7，步距 1 像素）→ 形體方向 ----
        float jxx = 0.0, jxy = 0.0, jyy = 0.0;
        for (int y = -3; y <= 3; y++) for (int x = -3; x <= 3; x++) {
            vec2 q = uv + vec2(x, y) * px * 1.5;
            float gx = L0(q + vec2(px.x, 0)) - L0(q - vec2(px.x, 0));
            float gy = L0(q + vec2(0, px.y)) - L0(q - vec2(0, px.y));
            float w = exp(-float(x * x + y * y) / 9.0);
            jxx += w * gx * gx; jxy += w * gx * gy; jyy += w * gy * gy;
        }
        float tr = jxx + jyy;
        float det = sqrt(max(0.0, (jxx - jyy) * (jxx - jyy) + 4.0 * jxy * jxy));
        float coh = tr > 1e-6 ? det / tr : 0.0;          // 0 = 沒有方向（平坦），1 = 很清楚的一條線
        coh *= smoothstep(0.0, 0.004, tr);               // 太平坦的地方不算
        vec2 d2 = tr > 1e-7 ? normalize(vec2(jxx - jyy, 2.0 * jxy) + 1e-7) : vec2(1.0, 0.0);   // (cos2θ, sin2θ)
        float face = texture(sTD2DInputs[2], uv).r;
        fragColor = TDOutputSwizzle(vec4(d2 * 0.5 + 0.5, coh, face));
    } else {
        // ---- C：動作量與運動方向（normal flow），以及飽和度 ----
        float mot = 0.0; vec2 flow = vec2(0.0);
        for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
            vec2 q = uv + vec2(x, y) * px * 2.0;
            float it = L0(q) - L1(q);
            vec2 g = vec2(L0(q + vec2(px.x, 0)) - L0(q - vec2(px.x, 0)), L0(q + vec2(0, px.y)) - L0(q - vec2(0, px.y))) * 0.5;
            mot += abs(it);
            flow += -it * g / (dot(g, g) + 0.002);
            // 遮罩的變化也算動作（人走動時邊緣在動）
            mot += 0.5 * abs(texture(sTD2DInputs[0], q).a - texture(sTD2DInputs[1], q).a);
        }
        mot /= 9.0; flow /= 9.0;
        float fl = length(flow);
        vec2 fd = fl > 1e-5 ? flow / fl : vec2(0.0);
        vec3 c = texture(sTD2DInputs[0], uv).rgb;
        float mxc = max(c.r, max(c.g, c.b)), mnc = min(c.r, min(c.g, c.b));
        float sat = mxc > 1e-4 ? (mxc - mnc) / mxc : 0.0;
        fragColor = TDOutputSwizzle(vec4(fd * 0.5 + 0.5, clamp(mot * 4.0, 0.0, 1.0), sat));
    }
}

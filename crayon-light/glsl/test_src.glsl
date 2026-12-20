// test_src.glsl —— 不用攝影機的「假人物」測試畫面（Source = test）
// 一個有側光的頭＋脖子＋身體，在有透視的房間裡左右走、慢慢靠近鏡頭。
// uWhich(uT.y) = 0 → rgb = 畫面，a = 人物遮罩；1 → r = 臉部遮罩，g = 頭髮遮罩
uniform vec4 uT;   // x = 秒數, y = uWhich
out vec4 fragColor;

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float sdEllipse(vec2 p, vec2 c, vec2 r) { vec2 q = (p - c) / r; return (length(q) - 1.0) * min(r.x, r.y); }
float sdBox(vec2 p, vec2 c, vec2 b) { vec2 d = abs(p - c) - b; return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0); }
float smin(float a, float b, float k) { float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0); return mix(b, a, h) - k * h * (1.0 - h); }

void main()
{
    vec2 res = uTDOutputInfo.res.zw;
    float A = res.x / res.y;
    vec2 p = vec2(vUV.s * A, vUV.t);            // x: 0..A, y: 0..1（下到上）
    float t = uT.x;

    // ---- 房間（線性透視：牆角、地板線、一張桌子）----
    vec2 vp = vec2(A * 0.62, 0.58);             // 消失點
    vec3 wall = vec3(0.93, 0.92, 0.90);
    vec3 col = wall;
    float floorY = 0.30;
    if (p.y < floorY + (p.x - vp.x) * 0.0) {
        col = vec3(0.55, 0.42, 0.30);           // 木地板
        float k = (p.x - vp.x) / max(vp.y - p.y, 0.02);
        col *= 0.85 + 0.15 * step(0.5, fract(k * 3.0));
    }
    // 左邊的牆角（往消失點收斂）
    float cornerX = vp.x - (vp.y - p.y) * 0.9 - 0.55;
    if (p.x < cornerX && p.y > floorY) col = vec3(0.80, 0.80, 0.82);
    // 桌子（梯形）
    float ty0 = 0.36, ty1 = 0.44;
    if (p.y > ty0 && p.y < ty1) {
        float w = mix(0.36, 0.26, (p.y - ty0) / (ty1 - ty0));
        if (abs(p.x - A * 0.82) < w) col = vec3(0.35, 0.22, 0.14);
    }
    if (p.y > 0.20 && p.y < ty0 && (abs(p.x - A * 0.82 + 0.30) < 0.015 || abs(p.x - A * 0.82 - 0.30) < 0.015)) col = vec3(0.25, 0.16, 0.10);
    // 牆上的畫框
    if (abs(p.x - A * 0.35) < 0.10 && abs(p.y - 0.72) < 0.08) col = vec3(0.20, 0.45, 0.60);

    // ---- 人物：左右走、慢慢靠近（變大）----
    float s = 0.85 + 0.25 * (0.5 + 0.5 * sin(t * 0.21));
    vec2 c = vec2(A * 0.5 + 0.35 * sin(t * 0.37), 0.0);
    vec2 q = (p - c) / s;
    float head = sdEllipse(q, vec2(0.0, 0.70), vec2(0.115, 0.15));
    float neck = sdBox(q, vec2(0.0, 0.53), vec2(0.045, 0.06));
    float body = sdEllipse(q, vec2(0.0, 0.18), vec2(0.30, 0.34));
    float arm = sdBox(q, vec2(0.27 + 0.03 * sin(t * 1.3), 0.12), vec2(0.06, 0.22));
    float d = smin(smin(head, neck, 0.03), smin(body, arm, 0.04), 0.04);
    float person = 1.0 - smoothstep(-0.002, 0.002, d);
    float hair = (1.0 - smoothstep(-0.002, 0.002, sdEllipse(q, vec2(0.0, 0.76), vec2(0.125, 0.11)))) * step(0.70, q.y);
    float face = (1.0 - smoothstep(-0.002, 0.002, head)) * (1.0 - hair);

    if (person > 0.5) {
        // 側光：從左上來的光，越往右越暗；頭和身體都是圓的
        vec2 hq = (q - vec2(0.0, 0.70)) / vec2(0.115, 0.15);
        vec2 bq = (q - vec2(0.0, 0.18)) / vec2(0.30, 0.34);
        vec2 nq = face > 0.5 || hair > 0.5 ? hq : bq;
        float z = sqrt(max(0.0, 1.0 - dot(nq, nq)));
        vec3 N = normalize(vec3(nq, z + 0.2));
        float diff = max(0.0, dot(N, normalize(vec3(-0.7, 0.5, 0.6))));
        vec3 skin = vec3(0.95, 0.72, 0.55), shirt = vec3(0.85, 0.30, 0.18), hairc = vec3(0.18, 0.10, 0.06);
        vec3 base = hair > 0.5 ? hairc : (face > 0.5 || q.y > 0.47 ? skin : shirt);
        col = base * (0.30 + 0.85 * diff);
        // 眼睛、嘴巴（讓臉有細節）
        if (face > 0.5) {
            vec2 e = q - vec2(0.0, 0.70);
            if (length((e - vec2(-0.045, 0.02)) * vec2(1.0, 1.8)) < 0.018 || length((e - vec2(0.045, 0.02)) * vec2(1.0, 1.8)) < 0.018) col *= 0.25;
            if (abs(e.y + 0.07) < 0.008 && abs(e.x) < 0.04) col *= 0.45;
        }
    }
    col += (hash(p * 400.0 + t) - 0.5) * 0.02;   // 一點攝影機雜訊

    if (uT.y < 0.5) fragColor = TDOutputSwizzle(vec4(col, person));
    else fragColor = TDOutputSwizzle(vec4(face, hair, 0.0, 1.0));
}

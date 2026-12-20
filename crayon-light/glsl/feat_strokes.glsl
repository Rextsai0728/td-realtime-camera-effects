// feat_strokes.glsl —— 五官筆觸：用 MediaPipe 臉部點畫出 眉毛 / 眼睛（含瞳孔）/ 鼻子 / 嘴唇（張嘴嘴內塗暗）/ 臉框
// 輸出貼圖的「每個像素 = 一筆」，格式跟 strokes.glsl 完全一樣（給同一支 stroke_vert / stroke_frag 畫）：
//   uF0.z（which）= 0 → (x, y, 角度, 長度)；1 → (寬度, 色票編號, 透明度, 層別=3)
// 座標：x、y 是 0~1 畫面 uv（y 向上）；長度、寬度、抖動都以「畫面高度」為單位。
// 每個 boil 格整組重新抖一次（種子 = boil 格號）；同一條線相鄰兩段共用端點的抖動 → 線是連著的、整條在晃。
// 輸入 0：feat_hold（478x1，rg = 畫面 uv，b = 拿到過有效的點）
uniform vec4 uF0;  // x boil, y Boilseed, z which, w 畫面寬高比
uniform vec4 uF1;  // x Featurewidth, y Featurepasses, z Featurejitter, w 總透明度（Featureopacity × 有臉淡入淡出）
uniform vec4 uF2;  // x Featureoval, y Featurepupil, z Featuremouth, w Featureovershoot
uniform vec4 uF3;  // x Featurebrow, y Featurenose, z Featurelips, w absTime.frame（讓它每格 cook）
out vec4 fragColor;

uint pcg(uint v) { uint s = v * 747796405u + 2891336453u; uint w = ((s >> ((s >> 28u) + 4u)) ^ s) * 277803737u; return (w >> 22u) ^ w; }
float rh(uint a, uint b, uint c) { return float(pcg(a * 9781u + pcg(b * 6271u + pcg(c)))) / 4294967295.0; }

// ---------- 點的編號（MediaPipe 478 點；「右」= 被拍者自己的右邊） ----------
const int IDX[148] = int[148](
    70, 63, 105, 66, 107,                          // 0  右眉上緣 (5)
    46, 53, 52, 65, 55,                            // 5  右眉下緣 (5)
    300, 293, 334, 296, 336,                       // 10 左眉上緣 (5)
    276, 283, 282, 295, 285,                       // 15 左眉下緣 (5)
    33, 246, 161, 160, 159, 158, 157, 173, 133,    // 20 右上眼皮 (9)
    33, 7, 163, 144, 145, 153, 154, 155, 133,      // 29 右下眼皮 (9)
    362, 398, 384, 385, 386, 387, 388, 466, 263,   // 38 左上眼皮 (9)
    362, 382, 381, 380, 374, 373, 390, 249, 263,   // 47 左下眼皮 (9)
    168, 6, 197, 195, 5,                           // 56 鼻樑 (5)
    129, 98, 97, 2, 326, 327, 358,                 // 61 鼻翼＋鼻底 (7)
    61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291,   // 68 上唇外 (11)
    61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, // 79 下唇外 (11)
    78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308,  // 90 上唇內 (11)
    78, 95, 88, 178, 87, 14, 317, 402, 318, 324, 308,  // 101 下唇內 (11)
    10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, // 112 臉框 (36, 閉合)
    148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109);
// 每條線：起點、點數、閉合、粗細倍率、色票、透明度、群組（0 眉 1 眼 2 鼻 3 唇 4 臉框）
const int NL = 15;
const int LS[NL]  = int[NL](0, 5, 10, 15, 20, 29, 38, 47, 56, 61, 68, 79, 90, 101, 112);
const int LN[NL]  = int[NL](5, 5, 5, 5, 9, 9, 9, 9, 5, 7, 11, 11, 11, 11, 36);
const int LC[NL]  = int[NL](0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1);
const float LW[NL] = float[NL](1.25, 1.25, 1.25, 1.25, 1.1, 0.7, 1.1, 0.7, 0.85, 1.0, 1.0, 1.1, 0.8, 0.8, 1.0);
const int LP[NL]  = int[NL](6, 6, 6, 6, 6, 6, 6, 6, 3, 3, 3, 3, 6, 6, 6);
const float LA[NL] = float[NL](1.0, 1.0, 1.0, 1.0, 1.0, 0.9, 1.0, 0.9, 0.85, 0.95, 0.95, 1.0, 0.9, 0.9, 0.7);
const int LG[NL]  = int[NL](0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 3, 3, 3, 3, 4);
const int NSEG = 134;              // 4+4+4+4 + 8*4 + 4+6 + 10*4 + 36
const int MAXPASS = 3;
const int ID_PUPIL = NSEG * MAXPASS;        // 402：瞳孔 2 眼 × 16 筆
const int N_PUPIL = 16;
const int ID_MOUTH = ID_PUPIL + 2 * N_PUPIL; // 434：嘴內 40 筆
const int N_MOUTH = 40;
const int ID_BROW = ID_MOUTH + N_MOUTH;      // 474：眉毛中間的填色 2 眉 × 3 條 × 4 段
const int ID_END = ID_BROW + 24;             // 498

float Asp;
vec2 P(int i) { vec2 uv = texelFetch(sTD2DInputs[0], ivec2(i, 0), 0).rg; return vec2(uv.x * Asp, uv.y); }   // → 高度單位
vec2 Puv(vec2 h) { return vec2(h.x / Asp, h.y); }

void dead() { fragColor = TDOutputSwizzle(vec4(-10.0, -10.0, 0.0, 0.0)); }

void emit(vec2 a, vec2 b, float wid, float pidx, float alpha, bool which1)
{
    vec2 d = b - a;
    float len = length(d);
    if (len < 1e-5 || alpha < 0.002) { dead(); return; }
    vec2 m = Puv((a + b) * 0.5);
    if (which1) fragColor = TDOutputSwizzle(vec4(wid, pidx, clamp(alpha, 0.0, 1.0), 3.0));
    else        fragColor = TDOutputSwizzle(vec4(m, atan(d.y, d.x), len));
}

void main()
{
    ivec2 ip = ivec2(gl_FragCoord.xy);
    int W = int(uTDOutputInfo.res.z);
    int id = ip.y * W + ip.x;
    bool which1 = uF0.z > 0.5;
    Asp = uF0.w;
    uint boil = uint(uF0.x + 0.5) + uint(uF0.y) * 7919u;
    float alphaAll = uF1.w;
    if (id >= ID_END || alphaAll < 0.003) { dead(); return; }
    if (texelFetch(sTD2DInputs[0], ivec2(0, 0), 0).b < 0.5) { dead(); return; }   // 還沒拿到過臉

    // 臉的大小（兩眼外眼角距離）：線寬、抖動都跟著臉大小縮放（臉近 → 線粗）
    float fs = max(distance(P(33), P(263)), 0.02);
    float sc = clamp(fs / 0.16, 0.45, 2.2);
    float wid0 = uF1.x * sc;
    float jit = uF1.z * fs;
    float over = uF2.w;

    if (id < ID_PUPIL) {
        // ================= 線：每段 = 一筆，Featurepasses 次重描（每次抖動不同） =================
        int pass = id / NSEG, seg = id - pass * NSEG;
        if (pass >= int(clamp(uF1.y, 1.0, 3.0) + 0.5)) { dead(); return; }
        int l = 0, s = seg;
        for (int k = 0; k < NL; k++) {
            int ns = LN[k] - 1 + LC[k];
            if (s < ns) { l = k; break; }
            s -= ns;
        }
        int g = LG[l];
        float gOn = g == 0 ? uF3.x : (g == 2 ? uF3.y : (g == 3 ? uF3.z : (g == 4 ? uF2.x : 1.0)));
        if (gOn < 0.01) { dead(); return; }
        int ia = IDX[LS[l] + s], ib = IDX[LS[l] + (s + 1) % LN[l]];
        vec2 a = P(ia), b = P(ib);
        // 鼻樑不畫在正中間：往右眼內角那邊偏一點（素描裡鼻樑的線是側面明暗交界）
        if (l == 8) { vec2 o = P(133) - P(168); a += o * 0.18; b += o * 0.18; }
        // 抖動：每個「點」一個抖動向量（同一條線相鄰兩段共用 → 線連著）；每次重描、每個 boil 格都不同
        uint up = uint(pass) * 977u + uint(l) * 131u;
        vec2 ja = vec2(rh(uint(ia), boil, up) - 0.5, rh(uint(ia), boil, up + 1u) - 0.5) * 2.0 * jit;
        vec2 jb = vec2(rh(uint(ib), boil, up) - 0.5, rh(uint(ib), boil, up + 1u) - 0.5) * 2.0 * jit;
        // 重描的線整條錯開一點點（像畫了好幾次）
        vec2 jl = vec2(rh(uint(l), boil, uint(pass) + 50u) - 0.5, rh(uint(l), boil, uint(pass) + 60u) - 0.5) * jit * 1.2;
        a += ja + jl; b += jb + jl;
        // 兩端各多畫一點（Featureovershoot），筆跟筆之間才不會有縫
        vec2 d = b - a; float L = length(d); vec2 dn = L > 1e-6 ? d / L : vec2(1.0, 0.0);
        float ext = wid0 * 0.6 + L * over * (0.5 + rh(uint(seg), boil, uint(pass) + 70u));
        a -= dn * ext; b += dn * ext * 0.8;
        float w = wid0 * LW[l] * (0.8 + 0.4 * rh(uint(seg), boil, uint(pass) + 80u)) * (g == 4 ? 0.9 : 1.0);
        float al = LA[l] * gOn * alphaAll * (pass == 0 ? 1.0 : 0.75);
        emit(a, b, w, float(LP[l]), al, which1);
        return;
    }

    if (id < ID_MOUTH) {
        // ================= 瞳孔：在虹膜中心塗一團深色短筆（閉眼時消失） =================
        int e = (id - ID_PUPIL) / N_PUPIL, k = (id - ID_PUPIL) - e * N_PUPIL;
        if (uF2.y < 0.01) { dead(); return; }
        int cI = e == 0 ? 468 : 473;
        int up = e == 0 ? 159 : 386, lo = e == 0 ? 145 : 374;
        int ca = e == 0 ? 33 : 263, cb = e == 0 ? 133 : 362;
        float ew = distance(P(ca), P(cb));
        float open = distance(P(up), P(lo));
        float op = smoothstep(0.10, 0.22, open / max(ew, 1e-4));       // 眨眼 → 0
        if (op < 0.01) { dead(); return; }
        ivec2 rs = textureSize(sTD2DInputs[0], 0);
        vec2 c = rs.x >= 478 ? P(cI) : (P(up) + P(lo)) * 0.5;
        float r = min(ew * 0.2, open * 0.42) * uF2.y;
        uint sd = uint(e * 101 + k);
        float an = rh(sd, boil, 3u) * 6.2832, rr = sqrt(rh(sd, boil, 4u)) * r * 0.55;
        vec2 pc = c + vec2(cos(an), sin(an)) * rr;
        float ang = rh(sd, boil, 5u) * 3.1416;
        vec2 dd = vec2(cos(ang), sin(ang)) * r * (0.55 + 0.5 * rh(sd, boil, 6u));
        float w = max(r * 0.55, wid0 * 0.8);
        emit(pc - dd, pc + dd, w, 6.0, alphaAll * op, which1);
        return;
    }

    if (id < ID_BROW) {
        // ================= 嘴內：張嘴時在上下唇內緣之間塗深色橫向短筆 =================
        int k = id - ID_MOUTH;
        if (uF2.z < 0.01) { dead(); return; }
        float mw = distance(P(78), P(308));
        float gap = distance(P(13), P(14));
        float op = smoothstep(0.04, 0.16, gap / max(mw, 1e-4));
        if (op < 0.01) { dead(); return; }
        uint sd = uint(k) + 500u;
        float u = 0.08 + 0.84 * (float(k) + rh(sd, boil, 1u)) / float(N_MOUTH);
        float v = 0.15 + 0.7 * rh(sd, boil, 2u);
        float fu = u * 10.0; int i0 = int(floor(fu)); float t = fu - float(i0); int i1 = min(i0 + 1, 10);
        vec2 pu = mix(P(IDX[90 + i0]), P(IDX[90 + i1]), t);
        vec2 pl = mix(P(IDX[101 + i0]), P(IDX[101 + i1]), t);
        vec2 pc = mix(pu, pl, v);
        vec2 dir = normalize(P(308) - P(78) + 1e-6);
        float ang = atan(dir.y, dir.x) + (rh(sd, boil, 3u) - 0.5) * 0.5;
        vec2 dd = vec2(cos(ang), sin(ang)) * mw * (0.08 + 0.06 * rh(sd, boil, 4u));
        float w = max(min(gap * 0.45, wid0 * 2.5), wid0 * 0.7);
        emit(pc - dd, pc + dd, w, 6.0, alphaAll * op * uF2.z, which1);
        return;
    }

    // ================= 眉毛中間：上下緣之間再描 3 條（眉毛才有份量） =================
    {
        int k = id - ID_BROW;
        int b = k / 12, r = k - b * 12, line = r / 4, s = r - line * 4;
        if (uF3.x < 0.01) { dead(); return; }
        float f = 0.3 + 0.2 * float(line);
        int su = b == 0 ? 0 : 10, sl = b == 0 ? 5 : 15;
        vec2 a = mix(P(IDX[su + s]), P(IDX[sl + s]), f);
        vec2 c = mix(P(IDX[su + s + 1]), P(IDX[sl + s + 1]), f);
        uint sd = uint(k) + 900u;
        vec2 j = vec2(rh(sd, boil, 1u) - 0.5, rh(sd, boil, 2u) - 0.5) * jit * 1.5;
        vec2 d = c - a;
        emit(a - d * 0.15 + j, c + d * 0.15 + j, wid0 * 1.3, 6.0, alphaAll * uF3.x, which1);
    }
}

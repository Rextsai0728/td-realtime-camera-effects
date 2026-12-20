// strokes.glsl —— 筆觸生成：輸出貼圖的「每一個像素 = 一筆蠟筆」
// 每個 boil 格整張重新隨機（種子 = boil 格號），兩格之間完全不插值 → 直線左右甩的 line boil。
// 同一支 shader 給三層用（uS0.x）：0 = 背景、1 = 人物色塊、2 = 輪廓線
// uS0.w（uWhich）= 0 → 輸出 (x, y, 角度, 長度)；1 → 輸出 (寬度, 色票編號, 透明度, 層別)
// 座標：x、y 是 0~1 的畫面座標；長度、寬度、抖動都以「畫面高度」為單位。
// 輸入：0 = 分析 A，1 = 分析 B，2 = 分析 C，3 = hold_cam（背景真實顏色），4 = 遮罩面積（1x1），5 = 色票（8x1）
uniform vec4 uS0;  // layer, boil, Boilseed, which
uniform vec4 uS1;  // 啟用筆數, Patchsize, Strokelength, Strokewidth
uniform vec4 uS2;  // Widthvariance, Anglejitter, Tonelevels, Highlightcut
uniform vec4 uS3;  // Edgethreshold, Contourpasses, Overshoot, Contourbreak
uniform vec4 uS4;  // Contourwidth, Fillspill, Shadowblue, Graymix
uniform vec4 uS5;  // Jitterbase, Motiongain, Darkgain, Jittermax
uniform vec4 uS6;  // Motionstreak, Depthscale, Facedetail, 畫面寬高比
uniform vec4 uS7;  // Bgdensity, Bgopacity, Aerialfade, Bgcoolshift
uniform vec4 uS8;  // Bgdetail, -, -, -
out vec4 fragColor;

// ---------- 亂數（整數雜湊，同樣的 id + boil 永遠得到同樣的值）----------
uint pcg(uint v) { uint s = v * 747796405u + 2891336453u; uint w = ((s >> ((s >> 28u) + 4u)) ^ s) * 277803737u; return (w >> 22u) ^ w; }
uint SEED;
float rnd() { SEED = pcg(SEED); return float(SEED) / 4294967295.0; }
float rndOf(uint a, uint b) { return float(pcg(a * 9781u + pcg(b))) / 4294967295.0; }
// 低差異序列（R2）：候選位置在整張畫面分布均勻，不會一格這裡缺一塊、那裡擠一團（電視雪花感）
vec2 r2(uint n, uint boil) {
    vec2 o = vec2(rndOf(boil, 7u), rndOf(boil, 13u));
    return fract(o + float(n) * vec2(0.7548776662, 0.5698402910));
}

const float PI = 3.14159265;
vec4 A(vec2 uv) { return texture(sTD2DInputs[0], uv); }
vec4 B(vec2 uv) { return texture(sTD2DInputs[1], uv); }
vec4 C(vec2 uv) { return texture(sTD2DInputs[2], uv); }
vec3 pal(int i) { return texelFetch(sTD2DInputs[5], ivec2(i, 0), 0).rgb; }

// 色票編號：0 紙、1 黃、2 橘、3 紅橘、4 藍、5 灰、6 深藍黑、7 青藍
float formAngle(vec2 uv) {            // 形體方向 = gradient 的垂直方向（順著形體走）
    vec2 d2 = B(uv).xy * 2.0 - 1.0;
    return 0.5 * atan(d2.y, d2.x) + 0.5 * PI;
}

void dead() { fragColor = TDOutputSwizzle(vec4(-10.0, -10.0, 0.0, 0.0)); }

void main()
{
    ivec2 ip = ivec2(gl_FragCoord.xy);
    int W = int(uTDOutputInfo.res.z);
    int id = ip.y * W + ip.x;
    int layer = int(uS0.x + 0.5);
    uint boil = uint(uS0.y + 0.5) + uint(uS0.z) * 7919u;
    bool which1 = uS0.w > 0.5;
    float Asp = uS6.w;
    vec2 toUV = vec2(1.0 / Asp, 1.0);           // 高度單位 → uv

    if (float(id) >= uS1.x) { dead(); return; }

    // 遠近：人物遮罩面積越大（人越近）筆觸越粗越長
    float area = texture(sTD2DInputs[4], vec2(0.5)).a;
    float D = clamp(1.0 + uS6.y * (area - 0.22) * 2.2, 0.55, 2.4);

    float len, wid, ang, alpha, pidx;
    vec2 pos;

    if (layer == 1) {
        // ================= 人物色塊：一小片一小片同方向的排線 =================
        int P = max(1, int(uS1.y + 0.5));
        int pch = id / P, k = id - pch * P;
        SEED = pcg(uint(pch) * 3u + 17u + boil * 131071u);
        // 挑位置：抽 4 個候選，選「最暗、在人身上」的（暗的地方筆觸比較密）
        vec2 c = vec2(0.5); float best = -1.0;
        for (int j = 0; j < 4; j++) {
            vec2 q = r2(uint(pch * 4 + j), boil);
            vec4 a = A(q);
            float w = a.a * (1.15 - a.g) + uS6.z * B(q).a * 2.0 + rnd() * 0.25;   // Facedetail：臉部優先放筆觸（更密）
            if (w > best) { best = w; c = q; }
        }
        vec4 a = A(c);
        float spill = uS4.y;
        if (a.a < 0.5 - min(spill * 8.0, 0.35)) { dead(); return; }          // 不在人身上（Fillspill 允許溢出一點）
        float tone = a.g;
        if (tone > uS2.w) { dead(); return; }                       // 最亮的地方留紙色
        float dark = 1.0 - tone / max(uS2.w, 0.05);                  // 0 = 剛好低於留白，1 = 全黑
        // 亮的地方稀一點
        if (rndOf(uint(pch), boil + 5u) > mix(0.45, 1.0, dark)) { dead(); return; }
        // 明暗分區 → 色票
        int N = int(clamp(uS2.z, 3.0, 7.0));
        int band = int(clamp(floor(dark * float(N)), 0.0, float(N - 1)));
        float bf = float(band) / float(N - 1);                      // 0（亮）~ 1（暗）
        // 明暗色階：黃 → 橘 → 紅橘 → 藍 → 深藍黑。分區落在兩色之間時，每一片隨機取其中一色（區越多過渡越細）
        float rp = bf * 4.0; int r0 = int(floor(rp)); float rf = rp - float(r0);
        int ri = (rndOf(uint(pch), boil + 19u) < rf) ? min(r0 + 1, 4) : r0;
        int idx = ri == 0 ? 1 : (ri == 1 ? 2 : (ri == 2 ? 3 : (ri == 3 ? 4 : 6)));
        float face = B(c).a;
        // 形體方向（同一片共用），加一點亂數
        float pa = formAngle(c) + (rndOf(uint(pch), boil + 11u) - 0.5) * 2.0 * uS2.y;
        float Jp = min(uS5.x + uS5.y * C(c).z + uS5.z * dark, uS5.w);
        pa += (rndOf(uint(pch), boil + 17u) - 0.5) * Jp * 10.0;        // 抖動的角度大部分給整片（整片一起甩）
        // 中暗區：一部分改成藍色交叉排線（補色陰影）
        bool cross = false;
        if (idx == 3 && rndOf(uint(pch), boil + 23u) < uS4.z) { idx = 4; cross = true; }
        if (idx == 4 && !cross && rndOf(uint(pch), boil + 29u) < uS4.w) idx = 5;
        if (idx == 4 && rndOf(uint(pch), boil + 31u) < 0.06) idx = 7;    // 少量青藍點綴
        if (cross) pa += 0.5 * PI + (rndOf(uint(pch), boil + 37u) - 0.5) * 0.4;
        // 動作：動得快 → 轉向運動方向並拉長
        vec4 cc = C(c);
        float mot = cc.z;
        vec2 fd = cc.xy * 2.0 - 1.0;
        float streak = clamp(mot * uS6.x * 1.5, 0.0, 0.9);
        if (length(fd) > 0.2 && streak > 0.0) {
            float fa = atan(fd.y, fd.x);
            float dlt = mod(fa - pa + 0.5 * PI, PI) - 0.5 * PI;      // 線沒有方向性：取最近的
            pa += dlt * streak;
        }
        // 抖動（step function：每個 boil 格重新抽，格與格之間不插值）
        float J = min(uS5.x + uS5.y * mot + uS5.z * dark, uS5.w);
        SEED = pcg(uint(id) * 7u + 3u + boil * 524287u);
        float faceK = 1.0 - 0.6 * uS6.z * face;                    // 臉部：筆觸變細變短
        float tk = P > 1 ? (float(k) / float(P - 1)) * 2.0 - 1.0 : 0.0;   // -1（片的一側）~ 1（另一側）
        float baseWid = uS1.w * D * faceK;
        len = uS1.z * D * faceK * (0.75 + 0.5 * rnd()) * (1.0 - 0.35 * abs(tk)) * (1.0 + streak * 1.2);   // 中間長兩側短
        wid = baseWid * (1.0 + uS2.x * (rnd() - 0.5) * 1.6);
        len = max(len, wid * 3.2);
        ang = pa + (rnd() - 0.5) * (0.10 + J * 5.0);
        vec2 dir = vec2(cos(pa), sin(pa)), nrm = vec2(-dir.y, dir.x);
        float spacing = baseWid * 1.05;                              // 固定間距、微微重疊，色塊才飽滿
        vec2 off = nrm * (float(k) - float(P - 1) * 0.5) * spacing + dir * (rnd() - 0.5) * len * 0.5;
        off += nrm * (rnd() - 0.5) * 2.0 * J + dir * (rnd() - 0.5) * J;
        // 套色沒對準：整層色塊每個 boil 格整體偏一點
        vec2 mis = (vec2(rndOf(boil, 101u), rndOf(boil, 103u)) - 0.5) * 2.0 * spill;
        pos = c + (off + mis) * toUV;
        if (A(pos).a < 0.3 - min(spill * 6.0, 0.25)) { dead(); return; }   // 每一筆自己也要落在人身上（粗筆觸不會整片溢出）
        alpha = 0.80 + 0.2 * rnd();
        pidx = float(idx);
    } else if (layer == 2) {
        // ================= 輪廓線：折線（多段直線），斷斷續續、不閉合、overshoot、2–3 條錯開 =================
        // id = ((chain * NP) + pass) * NSUB + sub：一條 chain 從邊緣最強的點出發，沿著邊緣方向走 NSUB 段；
        // 每個轉折點每個 boil 格各自隨機跳（直線左右甩），所以長線是一條 zigzag 折線。
        const int NSUB = 4;
        int NP = max(1, int(uS3.y + 0.5));
        int sub = id % NSUB;
        int rest = id / NSUB;
        int pass = rest % NP, chain = rest / NP;
        SEED = pcg(uint(chain) * 5u + 91u + boil * 65537u);
        vec2 c = vec2(0.5); float best = -1.0;
        for (int j = 0; j < 6; j++) {                     // 找邊緣最強的位置
            vec2 q = r2(uint(chain * 6 + j) + 4111u, boil);
            vec4 a = A(q);
            float w = a.b * (a.a > 0.3 ? 1.0 : 0.12 + 0.25 * uS8.x);   // 背景的邊緣比較少畫輪廓（Bgdetail 越大越多）
            if (w > best) { best = w; c = q; }
        }
        vec4 a = A(c);
        bool onPerson = a.a > 0.3;
        if (!onPerson && uS8.y < 0.5) { dead(); return; }
        if (rnd() < uS6.z * 0.6 * B(c).a) { dead(); return; }   // Facedetail：臉上少一點輪廓，五官比較清楚   // Bgenable 關：背景的線也不畫
        float thr = uS3.x * (onPerson ? 1.0 : 1.8);
        if (a.b < thr) { dead(); return; }
        if (rnd() < uS3.w * (onPerson ? 0.4 : 0.2)) { dead(); return; }      // 整條不畫（斷線；背景的結構線少斷一點）
        float dark = 1.0 - a.g;
        float J = min(uS5.x + uS5.y * C(c).z + uS5.z * dark, uS5.w);
        float stepL = uS1.z * 1.1 * D * (0.8 + 0.4 * rnd());
        float wid0 = uS4.x * D * (onPerson ? 1.0 : 0.7);
        float lateral = (float(pass) - float(NP - 1) * 0.5) * wid0 * 2.6;   // 這一條（pass）整體錯開
        float pAng = (rndOf(uint(chain * 7 + pass), boil + 61u) - 0.5) * (0.10 + 0.10 * float(pass));
        // 沿著邊緣走到第 sub 段的起點和終點（高度單位）
        vec2 ph = vec2(c.x * Asp, c.y);
        float t0 = formAngle(c) + pAng;
        vec2 dprev = vec2(cos(t0), sin(t0));
        vec2 v0 = ph, v1 = ph;
        bool alive = true;
        for (int j = 0; j <= NSUB; j++) {
            vec2 uvj = vec2(ph.x / Asp, ph.y);
            if (A(uvj).b < thr * (onPerson ? 0.55 : 0.35)) { if (j <= sub + 1) alive = false; }   // 邊緣斷了 → 線自然結束（不閉合）
            float tj = formAngle(uvj) + pAng;
            vec2 dj = vec2(cos(tj), sin(tj));
            if (dot(dj, dprev) < 0.0) dj = -dj;
            dprev = dj;
            vec2 nj = vec2(-dj.y, dj.x);
            // 轉折點：自己的側向跳動（每個 boil 格重抽，step function）
            float r1 = rndOf(uint(chain * 131 + pass * 17 + j), boil + 71u) - 0.5;
            vec2 vj = ph + nj * (lateral + r1 * 2.0 * J + r1 * wid0 * 2.0);
            if (j == sub) v0 = vj;
            if (j == sub + 1) v1 = vj;
            ph += dj * stepL;
        }
        if (!alive) { dead(); return; }
        if (rndOf(uint(id), boil + 83u) < uS3.w * (onPerson ? 0.6 : 0.35)) { dead(); return; }   // 這一小段斷掉
        vec2 seg = v1 - v0;
        float sl = max(length(seg), 1e-5);
        vec2 dir = seg / sl;
        // overshoot：頭尾兩段往外多衝一點，線會超出形體
        float extA = sub == 0 ? uS3.z * stepL * rndOf(uint(id), boil + 89u) : 0.0;
        float extB = sub == NSUB - 1 ? uS3.z * stepL * rndOf(uint(id), boil + 97u) : stepL * 0.08;
        vec2 mid = 0.5 * (v0 + v1) + dir * (extB - extA) * 0.5;
        SEED = pcg(uint(id) * 11u + 7u + boil * 999983u);
        len = sl + extA + extB;
        wid = wid0 * (1.0 + uS2.x * (rnd() - 0.5));
        ang = atan(dir.y, dir.x) + (rnd() - 0.5) * J * 8.0;
        pos = vec2(mid.x / Asp, mid.y);
        alpha = (onPerson ? 0.92 : 0.40 * (1.0 - 0.5 * uS7.z)) * (0.75 + 0.25 * rnd());   // 背景的線淡一點（空氣透視）
        pidx = rndOf(uint(chain * 3 + pass), boil + 101u) < 0.15 ? 4.0 : 6.0;
    } else {
        // ================= 背景：真實顏色量化成蠟筆色＋空氣透視 =================
        int P = max(1, int(uS1.y * 0.6 + 0.5));
        int pch = id / P, k = id - pch * P;
        SEED = pcg(uint(pch) * 13u + 5u + boil * 196613u);
        vec2 c = vec2(0.5); float best = -1.0;
        for (int j = 0; j < 3; j++) {                     // 有東西（邊緣、暗）的地方優先
            vec2 q = r2(uint(pch * 3 + j) + 977u, boil);
            vec4 a = A(q);
            float w = (1.0 - a.a) * (uS8.x * a.b * 2.0 + (1.0 - a.r) + 0.3 * rnd());
            if (w > best) { best = w; c = q; }
        }
        vec4 a = A(c);
        if (a.a > 0.5) { dead(); return; }
        vec3 cam = texture(sTD2DInputs[3], c).rgb;
        float sat = C(c).w;
        float lum = a.r;
        bool wall = lum > 0.72 && sat < 0.18;
        float keep = wall ? 0.10 * uS8.x : mix(0.35, 1.0, 1.0 - lum);
        if (rndOf(uint(pch), boil + 41u) > keep * uS7.x * 1.6) { dead(); return; }
        // 空氣透視：顏色往冷藍灰靠、對比降低
        vec3 cool = vec3(0.56, 0.60, 0.68);
        vec3 col = mix(cam, cool, clamp(uS7.w * 0.6 + uS7.z * 0.25, 0.0, 0.9));
        col = mix(vec3(dot(col, vec3(0.333))), col, 1.0 - 0.5 * uS7.z);
        col = mix(col, vec3(0.85), 0.35 * uS7.z);          // 越遠越淡（往紙色靠）
        // 量化到最接近的蠟筆色（1~7，不用紙色）
        int idx = 5; float bd = 1e9;
        for (int i = 1; i < 8; i++) {
            if (i == 6 && lum > 0.18) continue;              // 深藍黑留給人物和輪廓，背景只有很暗的地方才用
            float d = distance(col, pal(i)); if (d < bd) { bd = d; idx = i; }
        }
        if (wall) idx = 5;
        // 方向：跟著畫面邊緣（線性透視的線會被保留）；沒有明顯邊緣的地方用統一的斜排線
        vec4 b = B(c);
        float ea = formAngle(c);
        float hatch = 0.62 + (rndOf(uint(pch), boil + 43u) - 0.5) * 0.5;
        float follow = clamp(b.z * 2.0 * uS8.x, 0.0, 1.0);
        float pa = rndOf(uint(pch), boil + 47u) < follow ? ea : hatch;
        float J = min(uS5.x * 0.5, uS5.w);
        SEED = pcg(uint(id) * 17u + 3u + boil * 786433u);
        float far = 1.0 - 0.45 * uS7.z;                     // 越遠越細、越短
        len = uS1.z * 0.85 * far * (0.6 + 0.7 * rnd());
        wid = min(uS1.w * 0.7 * far, 0.007) * (1.0 + uS2.x * (rnd() - 0.5));   // 背景筆觸寬度有上限（遠的東西不會出現粗方塊）
        ang = pa + (rnd() - 0.5) * 0.12 + (rnd() - 0.5) * J * 20.0;
        vec2 dir = vec2(cos(pa), sin(pa)), nrm = vec2(-dir.y, dir.x);
        vec2 off = nrm * (float(k) - float(P - 1) * 0.5) * wid * 1.9 + dir * (rnd() - 0.5) * len * 0.5;
        off += nrm * (rnd() - 0.5) * 2.0 * J;
        pos = c + off * toUV;
        alpha = uS7.y * (wall ? 0.45 : 1.0) * (1.0 - 0.5 * uS7.z) * (0.7 + 0.3 * rnd());
        pidx = float(idx);
    }

    if (!which1) fragColor = TDOutputSwizzle(vec4(pos, ang, len));
    else fragColor = TDOutputSwizzle(vec4(max(wid, 0.0003), pidx, alpha, float(layer)));
}

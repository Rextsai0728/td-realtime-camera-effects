# face_light_upgrade.py ─ 數位雨人像「臉部光影分塊」升級（可重複執行）
# 用法：在含有 matrix 精簡版的 COMP 裡（預設 /project1）執行：
#   MX_ROOT = '/project1'   ← 可在 exec 前用 globals 指定
#   exec(open(r'path/to/matrix-rain/face_light_upgrade.py', encoding='utf-8').read())
#
# 想法（素描的第一原理）：臉看起來「立體」= 亮面、灰面、明暗交界、暗面、投影分得清楚。
#   舊版：亮度 → 直接變字亮度 → 中間調全部糊在一起，雨一閃臉就不見。
#   新版：luma ─┬─────────────────────┐
#               ├─ light_big（大面光照）─┤
#               └─ light_avg（平均亮度）─┴─► face_light（GLSL：補光 + 立體感 + 分塊 + 五官輪廓）
#                                              └─► luma_soft → grid → matrix_rain（依「哪一塊」決定字的亮度/顏色/穩定度）
#   face_light 輸出：R = 分塊後明暗、G = 連續明暗、B = 五官輪廓
TAG2 = 'mxlight'
root = op(globals().get('MX_ROOT', '/project1'))
WARN2 = []

def _sp(o, name, v):
    p = getattr(o.par, name, None)
    if p is None:
        WARN2.append('%s.par.%s 不存在' % (o.name, name)); return
    try: p.val = v
    except Exception as e: WARN2.append('%s.par.%s=%r 失敗 %s' % (o.name, name, v, e))

def _spe(o, name, e):
    p = getattr(o.par, name, None)
    if p is None:
        WARN2.append('%s.par.%s 不存在' % (o.name, name)); return
    p.expr = e; p.mode = ParMode.EXPRESSION

def _menu(o, name, opts):
    p = getattr(o.par, name, None)
    if p is None: return
    for x in opts:
        if x in p.menuNames:
            p.val = x; return
    WARN2.append('%s.par.%s 沒有 %s' % (o.name, name, opts))

def _uni(g, idx, name, exprs):
    _sp(g, 'vec%dname' % idx, name)
    for c, e in zip('xyzw', exprs):
        _spe(g, 'vec%dvalue%s' % (idx, c), e)

# ───────── 0. 參數頁「光影」 ─────────
LIGHT_PARS = [  # 名稱, 標籤, 預設, 最小, 最大
    ('Autoexpose', '自動補光',            0.8,  0, 1),
    ('Relief',     '立體感（局部對比）',  1.4,  0, 3),
    ('Gamma',      '中間調提亮（<1 變亮）', 0.75, 0.3, 1.5),
    ('Bands',      '明暗分塊數',          5,    2, 6),
    ('Bandsoft',   '分塊柔和',            0.35, 0, 1),
    ('Edge',       '五官輪廓',            0.9,  0, 2),
    ('Detail',     '字內細節',            0.6,  0, 1),
    ('Highlight',  '亮面發白',            0.55, 0, 1),
    ('Shadowkeep', '暗面保留',            0.08, 0, 0.5),
]
page = None
for pg in root.customPages:
    if pg.name == '光影': page = pg
if page is None: page = root.appendCustomPage('光影')
for n, lab, d, lo, hi in LIGHT_PARS:
    if getattr(root.par, n, None) is None:
        p = page.appendFloat(n, label=lab)[0]
        p.default = d; p.val = d; p.normMin = lo; p.normMax = hi
# 教學 Stage（舊的 .2 版沒有 → 補上；有的話把上限拉到 8）
if getattr(root.par, 'Stage', None) is None:
    mp = [pg for pg in root.customPages if pg.name == 'Matrix']
    mp = mp[0] if mp else page
    ps = mp.appendInt('Stage', label='教學：看第幾步 0=完成')[0]
    ps.default = 0; ps.val = 0
ps = root.par.Stage
ps.normMin = 0; ps.normMax = 8; ps.clampMin = True; ps.clampMax = True; ps.min = 0; ps.max = 8
try: ps.label = '教學：0完成 1字格 2人像 3雨 4字形 5亮度 6分塊 7輪廓 8補光後'
except Exception: pass
# 分塊後背景會落在第 1 塊 → 暗部門檻要跟著拉高，背景才會乾淨（只改還在舊預設的）
try:
    if abs(root.par.Darkfloor.eval() - 0.12) < 0.001: root.par.Darkfloor = 0.3
    root.par.Darkfloor.default = 0.3
except Exception: pass
# 字格太粗是「看不清」的另一個主因：還在舊預設 18 就改 14
try:
    if abs(root.par.Cellsize.eval() - 18) < 0.01: root.par.Cellsize = 14
    root.par.Cellsize.default = 14
except Exception: pass

# ───────── 1. 清掉上次升級的節點 ─────────
for c in list(root.children):
    if TAG2 in c.tags and c.name not in ('matrix_rain',):
        c.destroy()

luma = root.op('luma'); soft = root.op('luma_soft'); grid = root.op('grid')
rain = root.op('matrix_rain'); rdat = root.op('rain_shader')
gA = root.op('glyphs_a'); gB = root.op('glyphs_b')
X0, Y0 = luma.nodeX, luma.nodeY

def mk2(typ, name, dx, dy, comment):
    o = root.create(typ, name)
    o.nodeX, o.nodeY = X0 + dx, Y0 + dy
    o.tags.add(TAG2); o.comment = comment
    o.color = (0.55, 0.45, 0.2)
    return o

# ───────── 2. 光影分析節點 ─────────
big = mk2(blurTOP, 'light_big', 0, -230, '大面光照：大半徑模糊 = 臉的哪一大塊被光打到')
_sp(big, 'size', 70); _sp(big, 'preshrink', 2)
_menu(big, 'extend', ['mirror', 'hold'])
big.inputConnectors[0].connect(luma)

avg = mk2(analyzeTOP, 'light_avg', 0, -400, '整張平均亮度（1×1）→ 自動補光用')
_menu(avg, 'op', ['average'])
avg.inputConnectors[0].connect(luma)

FACE_LIGHT = r'''// face_light：臉部光影分析（素描的「明暗分塊」）
// 輸入 0 = luma（灰階）、1 = light_big（大面光照）、2 = light_avg（平均亮度 1×1）
// 輸出 R = 分塊後明暗、G = 連續明暗（補光+立體感後）、B = 五官輪廓
uniform vec4 uL;   // x 自動補光, y 立體感, z gamma, w 分塊數
uniform vec4 uM;   // x 分塊柔和, y 五官輪廓, z 字格大小
out vec4 fragColor;

void main() {
    vec2 uv = vUV.st;
    // ① 自動補光：平均亮度太暗 → 整體乘一個增益（最多 4 倍）
    float avg  = texture(sTD2DInputs[2], vec2(0.5)).r;
    float gain = mix(1.0, clamp(0.32 / max(avg, 0.02), 0.6, 4.0), uL.x);
    float lum  = texture(sTD2DInputs[0], uv).r * gain;
    float big  = texture(sTD2DInputs[1], uv).r * gain;

    // ② 立體感：跟「周圍大面光」比 → 亮面更亮、暗面更暗（= Lightroom Clarity）
    float t = clamp(lum + (lum - big) * uL.y, 0.0, 1.0);
    // ③ 中間調提亮
    t = pow(t, uL.z);

    // ④ 五官輪廓：Sobel 邊緣，取樣距離跟字格大小對齊（太細的邊縮成字格後會消失）
    vec2 d = uTD2DInfos[0].res.xy * max(uM.z * 0.4, 1.0);
    float tl = texture(sTD2DInputs[0], uv + vec2(-d.x,  d.y)).r, tc = texture(sTD2DInputs[0], uv + vec2(0.0, d.y)).r, tr = texture(sTD2DInputs[0], uv + vec2(d.x,  d.y)).r;
    float ml = texture(sTD2DInputs[0], uv + vec2(-d.x, 0.0)).r,                                                        mr = texture(sTD2DInputs[0], uv + vec2(d.x, 0.0)).r;
    float bl = texture(sTD2DInputs[0], uv + vec2(-d.x, -d.y)).r, bc = texture(sTD2DInputs[0], uv + vec2(0.0, -d.y)).r, br = texture(sTD2DInputs[0], uv + vec2(d.x, -d.y)).r;
    float gx = (tr + 2.0 * mr + br) - (tl + 2.0 * ml + bl);
    float gy = (tl + 2.0 * tc + tr) - (bl + 2.0 * bc + br);
    float edge = smoothstep(0.06, 0.4, length(vec2(gx, gy)) * gain) * uM.y;   // 太弱的邊（雜訊、漸層）不要
    edge *= smoothstep(0.02, 0.15, t + 0.1);        // 全黑背景的雜訊邊不要
    vec2 bd = min(uv, 1.0 - uv);
    edge = clamp(edge * smoothstep(0.0, 0.02, min(bd.x, bd.y)), 0.0, 1.0);   // 畫面邊框不算

    // ⑤ 明暗分塊：把連續亮度切成 N 階（柔和度可調），像素描的明暗五調子
    float n  = max(floor(uL.w + 0.5), 2.0);
    float f  = t * n;
    float fl = min(floor(f), n - 1.0);
    float s  = max(uM.x, 0.001);
    float q  = (fl + smoothstep(1.0 - s, 1.0, f - fl)) / n;
    q = clamp(q * n / (n - 1.0), 0.0, 1.0);

    fragColor = TDOutputSwizzle(vec4(q, t, edge, 1.0));
}
'''

RAIN2 = r'''// matrix_rain（光影分塊版）：每一格決定「放哪個字、多亮、什麼顏色」
// 輸入 0 = grid（R 分塊明暗, G 連續明暗, B 五官輪廓）、1/2 = 字元圖集、3 = face_light（全解析度，給字內細節）
uniform vec4 uA;   // x 時間, y 速度, z 字格大小, w 色相
uniform vec4 uB;   // x 人像亮度, y 背景雨亮度, z 背景雨欄數比例, w 字流間隙
uniform vec4 uC;   // x 暗部門檻, y 對比, z 教學 Stage, w 分塊數
uniform vec4 uE;   // x 字內細節, y 亮面發白, z 暗面保留
out vec4 fragColor;

uint h32(int a, int b, int c) {
    uint h = uint(a) * 374761393u + uint(b) * 668265263u + uint(c) * 1013904223u;
    h = (h ^ (h >> 13u)) * 1274126177u;
    return h ^ (h >> 16u);
}
float h01(int a, int b, int c) { return float(h32(a, b, c)) / 4294967296.0; }
vec3 hsl(float h, float s, float l) {
    vec3 k = clamp(abs(mod(h / 60.0 + vec3(0.0, 4.0, 2.0), 6.0) - 3.0) - 1.0, 0.0, 1.0);
    float c = (1.0 - abs(2.0 * l - 1.0)) * s;
    return l + c * (k - 0.5);
}
float glyph(int slot, vec2 luv) {
    int row = slot / 32, col = slot - row * 32;
    if (row == 0) luv.x = 1.0 - luv.x;
    vec2 uv = vec2((float(col) + luv.x) * 32.0 / 1024.0, 1.0 - luv.y);
    vec4 c = row == 0 ? texture(sTD2DInputs[1], uv) : texture(sTD2DInputs[2], uv);
    return max(c.r * c.a, c.r);
}
void main() {
    float cell = max(uA.z, 4.0);
    float cw = cell * 0.7, ch = cell;
    vec2 px = gl_FragCoord.xy;
    vec2 res = uTDOutputInfo.res.zw;
    float yTop = res.y - px.y;
    int c = int(px.x / cw), r = int(yTop / ch);
    vec2 luv = vec2(fract(px.x / cw), fract(yTop / ch));
    vec2 grid = uTD2DInfos[0].res.zw;
    vec4 G = texture(sTD2DInputs[0], vec2((float(c) + 0.5) / grid.x, 1.0 - (float(r) + 0.5) / grid.y));
    vec4 F = texture(sTD2DInputs[3], px / res);
    float q = G.r, t = G.g, edge = G.b;

    // 雨
    float tm = uA.x * uA.y, rain = 0.0, head = 0.0;
    for (int k = 0; k < 2; k++) {
        float spd = mix(4.0, 14.0, h01(c, k, 7));
        float len = mix(6.0, 24.0, h01(c, k, 3));
        float period = grid.y + len + mix(0.0, grid.y, h01(c, k, 11));
        float hy = mod(tm * spd + h01(c, k, 5) * period, period);
        float d = hy - float(r);
        if (d >= 0.0 && d < len) {
            rain = max(rain, pow(1.0 - d / len, 1.5));
            if (d < 1.0) head = 1.0;
        }
    }

    // 人像：用「分塊明暗」+ 字內細節（同一格裡也有像素級明暗 → 眼睛邊緣更銳利）
    float tq = clamp(q + (F.g - t) * uE.x, 0.0, 1.0);
    float face = clamp((tq - uC.x) * uC.y, 0.0, 1.0);
    face = face * face * (3.0 - 2.0 * face);
    face = max(face, tq * uE.z);                          // 暗面保留一點點
    float e = max(edge, F.b * uE.x * 0.6);
    float faceL = clamp(face + e * (0.35 + 0.65 * (1.0 - face)), 0.0, 1.0);

    // 亮面：字常亮、不跟雨閃；暗面：只有雨經過時才看得到 → 立體感
    float steady = mix(0.25, 0.95, face);
    float faceI = faceL * uB.x * (steady + (1.0 - steady) * rain);
    float bgI = (h01(c, 0, 99) < uB.z) ? rain * uB.y : 0.0;

    // 顏色：暗面深綠 → 灰面綠 → 亮面偏白，輪廓也偏亮
    vec3 cShadow = hsl(uA.w, 0.95, 0.20);
    vec3 cMid    = hsl(uA.w, 0.90, 0.50);
    vec3 cHigh   = mix(cMid, vec3(0.82, 1.0, 0.9), uE.y);
    vec3 fcol = faceL < 0.5 ? mix(cShadow, cMid, faceL * 2.0) : mix(cMid, cHigh, (faceL - 0.5) * 2.0);
    fcol = mix(fcol, cHigh, clamp(e * 0.5, 0.0, 1.0) * uE.y);
    vec3 col = faceI >= bgI ? fcol : cMid;
    col = mix(col, vec3(0.85, 1.0, 0.9), head * 0.7);
    float I = max(faceI, bgI);

    float rate = mix(0.5, 6.0, h01(c, r, 2));
    int g = int(h32(c, r, int(floor(uA.x * rate + h01(c, r, 4) * 10.0))) % 64u);
    float gx = (luv.x - 0.5) / max(1.0 - uB.w, 0.05) + 0.5;
    float cov = (gx > 0.0 && gx < 1.0) ? glyph(g, vec2(gx, luv.y)) : 0.0;

    vec3 outc = col * cov * I;
    int st = int(uC.z + 0.5);
    if (st == 1) outc = vec3(t);                                   // 1 每格明暗（補光後）
    else if (st == 2) outc = vec3(faceL);                          // 2 人像亮度
    else if (st == 3) outc = vec3(rain) * vec3(0.3, 1.0, 0.4);     // 3 雨
    else if (st == 4) outc = vec3(cov);                            // 4 字形
    else if (st == 5) outc = vec3(I);                              // 5 最後亮度
    else if (st == 6) {                                            // 6 明暗分塊（假色：藍=暗面 → 紅=亮面）
        float n = max(floor(uC.w + 0.5), 2.0);
        float lv = floor(F.r * (n - 1.0) + 0.5) / (n - 1.0);
        outc = mix(mix(vec3(0.05, 0.08, 0.35), vec3(0.1, 0.7, 0.3), smoothstep(0.0, 0.5, lv)),
                   vec3(1.0, 0.85, 0.3), smoothstep(0.5, 1.0, lv)) * (0.25 + 0.75 * lv);
    }
    else if (st == 7) outc = vec3(F.b, F.b * 0.9, F.b * 0.4);       // 7 五官輪廓
    else if (st == 8) outc = vec3(F.g);                            // 8 補光 + 立體感之後（全解析度）
    fragColor = TDOutputSwizzle(vec4(outc, 1.0));
}
'''

fdat = mk2(textDAT, 'face_light_shader', 0, -600, '光影分析 GLSL（看懂即可）')
fdat.text = FACE_LIGHT
fl = mk2(glslTOP, 'face_light', 220, -230, '★ 光影分析：補光 → 立體感 → 分塊 → 五官輪廓')
for d in list(fl.docked):
    try: d.destroy()
    except Exception: pass
_sp(fl, 'pixeldat', fdat.name)
_menu(fl, 'format', ['rgba16float'])
fl.inputConnectors[0].connect(luma)
fl.inputConnectors[1].connect(big)
fl.inputConnectors[2].connect(avg)
P = 'parent().par.'
_uni(fl, 0, 'uL', [P + 'Autoexpose', P + 'Relief', P + 'Gamma', P + 'Bands'])
_uni(fl, 1, 'uM', [P + 'Bandsoft', P + 'Edge', P + 'Cellsize', '0'])

# luma_soft 改吃 face_light（原本吃 luma）
soft.inputConnectors[0].connect(fl)
_sp(soft, 'size', 3)

# ───────── 3. matrix_rain：換成 GLSL Multi（要第 4 個輸入），參數照搬 ─────────
if rain.OPType != 'glslmultiTOP':
    outs = [(conn.owner, conn.index) for oc in rain.outputConnectors for conn in oc.connections]
    keep = {}
    for p in rain.pars():
        if p.isCustom or p.readOnly: continue
        keep[p.name] = (p.mode, p.expr, p.val, getattr(p, 'bindExpr', ''))
    pos = (rain.nodeX, rain.nodeY, rain.comment, list(rain.tags))
    rain.destroy()
    rain = root.create(glslmultiTOP, 'matrix_rain')
    for d in list(rain.docked):
        try: d.destroy()
        except Exception: pass
    rain.nodeX, rain.nodeY, rain.comment = pos[0], pos[1], pos[2]
    for tg in pos[3]: rain.tags.add(tg)
    for name, (mode, expr, val, bexpr) in keep.items():
        p = getattr(rain.par, name, None)
        if p is None: continue
        try:
            if mode == ParMode.EXPRESSION: p.expr = expr; p.mode = mode
            elif mode == ParMode.CONSTANT: p.val = val
        except Exception: pass
    for owner, idx in outs:
        try: owner.inputConnectors[idx].connect(rain)
        except Exception as e: WARN2.append('接回 %s 失敗 %s' % (owner.name, e))
rain.tags.add(TAG2)
rain.comment = '④ 數位雨（光影分塊版）：分塊明暗 + 輪廓 + 字元圖集 → 立體文字人像'
for i, s in enumerate([grid, gA, gB, fl]):
    rain.inputConnectors[i].connect(s)
rdat.text = RAIN2
_sp(rain, 'pixeldat', rdat.name)
_uni(rain, 0, 'uA', ['absTime.seconds', P + 'Speed', P + 'Cellsize', P + 'Hue'])
_uni(rain, 1, 'uB', [P + 'Facebright', P + 'Bgbright', P + 'Bgdensity', P + 'Gap'])
_uni(rain, 2, 'uC', [P + 'Darkfloor', P + 'Contrast', P + 'Stage', P + 'Bands'])
_uni(rain, 3, 'uE', [P + 'Detail', P + 'Highlight', P + 'Shadowkeep', '0'])

# ───────── 4. 註解框 ─────────
try:
    a = root.create(annotateCOMP, 'note_light')
    a.tags.add(TAG2)
    a.nodeX, a.nodeY = X0 - 30, Y0 - 700
    a.nodeWidth, a.nodeHeight = 700, 560
    a.par.Titletext = '②½ 臉部光影分塊（新）'
    a.par.Bodytext = ('像素描一樣把臉拆成「亮面 / 灰面 / 暗面 + 輪廓」：\n'
                      'light_big = 大面光照、light_avg = 平均亮度（自動補光）\n'
                      'face_light：補光 → 立體感 → 分 N 塊 → Sobel 五官輪廓\n'
                      '參數在 project1 的「光影」頁；Stage 6/7/8 看分塊/輪廓/補光後。')
    a.par.Backcolorr, a.par.Backcolorg, a.par.Backcolorb = 0.45, 0.35, 0.1
    a.par.Backcoloralpha = 0.35
except Exception as e:
    WARN2.append('註解失敗 %s' % e)

print('[face_light_upgrade] 完成，警告：', WARN2)

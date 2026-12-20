# matrix_simple_build.py ─ 把 OpenProcessing「駭客任務文字人像」精簡版建進 /project1
# （由「矩陣特效 初次嘗試.toe」裡的一次性 _bootstrap 執行；建完會自動存檔並刪掉 _bootstrap）
# 精簡版 = 攝影機明暗 → 字格 → 數位雨字流組成人像 → 光暈 / 暗角。不需要 MediaPipe / MIDI。
import json

LOG_PATH = project.folder + '/matrix_simple_log.json'
SHOT_PATH = project.folder + '/matrix_simple_shot.png'
W, H = int(globals().get('MX_W', 1280)), int(globals().get('MX_H', 720))
GX, GY = 220, 190
TAG = 'mxsimple'
WARN = []
root = op(globals().get('MX_ROOT', '/project1'))

# ───────────── 小工具（參數名稱容錯） ─────────────
def sp_any(o, names, value):
    for n in names:
        p = getattr(o.par, n, None)
        if p is not None:
            try:
                p.val = value
                return True
            except Exception:
                pass
    WARN.append('%s: 參數 %s 設不上 = %r' % (o.name, '/'.join(names), value))
    return False

def spe_any(o, names, expr):
    for n in names:
        p = getattr(o.par, n, None)
        if p is not None:
            try:
                p.expr = expr
                p.mode = ParMode.EXPRESSION
                return True
            except Exception:
                pass
    WARN.append('%s: 參數 %s 表達式設不上 = %r' % (o.name, '/'.join(names), expr))
    return False

def sp_menu(o, name, options):
    p = getattr(o.par, name, None)
    if p is None:
        WARN.append('%s.par.%s 不存在' % (o.name, name)); return False
    try:
        names = list(p.menuNames)
    except Exception:
        names = []
    for opt in options:
        if not names or opt in names:
            try:
                p.val = opt; return True
            except Exception:
                pass
    WARN.append('%s.par.%s 選項 %s 不合法（可用：%s）' % (o.name, name, options, names[:12]))
    return False

def res(o, w, h, wexpr=None, hexpr=None):
    sp_menu(o, 'outputresolution', ['custom'])
    if wexpr: spe_any(o, ['resolutionw'], wexpr)
    else: sp_any(o, ['resolutionw'], w)
    if hexpr: spe_any(o, ['resolutionh'], hexpr)
    else: sp_any(o, ['resolutionh'], h)

def mk(typ, name, col, row, comment=''):
    o = root.create(typ, name)
    o.nodeX, o.nodeY = int(col * GX), int(-row * GY)
    try: o.tags.add(TAG)
    except Exception: pass
    if comment:
        try: o.comment = comment
        except Exception: pass
    return o

def wire(dst, srcs):
    for i, s in enumerate(srcs):
        try: dst.inputConnectors[i].connect(s)
        except Exception as e: WARN.append('連線 %s → %s[%d] 失敗 (%s)' % (s.name, dst.name, i, e))

def kill_docked(o):
    try:
        for d in list(o.docked): d.destroy()
    except Exception: pass

def uni(g, idx, name, exprs):
    # GLSL TOP「Vectors」頁：第 idx 組 uniform，名稱 name，xyzw 用表達式
    sp_any(g, ['vec%dname' % idx, 'uniname%d' % idx], name)
    for comp, e in zip('xyzw', exprs):
        spe_any(g, ['vec%dvalue%s' % (idx, comp), 'value%d%s' % (idx, comp)], e)

def note(name, col, row, w, h, title, body, color):
    try:
        a = root.create(annotateCOMP, name)
        a.nodeX, a.nodeY = int(col * GX) - 30, int(-row * GY) - int(h) + 150
        a.nodeWidth, a.nodeHeight = int(w), int(h)
        try: a.tags.add(TAG)
        except Exception: pass
        sp_any(a, ['Titletext'], title)
        sp_any(a, ['Bodytext'], body)
        for n, v in zip(('Backcolorr', 'Backcolorg', 'Backcolorb'), color):
            sp_any(a, [n], v)
        sp_any(a, ['Backcoloralpha'], 0.35)
        return a
    except Exception as e:
        WARN.append('註解 %s 失敗 (%s)' % (name, e))

# ───────────── 0. 清掉舊的（可重複執行） ─────────────
for c in list(root.children):
    try:
        if TAG in c.tags: c.destroy()
    except Exception: pass

# ───────────── 1. 控制面板：/project1 的「Matrix」參數頁 ─────────────
for pg in list(root.customPages):
    if pg.name == 'Matrix': pg.destroy()
page = root.appendCustomPage('Matrix')
PARS = [  # 名稱, 標籤, 預設, 滑桿最小, 最大
    ('Cellsize',   '字格大小 px',       18.0, 8, 40),
    ('Speed',      '下落速度',          1.0,  0, 3),
    ('Facebright', '人像亮度',          1.5,  0, 3),
    ('Darkfloor',  '暗部門檻',          0.12, 0, 0.6),
    ('Contrast',   '人像對比',          1.6,  0.5, 4),
    ('Bgdensity',  '背景雨欄數比例',    0.25, 0, 1),
    ('Bgbright',   '背景雨亮度',        0.25, 0, 1),
    ('Gap',        '字流間隙',          0.30, 0, 0.7),
    ('Hue',        '色相（128=綠）',    128,  0, 360),
    ('Glow',       '光暈',              0.35, 0, 1.5),
    ('Vignette',   '暗角',              0.75, 0, 1),
]
for n, lab, d, lo, hi in PARS:
    p = page.appendFloat(n, label=lab)[0]
    p.default = d; p.val = d; p.normMin = lo; p.normMax = hi
pd = page.appendToggle('Demo', label='示範模式（不用攝影機）')[0]
pd.default = False; pd.val = False
ps = page.appendInt('Stage', label='教學：看第幾步 0=完成')[0]
ps.default = 0; ps.val = 0; ps.normMin = 0; ps.normMax = 5; ps.clampMin = True; ps.clampMax = True; ps.min = 0; ps.max = 5

# ───────────── 2. 輸入：攝影機 + 備援 ─────────────
if globals().get('MX_CAM_FROM'):
    # 同一顆鏡頭只能被一個 Video Device In 打開 → 共用完整版的攝影機
    cam = mk(selectTOP, 'cam', 0, 0, '① 攝影機：共用 ' + MX_CAM_FROM + '（同一顆鏡頭只能開一次）')
    sp_any(cam, ['top'], MX_CAM_FROM)
else:
    cam = mk(videodeviceinTOP, 'cam', 0, 0, '① 攝影機（參數頁 Device 選你的鏡頭）')
flip = mk(flipTOP, 'cam_mirror', 1, 0, '左右鏡像，像照鏡子')
sp_any(flip, ['flipx'], True); wire(flip, [cam])
fit = mk(fitTOP, 'cam_fit', 2, 0, '裁成 %d×%d 填滿' % (W, H))
res(fit, W, H); sp_menu(fit, 'fit', ['fill', 'fillbest', 'best']); wire(fit, [flip])

dnoise = mk(noiseTOP, 'demo_noise', 0, 1.2, '示範用：流動雜訊')
res(dnoise, W, H); sp_any(dnoise, ['mono'], True); sp_any(dnoise, ['amp'], 0.12); sp_any(dnoise, ['offset'], 0.08)
spe_any(dnoise, ['tz'], 'absTime.seconds * 0.15')
dhead = mk(circleTOP, 'demo_head', 1, 1.2, '示範用：假的「人頭」亮區（左右晃）')
res(dhead, W, H); sp_any(dhead, ['radiusx'], 0.17); sp_any(dhead, ['radiusy'], 0.3)
sp_any(dhead, ['softness'], 0.12)
spe_any(dhead, ['centerx'], 'math.sin(absTime.seconds * 0.6) * 0.12')
dmix = mk(compositeTOP, 'demo_mix', 2, 1.2, '雜訊 + 人頭')
sp_menu(dmix, 'operand', ['add']); res(dmix, W, H); wire(dmix, [dhead, dnoise])

sw = mk(switchTOP, 'cam_switch', 3, 0.6,
        '自動切換：攝影機正常 → 0；鏡頭沒畫面 / 開了示範模式 → 1')
spe_any(sw, ['index'], "1 if (parent().par.Demo or op('cam').width < 320) else 0")
wire(sw, [fit, dmix])

# ───────────── 3. 明暗 → 字格 ─────────────
mono = mk(monochromeTOP, 'luma', 4, 0.6, '② 只留明暗（灰階）')
wire(mono, [sw])
blur = mk(blurTOP, 'luma_soft', 5, 0.6, '稍微模糊，讓字格亮度不閃')
sp_any(blur, ['size'], 6); wire(blur, [mono])
grid = mk(resolutionTOP, 'grid', 6, 0.6, '縮成「一格一個像素」：每個像素 = 一個字的亮度')
res(grid, 0, 0, "int(%d / (parent().par.Cellsize * 0.7))" % W, "int(%d / parent().par.Cellsize)" % H)
wire(grid, [blur])

# ───────────── 4. 字元圖集（兩列，各 32 個半形字） ─────────────
ROWS = ['ｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾅﾆﾇﾈﾉﾊﾋﾌﾍﾎﾏﾐ',
        'ﾑﾒﾓﾔﾕﾖﾗﾘﾙﾚﾛﾜﾝ0123456789ZXNEO<>=+*']
glyph_tops = []
for i, txt in enumerate(ROWS):
    t = mk(textTOP, 'glyphs_%s' % 'ab'[i], 6, 2.0 + i, '③ 字元圖集：每個字 32×64 px 一格（MS Gothic）')
    res(t, 1024, 64)
    sp_any(t, ['text'], txt)
    if not sp_any(t, ['font'], 'MS Gothic'):
        sp_any(t, ['fontfile'], 'C:/Windows/Fonts/msgothic.ttc')
    sp_any(t, ['fontsizex'], 64)
    sp_any(t, ['fontautosize'], 'off')
    sp_menu(t, 'alignx', ['left']); sp_menu(t, 'aligny', ['center'])
    sp_any(t, ['bgcolora', 'bgalpha'], 0)
    glyph_tops.append(t)

# ───────────── 5. 數位雨（GLSL） ─────────────
RAIN = r'''// matrix_rain：每一格決定「放哪個字、多亮」
// 輸入 0 = grid（每格亮度）、1/2 = 字元圖集兩列
uniform vec4 uA;   // x 時間, y 速度, z 字格大小, w 色相
uniform vec4 uB;   // x 人像亮度, y 背景雨亮度, z 背景雨欄數比例, w 字流間隙
uniform vec4 uC;   // x 暗部門檻, y 對比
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
float glyph(int slot, vec2 luv) {          // luv：字框內 0~1，y 向下
    int row = slot / 32, col = slot - row * 32;
    if (row == 0) luv.x = 1.0 - luv.x;      // 片假名鏡像（電影裡的樣子）
    vec2 uv = vec2((float(col) + luv.x) * 32.0 / 1024.0, 1.0 - luv.y);
    vec4 c = row == 0 ? texture(sTD2DInputs[1], uv) : texture(sTD2DInputs[2], uv);
    return max(c.r * c.a, c.r);
}
void main() {
    float cell = max(uA.z, 4.0);
    float cw = cell * 0.7, ch = cell;
    vec2 px = gl_FragCoord.xy;
    float yTop = uTDOutputInfo.res.w - px.y;
    int c = int(px.x / cw), r = int(yTop / ch);
    vec2 luv = vec2(fract(px.x / cw), fract(yTop / ch));
    vec2 grid = uTD2DInfos[0].res.zw;
    float lum = texture(sTD2DInputs[0], vec2((float(c) + 0.5) / grid.x, 1.0 - (float(r) + 0.5) / grid.y)).r;

    // 每欄兩道雨：頭的位置隨時間往下掉，後面拖一條漸暗的尾巴
    float t = uA.x * uA.y, rain = 0.0, head = 0.0;
    for (int k = 0; k < 2; k++) {
        float spd = mix(4.0, 14.0, h01(c, k, 7));
        float len = mix(6.0, 24.0, h01(c, k, 3));
        float period = grid.y + len + mix(0.0, grid.y, h01(c, k, 11));
        float hy = mod(t * spd + h01(c, k, 5) * period, period);
        float d = hy - float(r);
        if (d >= 0.0 && d < len) {
            rain = max(rain, pow(1.0 - d / len, 1.5));
            if (d < 1.0) head = 1.0;
        }
    }
    // 人像：亮的地方 = 字亮；雨經過時再更亮
    float face = clamp((lum - uC.x) * uC.y, 0.0, 1.0);
    face = face * face * (3.0 - 2.0 * face);
    float faceI = face * uB.x * (0.4 + 0.6 * rain);
    float bgI = (h01(c, 0, 99) < uB.z) ? rain * uB.y : 0.0;
    float I = max(faceI, bgI);

    // 字會隨機換：每格自己的換字速度
    float rate = mix(0.5, 6.0, h01(c, r, 2));
    int g = int(h32(c, r, int(floor(uA.x * rate + h01(c, r, 4) * 10.0))) % 64u);
    float gx = (luv.x - 0.5) / max(1.0 - uB.w, 0.05) + 0.5;   // 字變窄 → 欄與欄之間留暗縫
    float cov = (gx > 0.0 && gx < 1.0) ? glyph(g, vec2(gx, luv.y)) : 0.0;

    vec3 col = hsl(uA.w, 0.9, 0.5);
    col = mix(col, vec3(0.85, 1.0, 0.9), head * 0.7);         // 雨的「頭」偏白
    vec3 outc = col * cov * I;
    // 教學用：Stage 參數 → 看每一步的中間結果
    int st = int(uC.z + 0.5);
    if (st == 1) outc = vec3(lum);                    // 1 每格亮度（grid）
    else if (st == 2) outc = vec3(face);              // 2 人像亮度（門檻 + 對比之後）
    else if (st == 3) outc = vec3(rain) * vec3(0.3, 1.0, 0.4);  // 3 雨（每欄的亮帶）
    else if (st == 4) outc = vec3(cov);               // 4 字形（每格一個字，全亮）
    else if (st == 5) outc = vec3(I);                 // 5 亮度 = max(人像, 背景雨)
    fragColor = TDOutputSwizzle(vec4(outc, 1.0));
}
'''
FINISH = r'''// finish：光暈 + 暗角
// 輸入 0 = matrix_rain、1 = glow_blur
uniform vec4 uD;   // x 光暈, y 暗角
out vec4 fragColor;
void main() {
    vec3 a = texture(sTD2DInputs[0], vUV.st).rgb;
    vec3 b = texture(sTD2DInputs[1], vUV.st).rgb;
    vec3 c = a + b * uD.x * 2.0;
    float v = distance(vUV.st, vec2(0.5));
    c *= 1.0 - uD.y * smoothstep(0.3, 0.8, v);
    fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
'''
rain_dat = mk(textDAT, 'rain_shader', 7, 3.2, '數位雨的 GLSL 程式（看懂即可，不用改）')
rain_dat.text = RAIN
fin_dat = mk(textDAT, 'finish_shader', 9, 3.2, '光暈 + 暗角的 GLSL 程式')
fin_dat.text = FINISH

rain = mk(glslTOP, 'matrix_rain', 7, 0.6, '④ 數位雨：字格亮度 + 字元圖集 → 文字人像')
kill_docked(rain)
sp_any(rain, ['pixeldat'], rain_dat.name)
res(rain, W, H)
sp_menu(rain, 'format', ['rgba16float', 'rgba16f'])
wire(rain, [grid] + glyph_tops)
P = 'parent().par.'
uni(rain, 0, 'uA', ['absTime.seconds', P + 'Speed', P + 'Cellsize', P + 'Hue'])
uni(rain, 1, 'uB', [P + 'Facebright', P + 'Bgbright', P + 'Bgdensity', P + 'Gap'])
uni(rain, 2, 'uC', [P + 'Darkfloor', P + 'Contrast', P + 'Stage', '0'])

gblur = mk(blurTOP, 'glow_blur', 8, 1.6, '⑤ 光暈：把字糊開')
sp_any(gblur, ['size'], 24); wire(gblur, [rain])
fin = mk(glslTOP, 'finish', 9, 0.6, '原圖 + 光暈，四周壓暗')
kill_docked(fin)
sp_any(fin, ['pixeldat'], fin_dat.name)
res(fin, W, H)
wire(fin, [rain, gblur])
uni(fin, 0, 'uD', [P + 'Glow', P + 'Vignette', '0', '0'])

# ───────────── 6. 輸出 ─────────────
final = mk(nullTOP, 'final', 10, 0.6, '⑥ 最終畫面（要接投影 / 錄影就從這裡拉）')
wire(final, [fin])
out = mk(outTOP, 'out1', 11, 0.6, '/project1 的輸出')
wire(out, [final])
try:
    final.viewer = True
    final.display = True
except Exception: pass
if root.path == '/project1': sp_any(root, ['top'], './final')

# ───────────── 7. 教學註解框 ─────────────
note('note_1_input', 0, 0, GX * 4, GY * 2.4, '① 輸入：攝影機（沒有就自動換示範畫面）',
     'cam → 鏡像 → 裁切；cam_switch 會自己判斷鏡頭有沒有畫面。\n'
     '想強制用示範畫面：點 project1 → 參數 Matrix 頁 → 示範模式。', (0.2, 0.3, 0.5))
note('note_2_grid', 4, 0.6, GX * 3, GY * 1.4, '② 明暗 → 字格',
     '灰階 → 模糊 → 縮小成「一個像素 = 一個字」。\n字格大小改 Cellsize，grid 的解析度會跟著變。', (0.3, 0.3, 0.15))
note('note_3_atlas', 6, 2.0, GX * 1, GY * 2.2, '③ 字元圖集',
     '兩個 Text TOP 把字排成一列，\n數位雨從這裡「剪」字來用。', (0.35, 0.2, 0.35))
note('note_4_rain', 7, 0.6, GX * 1, GY * 3.8, '④ 數位雨（核心）',
     '每一格：看 grid 亮度 → 決定字多亮；\n每欄有兩道雨往下掉；字會隨機換。', (0.1, 0.4, 0.15))
note('note_5_glow', 8, 0.6, GX * 2, GY * 3.8, '⑤ 光暈 + 暗角', '把字糊開疊回去 = 發光；\n四周壓暗讓視線集中在臉。', (0.4, 0.35, 0.1))
note('note_6_out', 10, 0.6, GX * 2, GY * 1.4, '⑥ 輸出', 'final 是最終畫面。', (0.4, 0.15, 0.15))


# ───────────── 8. 幾秒後自我檢查 + 截圖 + 存檔 ─────────────
def _finish(save_path):
    report = {'warnings_build': WARN, 'nodes': {}}
    for c in root.children:
        if TAG not in c.tags: continue
        e, w = '', ''
        try: e = c.errors()
        except Exception: pass
        try: w = c.warnings()
        except Exception: pass
        info = {'type': c.OPType}
        if e: info['errors'] = e
        if w: info['warnings'] = w
        try: info['res'] = [c.width, c.height]
        except Exception: pass
        report['nodes'][c.name] = info
    report['switch_index'] = sw.par.index.eval()
    try:
        final.save(SHOT_PATH); report['shot'] = SHOT_PATH
    except Exception as ex2:
        report['shot_error'] = str(ex2)
    b = root.op('_bootstrap')
    if b is not None: b.destroy()
    try:
        project.save(save_path); report['saved'] = save_path
    except Exception as ex3:
        report['save_error'] = str(ex3)
    with open(LOG_PATH, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=1)

if not globals().get('MX_NO_FINISH'):
    try:
        _save_to = project.folder + '/' + project.name
    except Exception:
        _save_to = ''
    run('args[0](args[1])', _finish, _save_to, delayFrames=150)

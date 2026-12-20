# -*- coding: utf-8 -*-
"""
build_crayon.py —— 蠟筆 line boil 即時特效 v2（TouchDesigner 2025）
在 /project1 建一個 Base COMP「crayon_v2」，裡面自動蓋好整個 network、接好線、建好 Custom Parameters。

怎麼用：
  1. TouchDesigner 按 Alt+T 打開 Textport，貼上這行按 Enter：
       exec(open(r'path/to/crayon-light/build_crayon.py', encoding='utf-8').read())
  2. 等幾秒，/project1 會多一個 crayon_v2。點它看右邊參數面板（Timing、Tone、Stroke…分頁）。
  3. 畫面：crayon_v2 的輸出接頭（或裡面的 null_out），或按 Openwindow 開輸出視窗。
  可以重複執行：會先記住你調過的參數值 → 刪掉舊的 → 重蓋 → 把參數值放回去。

所有 GLSL 都在 glsl/ 資料夾（Text DAT 用 File 參數讀，改檔存檔後 TD 會自動重新載入）。
MediaPipe 用來做「人像分割」（Selfie Multiclass）；五官（眉/眼/瞳孔/鼻/嘴/臉框）用臉部 478 點畫（face_features.py，Face 分頁）。

資料流：
  來源（MediaPipe 攝影機＋分割 / 測試畫面 / 只有攝影機）
   → pack_rgbm、pack_face（降到 Analysisres，rgb＋人物遮罩、臉部遮罩）
   → hold_*（sample & hold：每 Boilhold 格才換一次，boil_clock 控制）
   → ana_A / ana_B / ana_C（明暗分區、邊緣、structure tensor 方向、動作量）
   → st_{bg,fill,line}{0,1}（每個像素 = 一筆：位置/角度/長度/寬度/色票/透明度）
   → geo_{bg,fill,line}（Geometry COMP instancing，GLSL MAT 畫出蠟筆筆觸）
   → r_{bg,fill,line}（Render TOP）→ composite（紙 → 背景 → 色塊 → 輪廓，蠟疊色＋onion skin＋debug）
   → feat_comp（五官層：臉部點 → feat_hold → st_feat → geo_feat/r_feat，見 face_features.py）→ null_out → out1
"""
import os
import traceback

ROOT_DIR = globals().get('CRAYON_V2_DIR', project.folder).replace('\\', '/').rstrip('/')
GLSL_DIR = ROOT_DIR + '/glsl'
PARENT = globals().get('CRAYON_V2_PARENT', '/project1')
NAME = globals().get('CRAYON_V2_NAME', 'crayon_v2')
LOAD_MP = globals().get('CRAYON_V2_LOAD_MP', not os.environ.get('CRAYON_HEADLESS'))
MEDIAPIPE_DIRS = [
    globals().get('CRAYON_MEDIAPIPE_DIR', ''),
    os.path.expanduser('~/Documents/Derivative/Palette/MediaPipe'),
]

# 色票（順序固定：0 紙、1 黃、2 橘、3 紅橘、4 藍、5 灰、6 深藍黑、7 青藍）
PALETTE = ['F4F1EC', 'F6D21E', 'F08A1C', 'E2452A', '2F5DA8', '8A8F98', '1E2A6B', '3FA7C8']

LOG = []


def log(kind, msg):
    line = '[%s] %s' % (kind, msg)
    LOG.append(line)
    print('[crayon_v2]', line)


def step(name, fn, *a):
    try:
        r = fn(*a)
        log('OK', name)
        return r
    except Exception as e:
        log('FAIL', '%s → %s: %s' % (name, type(e).__name__, e))
        log('FAIL', traceback.format_exc().strip().splitlines()[-2] if traceback.format_exc() else '')
        return None


def setp(o, **kw):
    for k, v in kw.items():
        p = getattr(o.par, k, None)
        if p is None:
            log('WARN', '%s 沒有參數 %s' % (o.path, k))
            continue
        try:
            p.val = v
        except Exception as e:
            log('WARN', '%s.%s = %r 失敗：%s' % (o.path, k, v, e))


def setx(o, **kw):
    """參數改成 expression"""
    for k, v in kw.items():
        p = getattr(o.par, k, None)
        if p is None:
            log('WARN', '%s 沒有參數 %s' % (o.path, k))
            continue
        p.expr = v
        p.mode = ParMode.EXPRESSION


def uniforms(o, vecs):
    """GLSL TOP / MAT 的 Vectors 頁：vecs = [(名字, [x, y, z, w]), ...]；值可以是數字或 expression 字串"""
    o.seq.vec.numBlocks = len(vecs)
    for i, (name, vals) in enumerate(vecs):
        setattr(o.par, 'vec%dname' % i, name)
        for comp, v in zip('xyzw', vals):
            p = getattr(o.par, 'vec%dvalue%s' % (i, comp))
            if isinstance(v, str):
                p.expr = v
                p.mode = ParMode.EXPRESSION
            else:
                p.val = v


def kill_docked(o):
    for d in list(getattr(o, 'docked', [])):
        try:
            d.destroy()
        except Exception:
            pass


def place(o, col, row):
    o.nodeX, o.nodeY = col * 200, -row * 140


def link(src, dst):
    src.outputConnectors[0].connect(dst)


# ----------------------------------------------------------------------------------------------
# 1. 參數表（分頁 → [(名字, 標籤, 種類, 預設, 最小, 最大)]）；種類 f=小數 i=整數 t=開關 m=選單 top=TOP p=按鈕
# ----------------------------------------------------------------------------------------------
PARAMS = [
    ('Timing', [
        ('Boilhold', '幾格重畫一次 Boilhold', 'i', 5, 1, 15),
        ('Boilseed', '隨機種子 Boilseed', 'i', 0, 0, 999),
        ('Onionskin', '上一格殘影 Onionskin', 'f', 0.0, 0, 0.5),
    ]),
    ('Tone', [
        ('Tonelevels', '明暗分幾區 Tonelevels', 'i', 5, 3, 7),
        ('Tonenoise', '分區邊界擾動 Tonenoise', 'f', 0.35, 0, 1),
        ('Highlightcut', '多亮以上留白 Highlightcut', 'f', 0.82, 0.5, 1),
        ('Contrast', '對比 Contrast', 'f', 1.2, 0.5, 2.5),
        ('Autoexpose', '自動曝光 Autoexpose', 'f', 0.8, 0, 1),
    ]),
    ('Stroke', [
        ('Strokecount', '色塊筆觸數量 Strokecount', 'f', 1.0, 0, 1),
        ('Strokelength', '筆觸長度 Strokelength', 'f', 0.045, 0.005, 0.15),
        ('Strokewidth', '筆觸寬度 Strokewidth', 'f', 0.007, 0.001, 0.03),
        ('Widthvariance', '粗細不一 Widthvariance', 'f', 0.5, 0, 1),
        ('Patchsize', '每片排線幾筆 Patchsize', 'i', 10, 1, 16),
        ('Anglejitter', '角度亂數 Anglejitter', 'f', 0.2, 0, 1.5),
        ('Grain', '紙紋顆粒 Grain', 'f', 0.6, 0, 1),
    ]),
    ('Contour', [
        ('Edgethreshold', '邊緣門檻 Edgethreshold', 'f', 0.12, 0, 1),
        ('Contourpasses', '同段重複幾條 Contourpasses', 'i', 3, 1, 4),
        ('Overshoot', '超出形體 Overshoot', 'f', 0.3, 0, 1),
        ('Contourbreak', '斷線比例 Contourbreak', 'f', 0.35, 0, 0.9),
        ('Contourwidth', '輪廓粗細 Contourwidth', 'f', 0.0045, 0.001, 0.02),
        ('Fillspill', '色塊錯位溢出 Fillspill', 'f', 0.012, 0, 0.05),
    ]),
    ('Jitter', [
        ('Jitterbase', '基本抖動 Jitterbase', 'f', 0.004, 0, 0.03),
        ('Motiongain', '動作抖動 Motiongain', 'f', 0.03, 0, 0.1),
        ('Darkgain', '暗處抖動 Darkgain', 'f', 0.006, 0, 0.03),
        ('Jittermax', '抖動上限 Jittermax', 'f', 0.03, 0, 0.08),
        ('Motionstreak', '運動拉長 Motionstreak', 'f', 1.0, 0, 3),
    ]),
    ('Color', [
        ('Palette', '色票貼圖 Palette', 'top', './palette_ramp', None, None),
        ('Shadowblue', '補色藍比例 Shadowblue', 'f', 0.35, 0, 1),
        ('Graymix', '暗區灰色比例 Graymix', 'f', 0.4, 0, 1),
    ]),
    ('Background', [
        ('Bgenable', '畫背景 Bgenable', 't', True, None, None),
        ('Bgdensity', '背景密度 Bgdensity', 'f', 0.5, 0, 1),
        ('Bgopacity', '背景透明度 Bgopacity', 'f', 0.45, 0, 1),
        ('Aerialfade', '空氣透視 Aerialfade', 'f', 0.5, 0, 1),
        ('Bgcoolshift', '背景偏冷 Bgcoolshift', 'f', 0.4, 0, 1),
        ('Bgdetail', '背景細節 Bgdetail', 'f', 0.5, 0, 1),
    ]),
    ('Depth', [
        ('Maskfeather', '遮罩羽化 Maskfeather', 'f', 0.3, 0, 1),
        ('Depthscale', '靠近變大 Depthscale', 'f', 0.8, 0, 2),
        ('Facedetail', '臉部細節 Facedetail', 'f', 0.4, 0, 1),
    ]),
    ('Performance', [
        ('Analysisres', '分析解析度寬 Analysisres', 'm', '320', ['160', '240', '320', '480'], None),
        ('Maxinstances', '色塊最多筆數 Maxinstances', 'm', '16384', ['4096', '8192', '16384', '24576', '32768'], None),
        ('Outputw', '輸出寬 Outputw', 'i', 1280, 320, 1280),
        ('Outputh', '輸出高 Outputh', 'i', 720, 180, 1280),
    ]),
    ('Source', [
        ('Source', '來源 Source', 'm', 'mediapipe', ['mediapipe', 'test', 'camera'], None),
        ('Mediapipe', '共用 MediaPipe（空白＝自己載入）Mediapipe', 'comp', '', None, None),
        ('Installmp', '載入 MediaPipe Installmp', 'p', None, None, None),
        ('Segtolerance', '分割顏色容差 Segtolerance', 'f', 0.35, 0.05, 1),
        ('Openwindow', '開輸出視窗 Openwindow', 'p', None, None, None),
    ]),
    ('Debug', [
        ('Debugview', '顯示 Debugview', 'm', 'final', ['final', 'tone', 'edge', 'motion', 'mask', 'grid'], None),
    ]),
]
MENU_LABELS = {
    'Source': ['MediaPipe（攝影機＋人像分割）', '測試畫面（假人物）', '只有攝影機（沒有遮罩）'],
    'Debugview': ['最終畫面', '明暗分區', '邊緣', '動作量', '遮罩', '四張一起'],
}


def build_params(c, keep):
    for page_name, items in PARAMS:
        pg = c.appendCustomPage(page_name)
        for name, label, kind, dflt, lo, hi in items:
            if kind == 'f':
                p = pg.appendFloat(name, label=label)[0]
                p.normMin, p.normMax = lo, hi
                p.default = dflt
            elif kind == 'i':
                p = pg.appendInt(name, label=label)[0]
                p.normMin, p.normMax = lo, hi
                p.clampMin, p.clampMax = True, True
                p.min, p.max = lo, hi
                p.default = dflt
            elif kind == 't':
                p = pg.appendToggle(name, label=label)[0]
                p.default = dflt
            elif kind == 'm':
                p = pg.appendMenu(name, label=label)[0]
                p.menuNames = lo
                p.menuLabels = MENU_LABELS.get(name, lo)
                p.default = dflt
            elif kind == 'top':
                p = pg.appendTOP(name, label=label)[0]
                p.default = dflt
            elif kind == 'comp':
                p = pg.appendCOMP(name, label=label)[0]
                p.val = keep.get(name) or globals().get('CRAYON_V2_MEDIAPIPE', dflt) or ''
                continue
            elif kind == 'p':
                p = pg.appendPulse(name, label=label)[0]
                continue
            p.val = keep.get(name, dflt)


# ----------------------------------------------------------------------------------------------
# 2. 小工具：Text DAT 讀外部 GLSL、GLSL Multi TOP
# ----------------------------------------------------------------------------------------------
def glsl_dat(c, name, fname, col, row):
    d = c.create(textDAT, name)
    path = GLSL_DIR + '/' + fname
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    setp(d, file=path, syncfile=True)
    try:
        d.par.loadonstartpulse.pulse()
    except Exception:
        pass
    if not d.text.strip():
        d.text = open(path, encoding='utf-8').read()
    place(d, col, row)
    return d


def gtop(c, name, dat, inputs, col, row, res=None, fmt='rgba16float', vecs=None, filt=None):
    g = c.create(glslmultiTOP, name)
    kill_docked(g)
    setp(g, pixeldat=dat.name, premultrgbbyalpha=False, format=fmt, inputextenduv='hold')
    if filt:
        setp(g, inputfiltertype=filt)
    for i in inputs:
        link(i, g)
    if res is not None:
        setp(g, outputresolution='custom')
        w, h = res
        (setx if isinstance(w, str) else setp)(g, resolutionw=w)
        (setx if isinstance(h, str) else setp)(g, resolutionh=h)
    if vecs:
        uniforms(g, vecs)
    place(g, col, row)
    return g


PP = 'parent().par.'
AN_W = "int(parent().par.Analysisres.eval())"
AN_H = "int(int(parent().par.Analysisres.eval()) * parent().par.Outputh / max(1, parent().par.Outputw))"
OUT_W = PP + 'Outputw'
OUT_H = PP + 'Outputh'


# ----------------------------------------------------------------------------------------------
# 3. 主建置
# ----------------------------------------------------------------------------------------------
def find_tox(name):
    for d in MEDIAPIPE_DIRS:
        p = d + '/' + name + '.tox'
        if os.path.isfile(p):
            return p
    return None


BOIL_CODE = r'''# boil_clock —— 每格開始時決定「這一格是不是新的 boil 格」（由 build_crayon.py 產生）
# boilFrame = floor(absTime.frame / Boilhold)；換格時把 boil 的 new 設成 1（只維持一格），hold_* 就會換新畫面。
# 用「格號有沒有變」判斷，不用 frame % N，所以掉格時也不會一直錯過換格。
S = {'bf': None}

def onFrameStart(frame):
    c = parent()
    hold = max(1, int(c.par.Boilhold.eval()))
    bf = int(absTime.frame // hold)
    b = op('boil')
    if bf != S['bf']:
        S['bf'] = bf
        b.par.const0value = bf
        b.par.const1value = 1
    elif b.par.const1value.eval() != 0:
        b.par.const1value = 0
    return
'''

PAREXEC_CODE = r'''# par_exec —— 接住 crayon_v2 的按鈕（由 build_crayon.py 產生）
def onPulse(par):
    c = par.owner
    if par.name == 'Installmp':
        exec(open(op('build_info')['root', 1].val + '/build_crayon.py', encoding='utf-8').read(),
             {'CRAYON_V2_ONLY_MP': True, 'CRAYON_V2_PARENT': c.parent().path, 'CRAYON_V2_NAME': c.name,
              'CRAYON_V2_DIR': op('build_info')['root', 1].val})
    elif par.name == 'Openwindow':
        w = c.op('output_window')
        if w is not None:
            w.par.winopen.pulse()
    return

import os
def onValueChange(par, prev):
    if os.environ.get('CRAYON_HEADLESS'):
        return
    c = par.owner
    if par.name == 'Mediapipe' or (par.name == 'Source' and par.eval() == 'mediapipe' and c.op('MediaPipe') is None):
        c.par.Installmp.pulse()
    return
'''

START_CODE = r'''# on_start —— 開檔時：選 mediapipe 卻還沒載入 MediaPipe → 自動載入（無頭測試時跳過）
import os
def onStart():
    c = parent()
    if os.environ.get('CRAYON_HEADLESS'):
        return
    if c.par.Mediapipe.eval() is None and c.par.Source.eval() == 'mediapipe' and c.op('MediaPipe') is None:
        run("op('%s').par.Installmp.pulse()" % c.path, delayFrames=30)
    return
'''


def pick_webcam(mp):
    try:
        p = mp.par.Webcam
        labels = list(p.menuLabels)
        log('INFO', '攝影機清單：%s' % labels)
        real = [i for i, l in enumerate(labels) if not any(k in l.lower() for k in ('obs', 'virtual'))]
        pref = [i for i in real if any(k in labels[i].lower() for k in ('usb', 'uvc', 'webcam', 'hd'))]
        idx = (pref or real or list(range(len(labels))) or [None])[0]
        if idx is not None:
            p.menuIndex = idx
            log('OK', 'MediaPipe 攝影機 = %s' % labels[idx])
    except Exception as e:
        log('TODO', '讀不到 Webcam 清單（%s）→ 手動在 MediaPipe 的 Webcam 選攝影機' % e)


def build_mediapipe(c):
    """載入 MediaPipe，只開人像分割（Selfie Multiclass），接到 mp_video / mp_seg
    Mediapipe 參數有指定（例如作品七的 /project1/stage1_face/MediaPipe）→ 直接用那個，只把分割打開，
    其他偵測（手、臉）不動、也不換攝影機。"""
    shared = c.par.Mediapipe.eval()
    if shared is not None:
        mp = shared
        if mp.par.Detectsegments.mode != ParMode.EXPRESSION:   # 作品七用表達式控制（只在蠟筆場景開），不要蓋掉
            setp(mp, Detectsegments=True)
        if getattr(mp.par, 'Smodeltype', None) is not None:
            mp.par.Smodeltype = 'selfieMulticlass'
        if getattr(mp.par, 'Showoverlays', None) is not None:
            mp.par.Showoverlays = False
        log('OK', '用共用的 MediaPipe：%s（加開 Detectsegments，其他偵測不動）' % mp.path)
    elif c.op('MediaPipe') is not None:
        mp = c.op('MediaPipe')
    else:
        tox = find_tox('MediaPipe')
        if not tox:
            log('TODO', '找不到 MediaPipe.tox（看 MEDIAPIPE_DIRS）→ 先用 Source = test')
            return False
        mp = c.loadTox(tox)
        mp.name = 'MediaPipe'
        setp(mp, externaltox=tox, enableexternaltox=True)
        place(mp, -3, -2)
    if shared is None:
        for p in mp.pars():
            if p.name.startswith('Detect') and p.isToggle:
                p.val = (p.name == 'Detectsegments')
        setp(mp, Detectsegments=True)
        if getattr(mp.par, 'Smodeltype', None) is not None:
            mp.par.Smodeltype = 'selfieMulticlass'
        if getattr(mp.par, 'Showoverlays', None) is not None:
            mp.par.Showoverlays = False
        pick_webcam(mp)
        step('臉部 478 點（五官用）', setup_face_tracking, c, mp)
    c.op('mp_video').par.top = mp.path + '/video'
    c.op('mp_seg').par.top = mp.path + '/segmentation'
    # 類別顏色直接讀 MediaPipe 的設定（改了顏色也不會壞）
    pk = c.op('pack_rgbm'), c.op('pack_face')
    for g in pk:
        for i, (nm, k) in enumerate([('uBgCol', 0), ('uFaceCol', 3), ('uHairCol', 1)]):
            for comp in 'rgb':
                p = getattr(g.par, 'vec%dvalue%s' % (i + 1, 'xyz'['rgb'.index(comp)]))
                p.expr = "op('%s').par.Scolor%d%s" % (mp.path, k, comp)
                p.mode = ParMode.EXPRESSION
    log('OK', 'MediaPipe 已載入：只開 Detectsegments（Selfie Multiclass），Showoverlays 關')
    return True


def setup_face_tracking(c, mp):
    """自己載入的 MediaPipe：多開臉部 landmarks + face_tracking.tox，Facepoints 接 Extract_CHOPs/rename1（五官用）"""
    if getattr(mp.par, 'Detectfacelandmarks', None) is not None:
        mp.par.Detectfacelandmarks = True
    if getattr(mp.par, 'Fnumfaces', None) is not None:
        mp.par.Fnumfaces = 1
    ft = c.op('face_tracking')
    if ft is None:
        tox = find_tox('face_tracking')
        if not tox:
            log('TODO', '找不到 face_tracking.tox → 五官不會畫（Facepoints 手動指定臉部點 CHOP）')
            return False
        ft = c.loadTox(tox)
        ft.name = 'face_tracking'
        place(ft, -2, -2)
        for n, v in (('Chops', True), ('Points', False), ('Sops', False), ('Blendshapes', False),
                     ('Transformationmatricies', False)):
            if getattr(ft.par, n, None) is not None:
                setp(ft, **{n: v})
        if getattr(ft.par, 'Pointtype', None) is not None:
            setp(ft, Pointtype='full')
        if not ft.inputConnectors[0].connections:
            mp.outputConnectors[1].connect(ft.inputConnectors[0])     # MediaPipe 輸出 1 = face_landmarks
    raw = ft.op('Extract_CHOPs/rename1')
    if raw is not None and not c.par.Facepoints.val:
        c.par.Facepoints = raw.path
        c.par.Featureymode = 'clean'
    elif raw is None and not c.par.Facepoints.val:
        c.par.Facepoints = ft.path + '/facePoints'
        c.par.Featureymode = 'facepoints'
    return True


def add_face_layer(c, keep):
    """五官層（face_features.py）；Facepoints：保留舊值 → CRAYON_V2_FACEPOINTS → /project1/shared_face_pts（作品七）"""
    g = {'CRAYON_V2_DIR': ROOT_DIR}
    exec(open(ROOT_DIR + '/face_features.py', encoding='utf-8').read(), g)
    fp = keep.get('Facepoints') or globals().get('CRAYON_V2_FACEPOINTS') or ''
    if not fp and op('/project1/shared_face_pts') is not None:
        fp = '/project1/shared_face_pts'
    g['add_face'](c, facepoints=fp, keep={k: v for k, v in keep.items() if k.startswith('Feature')})
    for l in g['FF_LOG']:
        LOG.append(l)
    return True


def build(P, keep):
    c = P.create(baseCOMP, NAME)
    c.nodeX, c.nodeY = 0, 0
    c.comment = '蠟筆 line boil v2（build_crayon.py 產生）'
    kill_docked(c)
    for ch in list(c.children):
        ch.destroy()
    step('建立 Custom Parameters', build_params, c, keep)

    info = c.create(tableDAT, 'build_info')
    info.clear()
    info.appendRow(['root', ROOT_DIR])
    info.appendRow(['glsl', GLSL_DIR])
    place(info, -3, 8)

    # ---------- GLSL 檔 ----------
    D = {}
    files = [('src_pack', 'src_pack.glsl'), ('test_src', 'test_src.glsl'), ('hold', 'hold.glsl'),
             ('analysis', 'analysis.glsl'), ('strokes', 'strokes.glsl'), ('stroke_vert', 'stroke_vert.glsl'),
             ('stroke_frag', 'stroke_frag.glsl'), ('paper', 'paper.glsl'), ('composite', 'composite.glsl'),
             ('expo', 'expo.glsl')]
    for i, (n, f) in enumerate(files):
        D[n] = step('Text DAT %s ← glsl/%s' % (n, f), glsl_dat, c, 'glsl_' + n, f, -3 + (i % 3), 10 + i // 3)

    # ---------- 色票 ----------
    def mk_palette():
        t = c.create(tableDAT, 'palette_keys')
        t.clear()
        t.appendRow(['pos', 'r', 'g', 'b', 'a'])
        for i, hx in enumerate(PALETTE):
            r, g, b = [int(hx[j:j + 2], 16) / 255.0 for j in (0, 2, 4)]
            t.appendRow(['%.4f' % (i / 8.0), '%.4f' % r, '%.4f' % g, '%.4f' % b, '1'])
        place(t, -3, 6)
        rp = c.create(rampTOP, 'palette_ramp')
        kill_docked(rp)
        setp(rp, dat=t.name, type='horizontal', interpnotches='step', outputresolution='custom',
             resolutionw=8, resolutionh=1, format='rgba16float', interpspace='linear')
        place(rp, -2, 6)
        sel = c.create(selectTOP, 'palette')
        setx(sel, top="parent().par.Palette.eval() or './palette_ramp'")
        place(sel, -1, 6)
    step('色票 palette_keys → palette_ramp（8x1）→ palette', mk_palette)

    # ---------- boil clock ----------
    def mk_boil():
        b = c.create(constantCHOP, 'boil')
        b.seq.const.numBlocks = 2
        setp(b, const0name='boil', const1name='new', const0value=0, const1value=1)
        place(b, 0, -2)
        e = c.create(executeDAT, 'boil_clock')
        e.text = BOIL_CODE
        setp(e, framestart=True, active=True)
        place(e, 1, -2)
    step('boil_clock（Execute DAT）+ boil（Constant CHOP）', mk_boil)
    NEW = "op('boil')['new']"
    BOIL = "op('boil')['boil']"

    # ---------- 來源 ----------
    def mk_source():
        t_rgbm = gtop(c, 'test_rgbm', D['test_src'], [], 0, 0, res=(640, 360), fmt='rgba8fixed',
                      vecs=[('uT', ['absTime.seconds', 0, 0, 0])])
        t_face = gtop(c, 'test_face', D['test_src'], [], 0, 1, res=(640, 360), fmt='rgba8fixed',
                      vecs=[('uT', ['absTime.seconds', 1, 0, 0])])
        mv = c.create(selectTOP, 'mp_video'); place(mv, 1, -1)
        ms = c.create(selectTOP, 'mp_seg'); place(ms, 1, -0.4)
        vdi = c.create(videodeviceinTOP, 'cam_device'); place(vdi, 1, 2)
        setp(vdi, active=False)
        setx(vdi, active="parent().par.Source.eval() == 'camera'")
        cam = c.create(switchTOP, 'cam_sel')
        for i in (mv, t_rgbm, vdi):
            link(i, cam)
        setx(cam, index="parent().par.Source.menuIndex")
        place(cam, 2, 0)
        seg = c.create(switchTOP, 'seg_sel')
        for i in (ms, t_face, t_face):
            link(i, seg)
        setx(seg, index="parent().par.Source.menuIndex")
        place(seg, 2, 1)
        vec_src = lambda which: [
            ('uSrc', ["parent().par.Source.menuIndex", PP + 'Segtolerance', which, 0]),
            ('uBgCol', [0, 0, 0, 1]), ('uFaceCol', [1, 0.77, 0, 1]), ('uHairCol', [0.76, 0, 0.13, 1])]
        # 攝影機不是 16:9（例如 640x480）→ 等比放大填滿 640x360、多的裁掉（不會被拉扁）
        fits = []
        for nm, src, row in (('cam_fit', cam, 0), ('seg_fit', seg, 1)):
            ft = c.create(fitTOP, nm)
            link(src, ft)
            setp(ft, outputresolution='custom', resolutionw=640, resolutionh=360, fit='fitoutside')
            place(ft, 2.5, row)
            fits.append(ft)
        setp(cam, outputresolution='useinput')
        setp(seg, outputresolution='useinput')
        gtop(c, 'pack_rgbm', D['src_pack'], fits, 3, 0, res=(AN_W, AN_H), vecs=vec_src(0), filt='mipmap')
        gtop(c, 'pack_face', D['src_pack'], fits, 3, 1, res=(AN_W, AN_H), vecs=vec_src(1), filt='mipmap')
    step('來源：test_rgbm / mp_video / cam_device → cam_sel；分割 → seg_sel；pack_rgbm、pack_face', mk_source)

    # ---------- sample & hold ----------
    def mk_hold():
        vh = [('uHold', [NEW, 0, 0, 0])]
        pr, pf = c.op('pack_rgbm'), c.op('pack_face')
        fb_cam = c.create(feedbackTOP, 'fb_cam'); link(pr, fb_cam); place(fb_cam, 4, -1)
        fb_prev = c.create(feedbackTOP, 'fb_prev'); place(fb_prev, 4, 2)
        fb_face = c.create(feedbackTOP, 'fb_face'); link(pf, fb_face); place(fb_face, 4, 3)
        hc = gtop(c, 'hold_cam', D['hold'], [pr, fb_cam], 5, 0, vecs=vh)
        hp = gtop(c, 'hold_prev', D['hold'], [fb_cam, fb_prev], 5, 1, vecs=vh)
        hf = gtop(c, 'hold_face', D['hold'], [pf, fb_face], 5, 2, vecs=vh)
        link(fb_cam, fb_prev)
        setp(fb_cam, top=hc.name); setp(fb_prev, top=hp.name); setp(fb_face, top=hf.name)
    step('sample & hold：hold_cam / hold_prev / hold_face（Feedback TOP）', mk_hold)

    # ---------- 分析 ----------
    def mk_analysis():
        ex = gtop(c, 'expo', D['expo'], [c.op('hold_cam')], 6, -1.2, res=(32, 18))
        ea = c.create(resolutionTOP, 'expo_avg')
        link(ex, ea)
        setp(ea, outputresolution='custom', resolutionw=1, resolutionh=1, inputfiltertype='mipmap', format='rgba32float')
        place(ea, 7, -1.2)
        ins = [c.op('hold_cam'), c.op('hold_prev'), c.op('hold_face'), ea]
        for k, nm in enumerate(('ana_A', 'ana_B', 'ana_C')):
            gtop(c, nm, D['analysis'], ins, 6, k, vecs=[
                ('uA', [PP + 'Contrast', PP + 'Tonenoise', PP + 'Maskfeather', k]),
                ('uB', [BOIL, PP + 'Boilseed', PP + 'Autoexpose', 0])])
        ar = c.create(resolutionTOP, 'mask_area')
        link(c.op('ana_A'), ar)
        setp(ar, outputresolution='custom', resolutionw=1, resolutionh=1, inputfiltertype='mipmap',
             format='rgba16float')
        place(ar, 7, 3)
    step('分析層：ana_A（分區/邊緣/遮罩）ana_B（方向/臉）ana_C（動作）mask_area', mk_analysis)

    # ---------- 筆觸資料 ----------
    LAYERS = [('bg', 0, '0.5'), ('fill', 1, '1.0'), ('line', 2, '0.5')]

    def mk_strokes():
        ins = [c.op('ana_A'), c.op('ana_B'), c.op('ana_C'), c.op('hold_cam'), c.op('mask_area'), c.op('palette')]
        for li, (ln, lid, frac) in enumerate(LAYERS):
            H = "max(1, int(int(parent().par.Maxinstances.eval()) * %s / 256))" % frac
            if ln == 'fill':
                cnt = "int(parent().par.Maxinstances.eval()) * parent().par.Strokecount"
            elif ln == 'bg':
                cnt = "int(parent().par.Maxinstances.eval()) * 0.5 * (1 if parent().par.Bgenable else 0)"
            else:
                cnt = "int(parent().par.Maxinstances.eval()) * min(0.5, 0.4 * max(1, parent().par.Contourpasses) / 3)"
            for which in (0, 1):
                gtop(c, 'st_%s%d' % (ln, which), D['strokes'], ins, 8 + which, li * 1.2, res=(256, H),
                     fmt='rgba32float', vecs=[
                         ('uS0', [lid, BOIL, PP + 'Boilseed', which]),
                         ('uS1', [cnt, PP + 'Patchsize', PP + 'Strokelength', PP + 'Strokewidth']),
                         ('uS2', [PP + 'Widthvariance', PP + 'Anglejitter', PP + 'Tonelevels', PP + 'Highlightcut']),
                         ('uS3', [PP + 'Edgethreshold', PP + 'Contourpasses', PP + 'Overshoot', PP + 'Contourbreak']),
                         ('uS4', [PP + 'Contourwidth', PP + 'Fillspill', PP + 'Shadowblue', PP + 'Graymix']),
                         ('uS5', [PP + 'Jitterbase', PP + 'Motiongain', PP + 'Darkgain', PP + 'Jittermax']),
                         ('uS6', [PP + 'Motionstreak', PP + 'Depthscale', PP + 'Facedetail',
                                  PP + 'Outputw / max(1, ' + PP + 'Outputh)']),
                         ('uS7', [PP + 'Bgdensity', PP + 'Bgopacity', PP + 'Aerialfade', PP + 'Bgcoolshift']),
                         ('uS8', [PP + 'Bgdetail', '1 if parent().par.Bgenable else 0', 0, 0])], filt='linear')
                c.op('st_%s%d' % (ln, which)).par.inputfiltertype = 'linear'
    step('筆觸資料：st_bg / st_fill / st_line（每層 2 張 32-bit 貼圖）', mk_strokes)

    # ---------- 紙紋 ----------
    step('紙紋 paper（程式生成）', lambda: gtop(c, 'paper', D['paper'], [], 8, 4.5, res=(OUT_W, OUT_H), fmt='rgba8fixed'))

    # ---------- 畫筆觸：Geometry COMP instancing + GLSL MAT ----------
    def mk_render():
        cam = c.create(cameraCOMP, 'cam')
        setp(cam, projection='ortho', orthowidth=2, tz=5)
        place(cam, 10, 4.5)
        for li, (ln, lid, frac) in enumerate(LAYERS):
            m = c.create(glslMAT, 'mat_' + ln)
            kill_docked(m)
            setp(m, vdat=D['stroke_vert'].name, pdat=D['stroke_frag'].name, blending=True,
                 srcblend='one', destblend='omsa', depthtest=False, depthwriting=False, cullface='neither')
            m.seq.sampler.numBlocks = 4
            for i, (sn, top) in enumerate([('sData0', 'st_%s0' % ln), ('sData1', 'st_%s1' % ln),
                                           ('sPal', 'palette'), ('sPaper', 'paper')]):
                setattr(m.par, 'sampler%dname' % i, sn)
                setattr(m.par, 'sampler%dtop' % i, top)
                setattr(m.par, 'sampler%dfilter' % i, 'nearest' if i < 3 else 'linear')
            uniforms(m, [('uV', [PP + 'Outputw / max(1, ' + PP + 'Outputh)', 1.0, 0, 0]),
                         ('uF', [PP + 'Grain', OUT_W, OUT_H, 0])])
            place(m, 10, li * 1.2)
            g = c.create(geometryCOMP, 'geo_' + ln)
            for ch in list(g.children):
                ch.destroy()
            r = g.create(rectangleSOP, 'quad')
            setp(r, sizex=1, sizey=1)
            r.render = True
            r.display = True
            setp(g, material=m.path, instancing=True, instancecountmode='manual')
            setx(g, numinstances="op('st_%s0').width * op('st_%s0').height" % (ln, ln))
            place(g, 11, li * 1.2)
            rt = c.create(renderTOP, 'r_' + ln)
            setp(rt, camera=cam.name, geometry=g.name, lights='', bgcolora=0, format='rgba16float',
                 antialias='aa2', outputresolution='custom')
            setx(rt, resolutionw=OUT_W, resolutionh=OUT_H)
            place(rt, 12, li * 1.2)
    step('筆觸繪製：geo_* (instancing) + mat_* (GLSL MAT) + r_* (Render TOP)', mk_render)

    # ---------- 合成 ----------
    def mk_comp():
        fb_final = c.create(feedbackTOP, 'fb_final'); place(fb_final, 13, 4)
        fb_onion = c.create(feedbackTOP, 'fb_onion'); place(fb_onion, 13, 5)
        ho = gtop(c, 'hold_onion', D['hold'], [fb_final, fb_onion], 14, 5, vecs=[('uHold', [NEW, 0, 0, 0])])
        link(fb_final, fb_onion)
        setp(fb_onion, top=ho.name)
        ins = [c.op('paper'), c.op('r_bg'), c.op('r_fill'), c.op('r_line'), ho,
               c.op('ana_A'), c.op('ana_C'), c.op('palette')]
        comp = gtop(c, 'composite', D['composite'], ins, 14, 1, res=(OUT_W, OUT_H), fmt='rgba8fixed', vecs=[
            ('uC', [PP + 'Onionskin', 'parent().par.Debugview.menuIndex', PP + 'Tonelevels', PP + 'Highlightcut']),
            ('uC2', [PP + 'Grain', "1 if parent().par.Bgenable else 0", 0, 0])])
        link(c.op('paper'), fb_final)
        setp(fb_final, top=comp.name)
        n = c.create(nullTOP, 'null_out'); link(comp, n); place(n, 15, 1)
        o = c.create(outTOP, 'out1'); link(n, o); place(o, 16, 1)
        w = c.create(windowCOMP, 'output_window')
        setp(w, winop=n.path, title='crayon_v2', size='custom', winw=1280, winh=720, justifyh='center', justifyv='center')
        place(w, 16, 2.5)
        c.par.opviewer = './null_out'
    step('合成 composite（紙→背景→色塊→輪廓＋onion skin＋debug）→ null_out → out1', mk_comp)

    # ---------- 按鈕與開檔 ----------
    def mk_exec():
        pe = c.create(parameterexecuteDAT, 'par_exec')
        pe.text = PAREXEC_CODE
        setp(pe, op=c.path, pars='*', custom=True, builtin=False, valuechange=True, onpulse=True, active=True)
        place(pe, 2, -2)
        st = c.create(executeDAT, 'on_start')
        st.text = START_CODE
        setp(st, start=True, active=True)
        place(st, 3, -2)
    step('par_exec（按鈕）+ on_start（開檔自動載入 MediaPipe）', mk_exec)

    readme = c.create(textDAT, 'README')
    readme.text = __doc__ if '__doc__' in globals() and __doc__ else 'crayon_v2'
    place(readme, -3, -2)
    return c


def main():
    P = op(PARENT)
    if P is None:
        raise SystemExit('找不到 %s' % PARENT)
    old = P.op(NAME)
    if globals().get('CRAYON_V2_ONLY_MP'):
        if old is None:
            raise SystemExit('找不到 %s/%s' % (PARENT, NAME))
        step('載入 MediaPipe', build_mediapipe, old)
        old.par.Source = 'mediapipe'
        return old
    keep = {}
    if old is not None:
        for p in old.customPars:
            if not p.isPulse:
                keep[p.name] = p.eval() if not p.isOP else (p.val or '')
        old.destroy()
        log('INFO', '已刪掉舊的 %s（保留 %d 個參數值）' % (NAME, len(keep)))
    c = build(P, keep)
    step('五官層（face_features.py：眉/眼/瞳孔/鼻/嘴/臉框）', add_face_layer, c, keep)
    if c.par.Mediapipe.eval() is not None or (LOAD_MP and c.par.Source.eval() == 'mediapipe'):
        step('載入 MediaPipe', build_mediapipe, c)
    nfail = sum(1 for l in LOG if l.startswith('[FAIL]'))
    bl = c.create(textDAT, 'build_log')
    bl.text = '\n'.join(LOG)
    place(bl, -3, -1)
    log('INFO', '完成：%s，失敗 %d 步（看 %s/build_log）' % (c.path, nfail, c.path))
    return c


CRAYON_V2 = main()

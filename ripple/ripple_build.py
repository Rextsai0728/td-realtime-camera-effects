# -*- coding: utf-8 -*-
# ripple_build.py ─ 「模糊波紋 Ripple」v2：p5（main.js 第 618–750 行 ripple.js + camerafx.js 臉部輪廓）移植成 TouchDesigner
#   v2：鏡頭改由 MediaPipe 提供（跟 p5 原作用 ml5 FaceMesh 一樣），臉也會驅動波紋：
#       眨眼 → 兩眼各掉一滴水；張嘴 → 嘴巴像噴泉一樣一直冒出一圈圈波；畫面上疊 p5 同款的臉部輪廓線。
#   用法（Textport）：
#     exec(open(r'path/to/ripple/ripple_build.py', encoding='utf-8').read())
#   可以重複執行：每次先清空 RP_ROOT 裡的東西再重建。
#   設定（執行前放進 globals，可省略）：
#     RP_ROOT         要建在哪個 COMP（預設 /project1/ripple，不存在就自動建一個 Base COMP）
#     RP_CAM_FROM     共用既有的 Video Device In（例如學習組合包的 '/project1/exhibit/cam_dev'）。
#                     有設這個就「不」載入 MediaPipe（同一顆鏡頭只能被一個程式開），臉部功能會關閉。
#     RP_NO_FINISH    True = 不做 150 幀後的自我檢查（截圖 + log）
#     RP_NO_KEEPALIVE True = 不建 keepalive（每幀主動拉一次 final）
#     RP_NO_TOPLEVEL  True = 不在上一層（/project1）放「ripple_view」預覽和說明
#   ※ 跟 build_td.py（exhibit）裡原本的 ripple 完全分開，不共用任何節點。
import traceback, json, os

OW, OH = 1280, 720            # 輸出解析度（MediaPipe 的鏡頭是 16:9；免費版上限 1280）
SW, SH = 640, 360             # 波動模擬的解析度（p5 用 640×480 的 4:3；這裡跟著鏡頭改成 16:9）
_rp_path = globals().get('RP_ROOT', '/project1/ripple')
root = op(_rp_path)
# 用 Container COMP（不是 Base COMP）：MediaPipe 的 face_tracking 會讀 parent().width / height，Base COMP 沒有這兩個值
if root is not None and root.OPType == 'baseCOMP' and root.path != '/project1':
    _x, _y, _par, _nm = root.nodeX, root.nodeY, root.parent(), root.name
    root.destroy()
    root = _par.create(containerCOMP, _nm); root.nodeX, root.nodeY = _x, _y
if root is None:
    _par, _nm = _rp_path.rsplit('/', 1)
    root = (op(_par) or op('/project1')).create(containerCOMP, _nm or 'ripple')
    root.nodeX, root.nodeY = 0, 0
try:
    root.color = (0.15, 0.3, 0.45)
    root.par.w = OW // 2; root.par.h = OH // 2
except Exception:
    pass
WARN = []
TAG = 'ripplekit'
BASE = globals().get('RP_LOG_DIR', project.folder).replace('\\', '/').rstrip('/') + '/'
LOG_PATH = BASE + 'ripple_log.json'
SHOT_PATH = BASE + 'ripple_shot.png'
PAL = globals().get('RP_MEDIAPIPE_DIR', os.path.expanduser('~/Documents/Derivative/Palette/MediaPipe')).replace('\\', '/').rstrip('/') + '/'
CAM_FROM = globals().get('RP_CAM_FROM')
USE_MP = not CAM_FROM

# ───────────── 容錯小工具（同 camfx_build.py） ─────────────
def sp(o, names, value):
    if isinstance(names, str): names = [names]
    for n in names:
        p = getattr(o.par, n, None)
        if p is not None:
            try:
                p.val = value; return True
            except Exception:
                pass
    WARN.append('%s: %s 設不上 = %r' % (o.name, '/'.join(names), value)); return False

def se(o, names, expr):
    if isinstance(names, str): names = [names]
    for n in names:
        p = getattr(o.par, n, None)
        if p is not None:
            try:
                p.expr = expr; p.mode = ParMode.EXPRESSION; return True
            except Exception:
                pass
    WARN.append('%s: %s 表達式設不上 = %r' % (o.name, '/'.join(names), expr)); return False

def sm(o, name, options):
    p = getattr(o.par, name, None)
    if p is None:
        WARN.append('%s.par.%s 不存在' % (o.name, name)); return False
    names = list(p.menuNames) if p.isMenu else []
    for opt in options:
        if not names or opt in names:
            try:
                p.val = opt; return True
            except Exception:
                pass
    WARN.append('%s.par.%s 選項 %s 不合法（%s）' % (o.name, name, options, names[:12])); return False

def res(o, w=OW, h=OH):
    sm(o, 'outputresolution', ['custom']); sp(o, 'resolutionw', w); sp(o, 'resolutionh', h)

def wire(dst, srcs):
    for i, s in enumerate(srcs):
        try: dst.inputConnectors[i].connect(s)
        except Exception as e: WARN.append('連線 %s → %s[%d] (%s)' % (s.name, dst.name, i, e))

def tagit(o):
    try: o.tags.add(TAG)
    except Exception: pass

def mk(typ, name, x, y, comment='', where=None):
    o = (where or root).create(typ, name)
    o.nodeX, o.nodeY = int(x * 200), int(-y * 170)
    tagit(o)
    if comment:
        try: o.comment = comment
        except Exception: pass
    return o

def note(name, x, y, w, h, title, body, color=(0.15, 0.25, 0.4), where=None):
    try:
        a = (where or root).create(annotateCOMP, name)
        a.nodeX, a.nodeY = int(x * 200) - 20, int(-y * 170) - int(h) + 140
        a.nodeWidth, a.nodeHeight = int(w), int(h)
        tagit(a)
        sp(a, 'Titletext', title); sp(a, 'Bodytext', body)
        for n, v in zip(('Backcolorr', 'Backcolorg', 'Backcolorb'), color): sp(a, n, v)
        sp(a, 'Backcoloralpha', 0.4)
        try: a.par.Bodyfontsize = 11
        except Exception: pass
        return a
    except Exception as e:
        WARN.append('註解 %s 失敗 (%s)' % (name, e))

def uni(g, idx, name, exprs):
    # GLSL TOP「Vectors」頁：第 idx 組 uniform 叫 name，x/y/z/w 各用一條表達式
    sp(g, ['vec%dname' % idx, 'uniname%d' % idx], name)
    for comp, e in zip('xyzw', exprs):
        se(g, ['vec%dvalue%s' % (idx, comp), 'value%d%s' % (idx, comp)], e)

def nodocked(o):
    # GLSL / Script 節點會自動附帶 docked DAT，刪掉，改用我們自己的 Text DAT
    try:
        for d in list(o.docked): d.destroy()
    except Exception: pass

def glsl(name, x, y, dat, inputs, comment, w=OW, h=OH, fmt=None):
    g = mk(glslTOP, name, x, y, comment)
    nodocked(g)
    sp(g, 'pixeldat', dat.name)
    res(g, w, h)
    if fmt: sm(g, 'format', fmt)
    wire(g, inputs)
    return g

# ───────────── 0. 清空重建 ─────────────
for c in list(root.children):
    try:
        # 萬一 RP_ROOT 指到 /project1 本身，只刪自己建的（有 tag 的）東西
        if root.path != '/project1' or TAG in c.tags:
            c.destroy()
    except Exception:
        pass
for pg in list(root.customPages):
    if pg.name == 'Ripple': pg.destroy()
TOP_PARENT = root.parent()
if TOP_PARENT is not None and root.path != '/project1':
    for c in list(TOP_PARENT.children):
        try:
            if TAG + '_top' in c.tags: c.destroy()
        except Exception: pass

# ───────────── 1. 參數頁 Ripple（取代 p5 程式裡寫死的數字） ─────────────
page = root.appendCustomPage('Ripple')
FLOATS = [  # 名稱, 標籤, 預設, 滑桿最小, 最大
    ('Damping',    '阻尼（越大波越久）',           0.955, 0.8, 0.999),
    ('Motionth',   '動作門檻',                     0.22,  0.0, 1.0),
    ('Motiongain', '動作注入量',                   1.3,   0.0, 5.0),
    ('Refract',    '折射強度',                     0.13,  0.0, 0.5),
    ('Specpow',    '高光銳利度',                   28.0,  1.0, 128.0),
    ('Specamt',    '高光亮度',                     0.35,  0.0, 2.0),
    ('Blinkgain',  '臉：眨眼水滴強度',             1.5,   0.0, 5.0),
    ('Mouthgain',  '臉：張嘴噴泉強度',             1.2,   0.0, 3.0),
    ('Overlay',    '臉：輪廓線亮度（0 = 不畫）',   0.85,  0.0, 1.0),
]
for n, lab, d, lo, hi in FLOATS:
    q = page.appendFloat(n, label=lab)[0]
    q.default = d; q.val = d; q.normMin = lo; q.normMax = hi
    try: q.clampMin = True; q.clampMax = True; q.min = lo; q.max = hi
    except Exception: pass
ps = page.appendMenu('Source', label='鏡頭來源')[0]
if USE_MP:
    ps.menuNames = ['mediapipe', 'camera']
    ps.menuLabels = ['MediaPipe（有臉部偵測，預設）', 'Video Device In（沒有臉部偵測）']
else:
    ps.menuNames = ['camera']; ps.menuLabels = ['共用 ' + CAM_FROM + '（沒有臉部偵測）']
ps.default = ps.menuNames[0]; ps.val = ps.menuNames[0]
for n, lab, d in (('Faceon', '臉驅動波紋（眨眼 / 張嘴）', True),
                  ('Flipy', '波紋 Y 方向反轉（方向看起來不對時打勾）', False),
                  ('Demo', '示範模式（不用鏡頭）', False),
                  ('Bypass', '關掉效果、只顯示鏡像畫面（= 原本的 W 鍵）', False)):
    t = page.appendToggle(n, label=lab)[0]
    t.default = d; t.val = d
page.appendPulse('Reset', label='讓水面恢復平靜')
P = 'parent().par.'

# ───────────── 2. 輸入（第 0～4 欄） ─────────────
if USE_MP:
    mp = None
    try:
        # ⚠ 不要用 loadTox：MediaPipe.tox 裡的 external_tox_check 會在「元件被建立的那一刻」(onCreate)
        #   檢查 Enable External .tox，還是關的就跳「Externalise MediaPipe tox」對話框（會卡住 TD）。
        #   → 先建一個空的 Container COMP、把 External .tox 路徑和開關都設好，再叫它從檔案載入。
        mp = root.create(containerCOMP, 'MediaPipe')
        mp.nodeX, mp.nodeY = int(-1.6 * 200), int(-0.5 * 170)
        mp.par.externaltox = PAL + 'MediaPipe.tox'   # 187MB → 用「連結」，不存進 .toe
        mp.par.enableexternaltox = True
        mp.par.reinitnet.pulse()                     # = 參數頁 Common →「Re-Init Network」：從檔案載入
        if not hasattr(mp.par, 'Webcam'):
            raise RuntimeError('MediaPipe.tox 沒有載入成功（找不到 Webcam 參數）')
        tagit(mp)
        try: op.TDResources.PopDialog.Close()       # 保險：萬一還是跳出來，直接關掉
        except Exception: pass
        for n in ('Detectgestures', 'Detectposes', 'Detectobjects', 'Detectimages', 'Detectsegments',
                  'Detectimageembeddings', 'Detectfaces'):
            if hasattr(mp.par, n): setattr(mp.par, n, False)
        sp(mp, 'Detectfacelandmarks', True); sp(mp, 'Fblendshapes', True)
        sp(mp, 'Showoverlays', False)                 # 要乾淨的鏡頭畫面；輪廓線我們自己畫
        sp(mp, 'Resolutionw', OW); sp(mp, 'Resolutionh', OH)
        # 攝影機：你的電腦上「OBS 拿實體鏡頭 → 啟動虛擬攝影機 → TD 全部讀 OBS Virtual Camera」最穩
        #（數位人專案驗證過；這樣好幾個 TD 檔可以同時用鏡頭）。沒有 OBS 虛擬攝影機才用 USB 鏡頭。
        wc = getattr(mp.par, 'Webcam', None)
        if wc is not None:
            labels = list(wc.menuLabels); names = list(wc.menuNames)
            pick = [i for i, lb in enumerate(labels) if 'OBS Virtual Camera' in lb] or \
                   [i for i, lb in enumerate(labels) if 'USB' in lb or 'UVC' in lb]
            if pick:
                wc.val = names[pick[0]]
        mp.comment = '① MediaPipe（= p5 的 ml5 FaceMesh）：開鏡頭 + 找 478 個臉部點。點它可選攝影機'
    except Exception as e:
        WARN.append('MediaPipe 載入失敗（%s）→ 會用 Video Device In / 示範畫面' % e)
        mp = None
    ft = None
    if mp is not None:
        try:
            ft = root.loadTox(PAL + 'face_tracking.tox')
            ft.name = 'face_tracking'
            ft.nodeX, ft.nodeY = int(-1.6 * 200), int(-2.2 * 170)
            tagit(ft)
            sp(ft, 'Chops', True); sp(ft, 'Blendshapes', True)
            ok = False
            for oc in mp.outputConnectors:
                if oc.outOP is not None and oc.outOP.name == 'face_landmarks':
                    ft.inputConnectors[0].connect(oc); ok = True; break
            if not ok: WARN.append('face_tracking 找不到 MediaPipe 的 face_landmarks 輸出')
            ft.comment = '把 MediaPipe 的文字資料轉成 CHOP：facePoints（478 點 x,y,z）、blend_shapes（52 種表情 0~1）'
        except Exception as e:
            WARN.append('face_tracking 載入失敗（%s）' % e)
            ft = None
    ff = None
    if ft is not None:
        try:
            ff = root.loadTox(PAL + 'face_features.tox')
            ff.name = 'face_features'
            ff.nodeX, ff.nodeY = int(-1.6 * 200), int(-3.6 * 170)
            tagit(ff)
            sp(ff, 'Aspect', OW / OH)
            # 接法照數位人 stage1（實測可用）：MediaPipe 8 = video → ff 0；ft 3 = facePoints → ff 1；
            # ft 2 = blend_shapes → ff 2；ft 1 = transformation_matricies → ff 3
            for a_, ai, b_, bi in ((mp, 8, ff, 0), (ft, 3, ff, 1), (ft, 2, ff, 2), (ft, 1, ff, 3)):
                try: a_.outputConnectors[ai].connect(b_.inputConnectors[bi])
                except Exception as e: WARN.append('face_features 接線 %s[%d] 失敗（%s）' % (a_.name, ai, e))
            ff.comment = '把臉部點整理成好用的訊號：blink_l / blink_r（眨眼）、mouth_open（張嘴）、face_active…'
        except Exception as e:
            WARN.append('face_features 載入失敗（%s）' % e)
            ff = None
    mp_video = mk(selectTOP, 'mp_video', -0.6, 0, 'MediaPipe 的鏡頭畫面（乾淨、沒疊線）')
    sp(mp_video, 'top', 'MediaPipe/video')
    mp_fit = mk(fitTOP, 'mp_fit', -0.6, 1, '統一成 1280×720'); wire(mp_fit, [mp_video]); res(mp_fit)
    sm(mp_fit, 'fit', ['fitoutside', 'fill'])
    # 鏡頭被別的程式（OBS、瀏覽器、Discord…）占住時，MediaPipe 會給一張「全黑」的 1280×720 → 用平均亮度判斷
    mp_level = mk(analyzeTOP, 'mp_level', -0.6, 2, '平均亮度：全黑（< 0.02）= 鏡頭沒畫面 → 自動換示範畫面')
    wire(mp_level, [mp_video]); sm(mp_level, 'op', ['average'])
    mp_lvl = mk(toptoCHOP, 'mp_lvl', -0.6, 3, '把那 1 個像素的亮度變成 CHOP 數字（r）')
    sp(mp_lvl, 'top', 'mp_level')
    cam_dev = mk(videodeviceinTOP, 'cam_dev', 0, 0, '① 備用攝影機（來源選 Video Device In 才會開，避免跟 MediaPipe 搶鏡頭）')
    se(cam_dev, 'active', P + "Source.eval() == 'camera'")
    # 備用鏡頭也讀 OBS Virtual Camera（跟 MediaPipe、數位人 / LivePortrait 系列統一：實體鏡頭只給 OBS 拿）
    _dv = getattr(cam_dev.par, 'device', None)
    if _dv is not None:
        try:
            _hit = [n for n, lb in zip(_dv.menuNames, _dv.menuLabels) if 'OBS' in lb or 'OBS' in n]
            if _hit: _dv.val = _hit[0]
            else: WARN.append('cam_dev 的裝置清單裡沒有 OBS Virtual Camera（OBS 沒開？）→ 用預設鏡頭')
        except Exception as e:
            WARN.append('cam_dev 選 OBS 失敗（%s）' % e)
    # 每次開檔：等 MediaPipe 載入後再確認一次 Webcam = OBS Virtual Camera，不是的話換過去並按 Reset
    cp_ = mk(executeDAT, 'cam_pick', -1.6, 1.3, '開檔 5 秒後：確認 MediaPipe / cam_dev 都讀 OBS Virtual Camera（攝影機統一給 OBS）')
    cp_.text = ("# 攝影機統一用 OBS：OBS 拿實體鏡頭 → 啟動虛擬相機 → 所有 TD 檔都讀 OBS Virtual Camera\n"
                "def _pick():\n"
                "\tmp = op('MediaPipe')\n"
                "\twc = getattr(mp.par, 'Webcam', None) if mp is not None else None\n"
                "\tif wc is not None and 'OBS' not in str(wc.menuLabels[wc.menuIndex] if wc.menuIndex >= 0 else ''):\n"
                "\t\thit = [n for n, lb in zip(wc.menuNames, wc.menuLabels) if 'OBS' in lb]\n"
                "\t\tif hit:\n"
                "\t\t\twc.val = hit[0]\n"
                "\t\t\tif hasattr(mp.par, 'Reset'): mp.par.Reset.pulse()\n"
                "\t\t\tprint('[ripple] MediaPipe 攝影機改成 OBS Virtual Camera')\n"
                "\tdv = op('cam_dev').par.device\n"
                "\thit = [n for n, lb in zip(dv.menuNames, dv.menuLabels) if 'OBS' in lb]\n"
                "\tif hit and dv.eval() != hit[0]: dv.val = hit[0]\n"
                "def onStart():\n"
                "\trun('args[0]()', _pick, delayFrames=300)\n"
                "\treturn\n")
    sp(cp_, 'start', True)
else:
    mp = ft = None
    cam_dev = mk(selectTOP, 'cam_dev', 0, 0, '① 攝影機：共用 ' + CAM_FROM + '（同一顆鏡頭只能被開一次）')
    sp(cam_dev, 'top', CAM_FROM)
cam_fit = mk(fitTOP, 'cam_fit', 0, 1, '統一成 1280×720'); wire(cam_fit, [cam_dev]); res(cam_fit)
sm(cam_fit, 'fit', ['fitoutside', 'fill'])

# 示範備援：彩色噪波當背景，白色圓左右來回移動 → 圓的邊緣每幀都有「動作」→ 會一直激起波紋
demo_noise = mk(noiseTOP, 'demo_noise', 1, 0, '示範背景：慢慢流動的彩色噪波（每幀變化很小，不會超過動作門檻；有顏色才看得出色差）')
res(demo_noise); sp(demo_noise, 'mono', False); sp(demo_noise, 'amp', 0.45); sp(demo_noise, 'offset', 0.45)
sp(demo_noise, 'period', 0.45); sp(demo_noise, 'harmon', 3)
se(demo_noise, 'tz', 'absTime.seconds * 0.05')
demo_circle = mk(circleTOP, 'demo_circle', 1, 1, '示範主角：白色圓，x = 0.3·sin(1.3t) 左右擺動（y 也小小擺動）')
res(demo_circle)
sp(demo_circle, 'radiusx', 0.07); sp(demo_circle, 'radiusy', 0.07)
se(demo_circle, 'centerx', '0.3 * math.sin(absTime.seconds * 1.3)')
se(demo_circle, 'centery', '0.06 * math.sin(absTime.seconds * 2.1)')
sp(demo_circle, ['bgalpha'], 0)
demo_over = mk(overTOP, 'demo_over', 1, 2, '圓疊在噪波上'); wire(demo_over, [demo_circle, demo_noise]); res(demo_over)

src = mk(switchTOP, 'src', 2, 1, '② 選來源：照 Source 選單；那個來源沒畫面（寬度 < 320 或全黑）或「示範」打勾 → 用示範畫面')
if USE_MP:
    wire(src, [mp_fit, cam_fit, demo_over])
    se(src, 'index', "2 if parent().par.Demo.eval() else ((0 if op('mp_video').width >= 320 and op('mp_lvl')[0] > 0.02 else 2) "
                     "if parent().par.Source.eval() == 'mediapipe' else (1 if op('cam_dev').width >= 320 else 2))")
else:
    wire(src, [cam_fit, demo_over])
    se(src, 'index', "1 if (parent().par.Demo.eval() or op('cam_dev').width < 320) else 0")
cam_flip = mk(flipTOP, 'cam_flip', 3, 1, '③ 鏡像：Flip X（像照鏡子）。p5 是在 shader 裡翻 uv，這裡在輸入端翻，效果等價')
wire(cam_flip, [src]); sp(cam_flip, 'flipx', True)
cam = mk(nullTOP, 'cam', 4, 1, '「這一幀」的鏡頭畫面 1280×720（p5 的 uCTex，拿來折射）'); wire(cam, [cam_flip])
cam_small = mk(resolutionTOP, 'cam_small', 4, 0, '縮成 640×360（p5 的 uCam）：模擬只需要這麼細，省 GPU')
wire(cam_small, [cam]); res(cam_small, SW, SH)

# ───────────── 2b. 臉部訊號（第 -1～1 欄，下方） ─────────────
FACE_PY = r'''# face_sig ─ 每幀把 MediaPipe 的 478 個臉部點整理成 9 個好用的數字（給 shader 當 uniform）
#   eyeax/eyeay, eyebx/eyeby = 兩眼（虹膜中心 468、473 號點）在畫面上的位置（0~1，已經鏡像）
#   mouthx/mouthy           = 嘴巴中心（上唇 13 號點和下唇 14 號點的中點）
#   blink  = 閉眼程度 0~1（用「眼睛高 ÷ 眼睛寬」算，跟 p5 原作一樣）
#   mouth  = 張嘴程度 0~1（用「上下唇距離 ÷ 嘴寬」算）
#   active = 有沒有臉（點位 30 幀都沒變，或 478 點擠成一團 → 當作沒有臉）
import math
BLINK_AT = 0.75          # 眼睛比平常小到 75% 以下就算「在眨眼」
ASP = 1280.0 / 720.0     # face_tracking 的 y 被乘過 9/16（為了畫在 16:9 畫面上不變形）→ 這裡乘回 16/9

def onCook(scriptOp):
    scriptOp.clear()
    scriptOp.numSamples = 1
    frame = absTime.frame                  # 用到時間 → 每幀都會重算
    P = scriptOp.parent()
    st = scriptOp.storage
    out = dict(eyeax=0.4, eyeay=0.55, eyebx=0.6, eyeby=0.55, mouthx=0.5, mouthy=0.4, blink=0.0, mouth=0.0, active=0.0)
    pts = op('face_pts')
    usemp = P.par.Source.eval() == 'mediapipe' and not P.par.Demo.eval() and op('src').par.index.eval() == 0
    if usemp and pts is not None and pts.numSamples >= 468 and pts['x'] is not None and pts['y'] is not None:
        X = pts['x'].vals; Y = pts['y'].vals
        key = X[1] + Y[1] * 7.0 + X[152] * 3.0
        still = st.get('still', 0) + 1 if abs(key - st.get('key', -1.0)) < 1e-7 else 0
        st['key'] = key; st['still'] = still
        spread = max(X[:468]) - min(X[:468])
        if still < 30 and spread > 0.03:
            def pt(i):                         # 第 i 點 → 畫面座標：x 鏡像，y 還原寬高比
                return 1.0 - X[i], 0.5 + (Y[i] - 0.5) * ASP
            def dist(i, j):                    # 兩點距離（用像素比例：x 乘寬高比，才是真正的長度）
                (ax, ay), (bx, by) = pt(i), pt(j)
                return math.hypot((ax - bx) * ASP, ay - by)
            n = len(X)
            if n > 473:
                ea, eb = pt(468), pt(473)
            else:
                ea = ((pt(33)[0] + pt(133)[0]) / 2, (pt(33)[1] + pt(133)[1]) / 2)
                eb = ((pt(263)[0] + pt(362)[0]) / 2, (pt(263)[1] + pt(362)[1]) / 2)
            out['eyeax'], out['eyeay'] = ea
            out['eyebx'], out['eyeby'] = eb
            m1, m2 = pt(13), pt(14)
            out['mouthx'] = (m1[0] + m2[0]) / 2; out['mouthy'] = (m1[1] + m2[1]) / 2
            out['active'] = 1.0
            # 眼睛張開比例 EAR = 眼高 / 眼寬（實測：張開約 0.36~0.42，每個人、戴不戴眼鏡都不同）
            ear = (dist(159, 145) / max(dist(33, 133), 1e-6) + dist(386, 374) / max(dist(263, 362), 1e-6)) / 2
            # 自動校正：base = 「平常張眼」的 EAR（慢慢跟著走的平均，只在眼睛張開時更新）
            base = st.get('base', ear)
            if ear > base * 0.85:
                base = base * 0.98 + ear * 0.02
            st['base'] = base
            # 比平常小 25% 以上 = 開始閉眼；小 55% = 完全閉上 → 換算成 0~1
            out['blink'] = min(1.0, max(0.0, (base * BLINK_AT - ear) / (base * 0.30)))
            # 嘴巴張開比例 MAR = 上下唇內緣距離 / 嘴角寬（實測：閉嘴 < 0.04，張大約 0.15）
            mar = dist(13, 14) / max(dist(61, 291), 1e-6)
            out['mouth'] = min(1.0, max(0.0, (mar - 0.04) / 0.08))
            # face_features（數位人專案用的那個）也有算眨眼、張嘴 → 兩種方法取比較大的
            # 實測：blink_l / blink_r 張著眼也有 0.03~0.06 的雜訊 → 不扣掉的話兩眼會一直「滴水」變成兩個凹洞
            #       → 0.15 以下當 0（死區），0.45 以上當 1
            ffc = op('face_ff')
            if ffc is not None and ffc.numChans > 0:
                def f(n_):
                    c = ffc[n_]; return float(c.eval()) if c is not None else 0.0
                ffb = max(f('blink_l'), f('blink_r'))
                out['blink'] = max(out['blink'], min(1.0, max(0.0, (ffb - 0.15) / 0.30)))
                out['mouth'] = max(out['mouth'], f('mouth_open'))
            st['ear'] = ear; st['mar'] = mar
    for k, v in out.items():
        scriptOp.appendChan(k)[0] = v
    scriptOp.appendChan('ear')[0] = st.get('ear', 0.0)
    scriptOp.appendChan('mar')[0] = st.get('mar', 0.0)
    return
'''
face_py = mk(textDAT, 'face_sig_py', 0, 6.2, 'face_sig 的 Python（每一行都有中文註解）'); face_py.text = FACE_PY
if ft is not None:
    face_pts = mk(selectCHOP, 'face_pts', -1, 5, '478 個臉部點（x, y, z；0~1，y 朝上）')
    sp(face_pts, 'chops', 'face_tracking/facePoints')
    face_ff = mk(selectCHOP, 'face_ff', -1, 6, 'face_features 的訊號：blink_l / blink_r / mouth_open / face_active …')
    sp(face_ff, 'chops', 'face_features/features_out' if ff is not None else '')
    lm_x = mk(selectCHOP, 'lm_x', 0, 4.2, ''); sp(lm_x, 'chops', 'face_pts'); sp(lm_x, 'channames', 'x')
    lm_y = mk(selectCHOP, 'lm_y', 0, 4.8, ''); sp(lm_y, 'chops', 'face_pts'); sp(lm_y, 'channames', 'y')
    lm_xy = mk(mergeCHOP, 'lm_xy', 1, 4.5, '只留 x、y（順序固定：先 x 後 y）'); wire(lm_xy, [lm_x, lm_y])
    lm_tex = mk(choptoTOP, 'lm_tex', 2, 4.5, '478 個點 → 一張 478×1 的圖：R = x、G = y（shader 用 texelFetch 讀第 i 個點）')
    sp(lm_tex, 'chop', 'lm_xy'); sm(lm_tex, 'format', ['rgba32float', 'rgba32f']); sm(lm_tex, 'dataformat', ['rg', 'rgba'])
else:
    lm_tex = mk(constantTOP, 'lm_tex', 2, 4.5, '沒有 MediaPipe → 臉部點位用一張空圖代替'); res(lm_tex, 478, 1)
face_sig = mk(scriptCHOP, 'face_sig', 1, 5.8, '臉部訊號：兩眼、嘴巴的位置 + 眨眼 / 張嘴程度 + 有沒有臉')
nodocked(face_sig); sp(face_sig, 'callbacks', 'face_sig_py')
F = "op('face_sig')['%s']"

# ───────────── 3. 上一幀鏡頭 + 波動模擬（第 5～7 欄） ─────────────
cam_prev = mk(feedbackTOP, 'cam_prev', 5, 0, '④ 上一幀鏡頭（p5 的 _rPrev / uCamOld）：Feedback 的輸出 = Target TOP（cam_small）上一幀的樣子')
wire(cam_prev, [cam_small]); sp(cam_prev, 'top', 'cam_small')

wave_init = mk(constantTOP, 'wave_init', 5, 2, '⑤ 平靜水面：灰色 0.5（= 波高 0）。Feedback 的初始值／Reset 時回到這裡')
res(wave_init, SW, SH); sm(wave_init, 'format', ['rgba32float', 'rgba32f'])
for n in ('colorr', 'colorg', 'colorb'): sp(wave_init, n, 0.5)
sp(wave_init, ['alpha', 'colora'], 1)
wave_fb = mk(feedbackTOP, 'wave_fb', 6, 2, '⑥ 上一幀的波高（取代 p5 的兩張 ping-pong buffer）：R = 上一幀、G = 上上幀')
wire(wave_fb, [wave_init]); sp(wave_fb, 'top', 'wave_sim')

SIM = r'''// wave_sim ─ 波動模擬（p5 _RSIM 的 TD 版 + 臉部水滴）
// 輸入 0 = wave_fb（上一次算出來的波高：R = 這一幀 u(t)、G = 上一幀 u(t-1)）
// 輸入 1 = cam_small（這一幀鏡頭）   輸入 2 = cam_prev（上一幀鏡頭）
// 波高編碼：存的是 u*0.5+0.5，所以 0.5 = 平靜水面（照 p5 原本的寫法；格式改成 32-bit float，不會有 8-bit 量化誤差）
uniform vec4 uSim;          // x = Damping 阻尼, y = Motionth 動作門檻, z = Motiongain 動作注入量, w = 時間（秒）
uniform vec4 uEyes;         // 兩眼位置 (ax, ay, bx, by)，0~1
uniform vec4 uMouth;        // xy = 嘴巴位置, z = 眨眼水滴強度, w = 張嘴噴泉強度（沒有臉時都是 0）
out vec4 fragColor;

float h(vec2 uv) { return texture(sTD2DInputs[0], uv).r * 2.0 - 1.0; }   // 解碼：0~1 → -1~1

// 一滴水：以 c 為中心、半徑 r 的高斯山丘（乘上寬高比，才是圓的不是橢圓）
float drop(vec2 uv, vec2 c, float r) {
    vec2 d = (uv - c) * vec2(uTD2DInfos[0].res.z / uTD2DInfos[0].res.w, 1.0);
    return exp(-dot(d, d) / (r * r));
}

void main() {
    vec2 uv = vUV.st;
    vec2 px = uTD2DInfos[0].res.xy;          // = (1/寬, 1/高)：往旁邊走一個像素要加多少 uv（p5 的 uPx）
    float wL = h(uv + vec2(-px.x, 0.0));
    float wR = h(uv + vec2( px.x, 0.0));
    float wU = h(uv + vec2(0.0, -px.y));
    float wD = h(uv + vec2(0.0,  px.y));
    float wC = texture(sTD2DInputs[0], uv).g * 2.0 - 1.0;   // 上上幀的「自己」u(t-1)

    // 離散波動方程： u(t+1) = (左+右+上+下)/2 − u(t-1)
    //  = 2u(t) − u(t-1) + ½·(左+右+上+下 − 4u(t))   ← 中間那項就是離散拉普拉斯，2u(t) 剛好被消掉
    float nxt = (wL + wR + wU + wD) * 0.5 - wC;
    nxt *= uSim.x;                              // 阻尼：每幀能量打個折，波才會慢慢停

    // 動作注入：這一幀和上一幀的鏡頭顏色差多少（RGB 空間的距離）
    vec3 c0 = texture(sTD2DInputs[1], uv).rgb;
    vec3 c1 = texture(sTD2DInputs[2], uv).rgb;
    float mot = length(c0 - c1);
    if (mot > uSim.y) nxt += mot * uSim.z;      // 有人動 → 在那裡把水面「往上推」

    // 臉部水滴（TD 版新增）：眨眼 → 兩眼各往下壓一滴；張嘴 → 嘴巴上下振動 = 一直冒出同心圓（像噴泉）
    nxt -= uMouth.z * (drop(uv, uEyes.xy, 0.02) + drop(uv, uEyes.zw, 0.02));
    nxt += uMouth.w * sin(uSim.w * 18.0) * drop(uv, uMouth.xy, 0.016);   // 半徑小、頻率高 → 圈圈細、斜率大，折射才看得清楚

    nxt = clamp(nxt, -1.0, 1.0);
    // R = 新的 u(t+1)，G = 把現在的 u(t) 往後挪一格（下一幀它就變成「上上幀」）
    fragColor = TDOutputSwizzle(vec4(nxt * 0.5 + 0.5, texture(sTD2DInputs[0], uv).r, 0.0, 1.0));
}
'''
RND = r'''// wave_render ─ 色差折射 + 高光（p5 _RRND 的 TD 版）
// 輸入 0 = cam（1280×720，已經鏡像過，所以這裡不再翻 uv）   輸入 1 = wave_sim（波高 640×360，R 通道，0.5 = 平靜）
uniform vec4 uRnd;          // x = Refract 折射, y = Specpow 高光銳利度, z = Specamt 高光亮度, w = Flipy
out vec4 fragColor;

float h(vec2 uv) { return texture(sTD2DInputs[1], uv).r; }

void main() {
    vec2 uv = vUV.st;
    vec2 px = uTD2DInfos[1].res.xy;             // 用「波高圖」的像素大小算斜率
    // 梯度（中央差分）：水面往右／往上有多斜。×2 是把 0.5 編碼還原成真正的波高差
    float gx = (h(uv + vec2(px.x, 0.0)) - h(uv - vec2(px.x, 0.0))) * 2.0;
    float gy = (h(uv + vec2(0.0, px.y)) - h(uv - vec2(0.0, px.y))) * 2.0;
    if (uRnd.w > 0.5) gy = -gy;                 // Flipy：p5 和 TD 的 uv 原點上下相反，方向不對就打勾

    // 折射：沿著斜率把取樣點推開；R/G/B 推的距離不同（1.12 / 1.0 / 0.88）→ 邊緣出現彩色色差
    vec2 o = vec2(-gx, gy) * uRnd.x;
    float r = texture(sTD2DInputs[0], uv + o * 1.12).r;
    float g = texture(sTD2DInputs[0], uv + o       ).g;
    float b = texture(sTD2DInputs[0], uv + o * 0.88).b;

    // 高光（Phong）：水面法向量 N 和光源方向 L 越對齊越亮，再 pow 讓亮點變小變銳利
    // p5 原版是 N = (-gx, -gy, 1)；這裡鏡像搬到輸入端，x 方向的梯度剛好變號，所以寫成 (gx, -gy, 1)
    vec3 N = normalize(vec3(gx, -gy, 1.0));
    // 光源：p5 的 (0.7, 0.7, 1) 是在「y 往下」的座標；TD 的 y 往上，所以 y 取負號，亮點才會落在同一側
    vec3 L = normalize(vec3(0.7, -0.7, 1.0));
    if (uRnd.w > 0.5) L.y = -L.y;
    float s = pow(max(dot(N, L), 0.0), uRnd.y) * uRnd.z;
    fragColor = TDOutputSwizzle(vec4(vec3(r, g, b) + s, 1.0));
}
'''
OVL = r'''// face_overlay ─ 臉部輪廓線（p5 camerafx.js drawFaceContour 的 TD 版）
// 輸入 0 = 波紋畫面   輸入 1 = lm_tex（478×1：R = x、G = y，0~1，未鏡像）
// 做法：每個像素算「到每一段線的最短距離」，距離 < 線寬就上色（GPU 每個像素平行算，約 100 段線）
uniform vec4 uOv;           // x = 輪廓線亮度（沒有臉 = 0）, y = 眨眼程度（眼睛線會變亮）
out vec4 fragColor;

const int OVAL[37]  = int[37](10,338,297,332,284,251,389,356,454,323,361,288,397,365,379,378,400,377,
                              152,148,176,149,150,136,172,58,132,93,234,127,162,21,54,103,67,109,10);
const int LIPO[21]  = int[21](61,185,40,39,37,0,267,269,270,409,291,375,321,405,314,17,84,181,91,146,61);
const int LIPI[21]  = int[21](78,191,80,81,82,13,312,311,310,415,308,324,318,402,317,14,87,178,88,95,78);
const int EYEL[7]   = int[7](33,160,158,133,153,144,33);
const int EYER[7]   = int[7](263,387,385,362,380,373,263);

vec2 res() { return uTDOutputInfo.res.zw; }
vec2 lm(int i) {                                     // 第 i 個點 → 畫面像素座標（x 鏡像）
    vec2 q = texelFetch(sTD2DInputs[1], ivec2(i, 0), 0).rg;
    q.y = 0.5 + (q.y - 0.5) * (res().x / res().y);   // face_tracking 的 y 被乘過 9/16 → 乘回 16/9
    return vec2(1.0 - q.x, q.y) * res();
}
float seg(vec2 p, vec2 a, vec2 b) {                  // 點 p 到線段 ab 的距離（向量投影，clamp 在 0~1）
    vec2 pa = p - a, ba = b - a;
    float t = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
    return length(pa - ba * t);
}
float ink(float d, float w) { return 1.0 - smoothstep(w * 0.5, w * 0.5 + 1.2, d); }

void main() {
    vec4 base = texture(sTD2DInputs[0], vUV.st);
    if (uOv.x <= 0.001) { fragColor = TDOutputSwizzle(base); return; }
    vec2 p = vUV.st * res();
    float dO = 1e9, dLo = 1e9, dLi = 1e9, dE = 1e9;
    for (int i = 0; i < 36; i++) dO  = min(dO,  seg(p, lm(OVAL[i]), lm(OVAL[i + 1])));
    for (int i = 0; i < 20; i++) dLo = min(dLo, seg(p, lm(LIPO[i]), lm(LIPO[i + 1])));
    for (int i = 0; i < 20; i++) dLi = min(dLi, seg(p, lm(LIPI[i]), lm(LIPI[i + 1])));
    for (int i = 0; i < 6;  i++) dE  = min(dE,  min(seg(p, lm(EYEL[i]), lm(EYEL[i + 1])),
                                                    seg(p, lm(EYER[i]), lm(EYER[i + 1]))));
    vec3 c = base.rgb;
    // 顏色、粗細、透明度照抄 p5：teal 外框 / rose 外唇 / 淡粉內唇 / sky blue 眼睛
    c = mix(c, vec3(20, 184, 166) / 255.0, ink(dO,  3.0) * 180.0 / 255.0 * uOv.x);
    c = mix(c, vec3(244, 63, 94)  / 255.0, ink(dLo, 2.5) * 200.0 / 255.0 * uOv.x);
    c = mix(c, vec3(253, 164, 175) / 255.0, ink(dLi, 2.0) * 160.0 / 255.0 * uOv.x);
    c = mix(c, mix(vec3(56, 189, 248) / 255.0, vec3(1.0), uOv.y), ink(dE, 2.5 + 2.0 * uOv.y) * 200.0 / 255.0 * uOv.x);
    fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
'''
sim_dat = mk(textDAT, 'wave_sim_glsl', 7, 3.4, '波動模擬 shader（點進去看，每一行都有中文註解）'); sim_dat.text = SIM
rnd_dat = mk(textDAT, 'wave_render_glsl', 8, 3.4, '折射＋色差＋高光 shader'); rnd_dat.text = RND
ovl_dat = mk(textDAT, 'face_overlay_glsl', 10, 3.4, '臉部輪廓線 shader'); ovl_dat.text = OVL

wave_sim = glsl('wave_sim', 7, 2, sim_dat, [wave_fb, cam_small, cam_prev],
                '⑦ 波動模擬（GLSL）：離散波動方程 + 阻尼 + 動作注入 + 臉部水滴。32-bit float', SW, SH, ['rgba32float', 'rgba32f'])
uni(wave_sim, 0, 'uSim', [P + 'Damping', P + 'Motionth', P + 'Motiongain', 'absTime.seconds'])
uni(wave_sim, 1, 'uEyes', [F % 'eyeax', F % 'eyeay', F % 'eyebx', F % 'eyeby'])
uni(wave_sim, 2, 'uMouth', [F % 'mouthx', F % 'mouthy',
                            "%s * %s * %sBlinkgain * %sFaceon" % (F % 'blink', F % 'active', P, P),
                            "%s * %s * %sMouthgain * %sFaceon" % (F % 'mouth', F % 'active', P, P)])

# ───────────── 4. 渲染 + 輸出（第 8～12 欄） ─────────────
wave_render = glsl('wave_render', 8, 1, rnd_dat, [cam, wave_sim], '⑧ 渲染（GLSL）：用波的斜率當折射位移，RGB 各推不同距離 + 高光')
uni(wave_render, 0, 'uRnd', [P + 'Refract', P + 'Specpow', P + 'Specamt', P + 'Flipy'])
bypass = mk(switchTOP, 'bypass', 9, 1, '⑨ Bypass 打勾 → 只顯示鏡像畫面（= p5 的 W 鍵）'); wire(bypass, [wave_render, cam])
se(bypass, 'index', '1 if ' + P + 'Bypass.eval() else 0')
face_overlay = glsl('face_overlay', 10, 1, ovl_dat, [bypass, lm_tex], '⑩ 疊臉部輪廓線（p5 drawFaceContour）：外框 / 嘴唇 / 眼睛')
uni(face_overlay, 0, 'uOv', ['%sOverlay * %s' % (P, F % 'active'), F % 'blink', '0', '0'])
final = mk(nullTOP, 'final', 11, 1, '最終畫面 1280×720'); wire(final, [face_overlay])
out1 = mk(outTOP, 'out1', 12, 1); wire(out1, [final])
try: final.viewer = True
except Exception: pass
sp(root, 'top', './final')     # COMP 本身的預覽圖 = final（在上一層就看得到畫面）

# Reset 按鈕：pulse wave_fb 的 reset → Feedback 回到輸入（灰色 0.5 = 平靜水面）
pe = mk(parameterexecuteDAT, 'reset_exec', 11, 3.4, 'Ripple 頁的 Reset 按鈕 → 讓 wave_fb 重來')
pe.text = ('# 按下 Reset：wave_fb 這一幀改輸出它的輸入（wave_init 灰色 0.5），等於把水面抹平\n'
           'def onPulse(par):\n'
           "\tif par.name == 'Reset':\n"
           "\t\tfb = par.owner.op('wave_fb')\n"
           '\t\tif fb is not None:\n'
           '\t\t\tfb.par.resetpulse.pulse()\n'
           '\treturn\n')
sp(pe, 'op', root.path); sp(pe, 'pars', 'Reset'); sp(pe, 'onpulse', True); sp(pe, 'valuechange', False)

if not globals().get('RP_NO_KEEPALIVE'):
    ka = mk(executeDAT, 'keepalive', 12, 3.4, '每幀拉一次 final：沒有開預覽時水波也會繼續模擬')
    ka.text = ("# TD 只計算「有人要看」的節點；Feedback 迴圈一停，水波就凍住。這裡每幀主動要一次 final。\n"
               "def onFrameStart(frame):\n\top('%s/final').cook()\n\treturn\n" % root.path)
    sp(ka, 'framestart', True)

# ───────────── 5. 上一層（/project1）：一打開就看得到畫面 ─────────────
if USE_MP and TOP_PARENT is not None and root.path != '/project1' and not globals().get('RP_NO_TOPLEVEL'):
    W0 = TOP_PARENT
    try:
        rv = W0.create(selectTOP, 'ripple_view')
        rv.tags.add(TAG + '_top'); sp(rv, 'top', root.path + '/final')
        rv.nodeX, rv.nodeY = root.nodeX + 260, root.nodeY - 250
        rv.nodeWidth, rv.nodeHeight = 640, 400
        rv.viewer = True
        rv.comment = '模糊波紋的畫面（= ripple/final）'
        ro = W0.create(outTOP, 'out1') if W0.op('out1') is None else W0.op('out1')
        if TAG + '_top' not in ro.tags and ro.inputs: pass
        else:
            ro.tags.add(TAG + '_top'); ro.inputConnectors[0].connect(rv)
            ro.nodeX, ro.nodeY = rv.nodeX + 700, rv.nodeY + 150
        op_ = W0.create(executeDAT, 'open_ripple')
        op_.tags.add(TAG + '_top')
        op_.nodeX, op_.nodeY = root.nodeX, root.nodeY - 250
        op_.text = ("# 開檔 2 秒後，自動把網路編輯器帶進 ripple 裡面（找不到網路編輯器就算了）\n"
                    "def _go():\n"
                    "\tfor p in ui.panes:\n"
                    "\t\tif p.type == PaneType.NETWORKEDITOR:\n"
                    "\t\t\tp.owner = op('%s'); p.home(); break\n"
                    "def onStart():\n"
                    "\trun('args[0]()', _go, delayFrames=120)\n"
                    "\treturn\n" % root.path)
        sp(op_, 'start', True)
        a = note('ripple_howto', root.nodeX / 200.0, -root.nodeY / 170.0 + 3.2, 1300, 240, '模糊波紋 Ripple ─ 先看這裡',
                 '右邊 ripple_view 就是畫面（第一次開要等 MediaPipe 載入約 10～20 秒，鏡頭才會出現）。\n'
                 '雙擊 ripple（或選它按 i）進去看整個網路；按 u 回到這一層。\n'
                 '調參數：點 ripple 一下 → 右邊參數視窗「Ripple」頁。眨眼 → 兩眼掉水滴；張嘴 → 嘴巴冒出一圈圈波。\n'
                 '看不到鏡頭？→ 開 OBS、按「啟動虛擬攝影機」→ 點 ripple/MediaPipe → Webcam 選 OBS Virtual Camera → 按 Reset（跟數位人專案一樣）。',
                 (0.35, 0.25, 0.05), where=W0)
        if a is not None:
            a.tags.add(TAG + '_top')
    except Exception as e:
        WARN.append('上一層預覽建立失敗（%s）' % e)

# ───────────── 6. 教學註解 ─────────────
note('README', -1.8, -1.6, 2900, 260, '模糊波紋 Ripple（p5 ripple.js + 臉部輪廓 → TouchDesigner）',
     '【做什麼】人一動，水面就起波紋；眨眼 → 兩眼各掉一滴水；張嘴 → 嘴巴像噴泉冒出同心圓。畫面透過波紋折射、邊緣有彩色色差、波峰有高光，最上面疊 p5 同款臉部輪廓線。\n'
     '【怎麼調】按 u 回上一層 → 點 ripple 本身 → 右邊參數視窗「Ripple」頁。MediaPipe 沒畫面時會自動換成示範畫面（左右移動的白圓）。\n'
     '【資料流】MediaPipe → cam → cam_prev（上一幀）→ wave_sim（解方程）⇄ wave_fb（記住上一幀的水面）→ wave_render（折射＋色差＋高光）→ face_overlay（輪廓線）→ final\n'
     '          MediaPipe → face_tracking → face_sig（眼睛、嘴巴的位置和開合）→ 當成 uniform 送進 wave_sim、face_overlay',
     (0.1, 0.3, 0.35))
note('note_1_input', -1.8, 7.6, 1500, 360, '① 輸入、上一幀、臉部訊號',
     '【原理】要知道「哪裡在動」，就把這一幀和上一幀相減。Feedback TOP 的輸出 = 它的 Target TOP 在「上一幀」的樣子，\n'
     '  所以 cam_prev（Target = cam_small）就是 p5 的 _rPrev。MediaPipe = p5 的 ml5 FaceMesh：同一個 Google 模型，478 個點。\n'
     '  face_sig 從 478 點挑出眼睛（468、473 號虹膜中心）和嘴巴（13、14 號）的位置，再用「眼高÷眼寬」「唇距÷嘴寬」算眨眼和張嘴（跟 p5 原作一樣，比例不受遠近影響）。\n'
     '【看】點 face_sig：ear = 眼高÷眼寬（閉眼變小）、mar = 唇距÷嘴寬（張嘴變大）；blink、mouth 是換算成 0~1 的結果；沒有臉 active = 0。\n'
     '【練習 1】Ripple 頁把「示範模式」打勾、再取消，看 src 的 index 怎麼變（中鍵點 src 看資訊）。\n'
     '【練習 2】在 face_sig_py 裡把 BLINK_AT = 0.75（眨眼門檻）改成 0.85：輕輕瞇眼就會掉水滴。',
     (0.2, 0.3, 0.5))
note('note_2_wave', 4.9, 7.6, 900, 600, '② 波動方程（wave_sim ⇄ wave_fb）',
     '【原理】每個像素存一個波高 u。下一幀 = (左+右+上+下)×0.5 − 上上幀，再 × 阻尼 0.955。\n'
     '  拆開看：u(t+1) = 2u(t) − u(t−1) + ½·Δu，Δu = 左+右+上+下−4u 是「離散拉普拉斯」\n'
     '  （≈ 二階導數 ∂²u/∂x²+∂²u/∂y²），這就是波動方程 u_tt = c²·Δu 的有限差分版。\n'
     '【線性代數】把 640×360 個波高排成一個長向量 u（23 萬維），「左+右+上+下」就是一個稀疏矩陣 A 乘 u：\n'
     '  每一列只有 4 個 0.5。整個一步 = [u(t+1); u(t)] = [[dA, −dI],[I, 0]]·[u(t); u(t−1)]。\n'
     '  R、G 兩個通道剛好存這個「狀態向量」的兩半；GPU 每個像素平行算一列 → 每幀做一次矩陣乘向量。\n'
     '  阻尼 d < 1 讓矩陣的特徵值縮到單位圓內 → 波會慢慢消失（d = 1 就永遠不停）。\n'
     '  臉部水滴 = 在 u 上加一個高斯山丘 exp(−|x−c|²/r²)；張嘴時乘上 sin(18t) → 一直上下振動 = 波源。\n'
     '【看】點 wave_sim 預覽：灰 = 平靜、亮 = 波峰、暗 = 波谷。\n'
     '【練習 3】Damping 改成 0.99：波傳得更遠、更久才停，畫面會「越來越晃」。\n'
     '【練習 4】Motionth 改成 0.05：連鏡頭雜訊、光線閃爍都算「動作」→ 整面一直冒小波。\n'
     '【練習 5】把 Motiongain 調成 0，只剩臉在造浪：眨眼、張嘴試試看。按 Reset 抹平水面。',
     (0.15, 0.35, 0.2))
note('note_3_render', 7.9, 7.6, 1000, 520, '③ 折射、色差、高光、輪廓線',
     '【原理】水面傾斜的地方光會轉彎（折射）：用波高的梯度 (gx, gy) 當位移，到 cam 上「偏一點」的位置拿顏色。\n'
     '  紅綠藍三種光折射率不同 → R 推 1.12 倍、G 1.0、B 0.88 → 邊緣分出彩色鑲邊（色差）。\n'
     '  高光：法向量 N = normalize(gx, −gy, 1)，光源 L = (0.7, −0.7, 1)（p5 寫 (0.7,0.7,1)，y 軸方向相反），亮度 = max(N·L, 0)^28 × 0.35。\n'
     '  N·L 是內積 = 兩個單位向量夾角的 cos；28 次方把「接近 1」的地方以外全壓到 0 → 小小的亮點。\n'
     '  輪廓線：每個像素算到每段線的最短距離（向量投影），距離小於線寬就上色。點位清單照抄 p5 camerafx.js。\n'
     '【看】final：臉的外框（青綠）、嘴唇（玫瑰紅）、眼睛（天藍，眨眼時變白變粗）。\n'
     '【練習 6】Refract 改成 0.4：位移變大，畫面像透過很厚的玻璃，色差也更明顯。\n'
     '【練習 7】Specpow 改 4、Specamt 改 1：高光變成大片的亮霧；改回 128 → 只剩針尖般的亮點。\n'
     '【練習 8】波紋往上下的方向跟你的動作相反？Flipy 打勾。Overlay 改 0 = 不畫輪廓線。',
     (0.4, 0.25, 0.1))

# ───────────── 7. 150 幀後自我檢查：截圖 + log ─────────────
def _finish():
    report = {'root': root.path, 'warnings_build': WARN, 'nodes': {}}
    for c in root.children:
        if TAG not in c.tags or c.OPType == 'annotateCOMP': continue
        info = {'type': c.OPType}
        try:
            e = c.errors(recurse=False); w = c.warnings(recurse=False)
            if e: info['errors'] = e[:300]
            if w: info['warnings'] = w[:300]
        except Exception: pass
        try:
            if c.isTOP: info['res'] = [c.width, c.height]
        except Exception: pass
        report['nodes'][c.name] = info
    try:
        report['src_index'] = int(src.par.index.eval())
        report['demo'] = bool(root.par.Demo.eval())
        report['source'] = root.par.Source.eval()
        report['face_sig'] = {ch.name: round(float(ch.eval()), 3) for ch in face_sig.chans()}
    except Exception as ex:
        report['face_err'] = str(ex)
    # 數字證據：水面有沒有在動（wave_sim R 通道偏離 0.5 多少）、final 和 cam 差多少（折射＋色差）
    try:
        import numpy as np
        wv = wave_sim.numpyArray()[:, :, 0]
        report['wave_absmax'] = round(float(np.abs(wv - 0.5).max()), 4)
        report['wave_std'] = round(float(wv.std()), 5)
        report['wave_active_frac'] = round(float((np.abs(wv - 0.5) > 0.01).mean()), 4)
        fa = final.numpyArray()[:, :, :3]; ca = cam.numpyArray()[:, :, :3]
        report['final_vs_cam_meandiff'] = round(float(np.abs(fa - ca).mean()), 5)
        rb = np.abs(fa[:, :, 0] - fa[:, :, 2]) - np.abs(ca[:, :, 0] - ca[:, :, 2])
        report['fringe_frac'] = round(float((rb > 0.05).mean()), 4)   # 原本沒色差、現在 R/B 分開的像素比例
    except Exception as ex:
        report['stats_error'] = str(ex)
    try:
        final.save(SHOT_PATH); report['shot'] = SHOT_PATH
    except Exception as ex2:
        report['shot_error'] = str(ex2)
    with open(LOG_PATH, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print('[ripple] 自我檢查完成 → %s' % LOG_PATH)

if not globals().get('RP_NO_FINISH'):
    run('args[0]()', _finish, delayFrames=globals().get('RP_FINISH_FRAMES', 150))

print('[ripple] 完成（%s，%s），警告 %d 則' % (root.path, 'MediaPipe' if mp is not None else '攝影機', len(WARN)))
for w_ in WARN: print('   -', w_)

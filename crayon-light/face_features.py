# -*- coding: utf-8 -*-
"""
face_features.py —— crayon_v2 的「五官」層（眉毛、眼睛＋瞳孔、鼻子、嘴唇＋張嘴嘴內、臉框）

用 MediaPipe 臉部 478 點，在 GPU 上生成五官筆觸，跟原本的蠟筆筆觸用同一支 stroke_vert / stroke_frag 畫
（一樣的毛邊、壓力、紙紋），每個 boil 格（Boilhold）才換一次抖動 → 跟整張畫一起 line boil。
不用 Python 逐像素：Python 只在建置時跑一次，之後全部是 CHOP 表達式 + GLSL。

資料流：
  Facepoints（CHOP：x, y(向上), z；478 樣本）→ feat_x / feat_y → feat_xy → feat_raw（CHOP to TOP 478x1）
   → feat_hold（feat_pts.glsl：換成蠟筆畫面座標 + 每個 boil 格才換新點，沒臉時保留最後一組）
   → st_feat0 / st_feat1（feat_strokes.glsl：每像素一筆）→ geo_feat + mat_feat → r_feat
   → feat_comp（feat_comp.glsl：壓暗後蠟疊色蓋到 composite 上）→ null_out
  有沒有臉：feat_max（x 的最大值）→ feat_on → feat_lag（Featurefade 秒淡入淡出）

用法（兩種都可以重跑）：
  * build_crayon.py 最後會自動呼叫 add_face(c)。
  * 已經存在的 crayon_v2：exec 這個檔，再呼叫 add_face(op('/project1/crayon_v2'), facepoints='/project1/shared_face_pts')
    
"""
import os

FF_DIR = globals().get('CRAYON_V2_DIR', project.folder).replace('\\', '/').rstrip('/')
FF_GLSL = FF_DIR + '/glsl'

FACE_PARAMS = [
    # 名字, 標籤, 種類, 預設, 最小, 最大
    ('Featureon', '畫五官 Featureon', 't', True, None, None),
    ('Facepoints', '臉部點 CHOP（x,y,z 478 點）Facepoints', 'chop', '', None, None),
    ('Featureymode', 'y 格式 Featureymode', 'm', 'clean', ['clean', 'facepoints'], None),
    ('Featureratio', 'facePoints 的 ratio（h/w）Featureratio', 'f', 0.5625, 0.3, 1.5),
    ('Featureflipx', '左右翻 Featureflipx', 't', False, None, None),
    ('Featurewidth', '五官線粗細 Featurewidth', 'f', 0.0075, 0.001, 0.03),
    ('Featuredark', '五官顏色加深 Featuredark', 'f', 0.45, 0, 1),
    ('Featureopacity', '五官透明度 Featureopacity', 'f', 1.0, 0, 1),
    ('Featurepasses', '五官重描幾次 Featurepasses', 'i', 2, 1, 3),
    ('Featurejitter', '五官抖動 Featurejitter', 'f', 0.035, 0, 0.15),
    ('Featureovershoot', '線頭超出 Featureovershoot', 'f', 0.15, 0, 0.6),
    ('Featurepupil', '瞳孔大小 Featurepupil', 'f', 1.0, 0, 2),
    ('Featuremouth', '張嘴嘴內塗暗 Featuremouth', 'f', 1.0, 0, 1),
    ('Featurebrow', '眉毛 Featurebrow', 'f', 1.0, 0, 1),
    ('Featurenose', '鼻子 Featurenose', 'f', 1.0, 0, 1),
    ('Featurelips', '嘴唇 Featurelips', 'f', 1.0, 0, 1),
    ('Featureoval', '臉框 Featureoval', 'f', 0.6, 0, 1),
    ('Featurefade', '沒臉時淡出秒數 Featurefade', 'f', 0.4, 0, 3),
    ('Featureoffx', '五官位置微調 x Featureoffx', 'f', 0.0, -0.1, 0.1),
    ('Featureoffy', '五官位置微調 y Featureoffy', 'f', 0.0, -0.1, 0.1),
]
FACE_MENU_LABELS = {'Featureymode': ['乾淨（y 向上 0~1，rename1 / shared_face_pts）', 'facePoints（含 ratio 縮放）']}
FEAT_OPS = ['glsl_feat_pts', 'glsl_feat_strokes', 'glsl_feat_comp', 'feat_none', 'feat_src', 'feat_x', 'feat_y',
            'feat_xy', 'feat_raw', 'feat_max', 'feat_on', 'feat_lag', 'fb_feat', 'feat_hold', 'st_feat0', 'st_feat1',
            'mat_feat', 'geo_feat', 'r_feat', 'feat_comp', 'feat_README']
FF_LOG = []


def _flog(kind, msg):
    FF_LOG.append('[%s] %s' % (kind, msg))
    print('[crayon_face]', '[%s] %s' % (kind, msg))


def _fset(o, **kw):
    for k, v in kw.items():
        p = getattr(o.par, k, None)
        if p is None:
            _flog('WARN', '%s 沒有參數 %s' % (o.path, k))
            continue
        try:
            p.val = v
        except Exception as e:
            _flog('WARN', '%s.%s = %r 失敗：%s' % (o.path, k, v, e))


def _fexpr(o, **kw):
    for k, v in kw.items():
        p = getattr(o.par, k, None)
        if p is None:
            _flog('WARN', '%s 沒有參數 %s' % (o.path, k))
            continue
        p.expr = v
        p.mode = ParMode.EXPRESSION


def _funi(o, vecs):
    o.seq.vec.numBlocks = len(vecs)
    for i, (name, vals) in enumerate(vecs):
        setattr(o.par, 'vec%dname' % i, name)
        for comp, v in zip('xyzw', vals):
            p = getattr(o.par, 'vec%dvalue%s' % (i, comp))
            if isinstance(v, str):
                p.expr = v
                p.mode = ParMode.EXPRESSION
            else:
                p.mode = ParMode.CONSTANT
                p.val = v


def _fkill_docked(o):
    for d in list(getattr(o, 'docked', [])):
        try:
            d.destroy()
        except Exception:
            pass


def _fplace(o, col, row):
    o.nodeX, o.nodeY = col * 200, -row * 140


def _fdat(c, name, fname, col, row):
    d = c.create(textDAT, name)
    path = FF_GLSL + '/' + fname
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    _fset(d, file=path, syncfile=True)
    try:
        d.par.loadonstartpulse.pulse()
    except Exception:
        pass
    if not d.text.strip():
        d.text = open(path, encoding='utf-8').read()
    _fplace(d, col, row)
    return d


def _fglsl(c, name, dat, inputs, col, row, res, fmt='rgba32float', vecs=None, filt='nearest'):
    g = c.create(glslmultiTOP, name)
    _fkill_docked(g)
    _fset(g, pixeldat=dat.name, premultrgbbyalpha=False, format=fmt, inputextenduv='hold', inputfiltertype=filt)
    for i in inputs:
        i.outputConnectors[0].connect(g)
    _fset(g, outputresolution='custom')
    w, h = res
    (_fexpr if isinstance(w, str) else _fset)(g, resolutionw=w)
    (_fexpr if isinstance(h, str) else _fset)(g, resolutionh=h)
    if vecs:
        _funi(g, vecs)
    _fplace(g, col, row)
    return g


def _face_params(c, keep, facepoints):
    for pg in c.customPages:
        if pg.name == 'Face':
            pg.destroy()
    pg = c.appendCustomPage('Face')
    for name, label, kind, dflt, lo, hi in FACE_PARAMS:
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
            p.menuLabels = FACE_MENU_LABELS.get(name, lo)
            p.default = dflt
        elif kind == 'chop':
            p = pg.appendCHOP(name, label=label)[0]
            p.val = facepoints if facepoints is not None else (keep.get(name) or dflt)
            continue
        p.val = keep.get(name, dflt)


def remove_face(c):
    """把五官層拿掉（null_out 接回 composite）"""
    keep = {}
    for p in c.customPars:
        if p.page.name == 'Face' and not p.isPulse:
            keep[p.name] = p.eval() if not p.isOP else (p.val or '')
    for n in FEAT_OPS:
        o = c.op(n)
        if o is not None:
            o.destroy()
    no, comp = c.op('null_out'), c.op('composite')
    if no is not None and comp is not None:
        no.inputConnectors[0].disconnect()
        comp.outputConnectors[0].connect(no.inputConnectors[0])
    return keep


def add_face(c, facepoints=None, keep=None):
    """在 crayon_v2（c）裡加五官層。可以重跑：會先拿掉舊的、保留 Face 分頁調過的值。
    facepoints：臉部點 CHOP 的路徑（None = 保留舊值 / 空白）。"""
    del FF_LOG[:]
    k0 = remove_face(c)
    k0.update(keep or {})
    _face_params(c, k0, facepoints)
    PP = 'parent().par.'
    NEW = "op('boil')['new']"
    BOIL = "op('boil')['boil']"
    OUT_W, OUT_H = PP + 'Outputw', PP + 'Outputh'
    X0, Y0 = 8, 6.5     # 網路位置（composite 下方）

    dp = _fdat(c, 'glsl_feat_pts', 'feat_pts.glsl', X0 - 2, Y0 + 2)
    ds = _fdat(c, 'glsl_feat_strokes', 'feat_strokes.glsl', X0 - 1, Y0 + 2)
    dc = _fdat(c, 'glsl_feat_comp', 'feat_comp.glsl', X0, Y0 + 2)

    # ---- 臉部點 CHOP → 478x1 貼圖（r = x，g = y）----
    none = c.create(constantCHOP, 'feat_none')
    none.seq.const.numBlocks = 2
    _fset(none, const0name='x', const1name='y', const0value=0, const1value=0)
    _fplace(none, X0 - 3, Y0)
    src = c.create(selectCHOP, 'feat_src')
    _fexpr(src, chops="(parent().par.Facepoints.eval() or op('feat_none')) if parent().par.Featureon else op('feat_none')")
    _fplace(src, X0 - 2, Y0)
    fx = c.create(selectCHOP, 'feat_x'); src.outputConnectors[0].connect(fx); _fset(fx, channames='x'); _fplace(fx, X0 - 1, Y0 - 0.5)
    fy = c.create(selectCHOP, 'feat_y'); src.outputConnectors[0].connect(fy); _fset(fy, channames='y'); _fplace(fy, X0 - 1, Y0 + 0.5)
    xy = c.create(mergeCHOP, 'feat_xy')
    fx.outputConnectors[0].connect(xy); fy.outputConnectors[0].connect(xy)
    _fplace(xy, X0, Y0)
    raw = c.create(choptoTOP, 'feat_raw')
    _fset(raw, chop=xy.name, format='rgba32float')
    for k, v in (('dataformat', 'rg'),):
        if getattr(raw.par, k, None) is not None:
            try:
                raw.par[k] = v
            except Exception as e:
                _flog('WARN', 'feat_raw.%s=%s 失敗 %s' % (k, v, e))
    _fplace(raw, X0 + 1, Y0)

    # ---- 有沒有臉 → 淡入淡出 ----
    mx = c.create(analyzeCHOP, 'feat_max')
    fx.outputConnectors[0].connect(mx)
    _fset(mx, function='maximum')
    _fplace(mx, X0, Y0 + 1)
    on = c.create(constantCHOP, 'feat_on')
    _fset(on, const0name='on')
    _fexpr(on, const0value="1 if (parent().par.Featureon and op('feat_max').numChans and abs(op('feat_max')[0].eval()) > 0.0001) else 0")
    _fplace(on, X0 + 1, Y0 + 1)
    lag = c.create(lagCHOP, 'feat_lag')
    on.outputConnectors[0].connect(lag)
    _fexpr(lag, lag1=PP + 'Featurefade * 0.5', lag2=PP + 'Featurefade')
    _fplace(lag, X0 + 2, Y0 + 1)

    # ---- sample & hold + 座標轉換 ----
    fb = c.create(feedbackTOP, 'fb_feat')
    raw.outputConnectors[0].connect(fb)
    _fplace(fb, X0 + 2, Y0 - 0.6)
    hold = _fglsl(c, 'feat_hold', dp, [raw, fb], X0 + 3, Y0, (478, 1), vecs=[
        ('uP', ["parent().par.Featureymode.menuIndex", PP + 'Featureratio', "1 if parent().par.Featureflipx else 0", BOIL]),
        ('uFit', ["op('cam_sel').width / max(1, op('cam_sel').height)",
                  "op('cam_fit').width / max(1, op('cam_fit').height)" if c.op('cam_fit') is not None else '16 / 9',
                  PP + 'Featureoffx', PP + 'Featureoffy']),
        # uT：absTime.frame → 讓 feat_hold 每格都 cook（臉部點沒變時也要在 boil 換格時換新點）
        ('uT', ['absTime.frame', 0, 0, 0])])
    _fset(fb, top=hold.name)

    # ---- 五官筆觸資料（每像素一筆，32x16 = 512 筆）----
    ALPHA = "op('feat_lag')[0] * parent().par.Featureopacity * (1 if parent().par.Featureon else 0)"
    for which in (0, 1):
        _fglsl(c, 'st_feat%d' % which, ds, [hold], X0 + 4, Y0 - 0.5 + which, (32, 16), vecs=[
            ('uF0', [BOIL, PP + 'Boilseed', which, OUT_W + ' / max(1, ' + OUT_H + ')']),
            ('uF1', [PP + 'Featurewidth', PP + 'Featurepasses', PP + 'Featurejitter', ALPHA]),
            ('uF2', [PP + 'Featureoval', PP + 'Featurepupil', PP + 'Featuremouth', PP + 'Featureovershoot']),
            ('uF3', [PP + 'Featurebrow', PP + 'Featurenose', PP + 'Featurelips', 'absTime.frame'])])

    # ---- 畫：同一支 stroke_vert / stroke_frag ----
    m = c.create(glslMAT, 'mat_feat')
    _fkill_docked(m)
    _fset(m, vdat='glsl_stroke_vert', pdat='glsl_stroke_frag', blending=True,
          srcblend='one', destblend='omsa', depthtest=False, depthwriting=False, cullface='neither')
    m.seq.sampler.numBlocks = 4
    for i, (sn, top) in enumerate([('sData0', 'st_feat0'), ('sData1', 'st_feat1'), ('sPal', 'palette'), ('sPaper', 'paper')]):
        setattr(m.par, 'sampler%dname' % i, sn)
        setattr(m.par, 'sampler%dtop' % i, top)
        setattr(m.par, 'sampler%dfilter' % i, 'nearest' if i < 3 else 'linear')
    _funi(m, [('uV', [OUT_W + ' / max(1, ' + OUT_H + ')', 1.0, 0, 0]),
              ('uF', [PP + 'Grain * 0.45', OUT_W, OUT_H, 0])])
    _fplace(m, X0 + 5, Y0 - 0.5)
    g = c.create(geometryCOMP, 'geo_feat')
    for ch in list(g.children):
        ch.destroy()
    r = g.create(rectangleSOP, 'quad')
    _fset(r, sizex=1, sizey=1)
    r.render = True
    r.display = True
    _fset(g, material=m.path, instancing=True, instancecountmode='manual')
    _fexpr(g, numinstances="op('st_feat0').width * op('st_feat0').height")
    _fplace(g, X0 + 5, Y0 + 0.5)
    rt = c.create(renderTOP, 'r_feat')
    _fset(rt, camera='cam', geometry=g.name, lights='', bgcolora=0, format='rgba16float',
          antialias='aa2', outputresolution='custom')
    _fexpr(rt, resolutionw=OUT_W, resolutionh=OUT_H)
    _fplace(rt, X0 + 6, Y0)

    # ---- 合成：composite → feat_comp → null_out ----
    comp = c.op('composite')
    fc = _fglsl(c, 'feat_comp', dc, [comp, rt], X0 + 7, Y0, (OUT_W, OUT_H), fmt='rgba8fixed', filt='linear', vecs=[
        ('uK', ["parent().par.Debugview.menuIndex", PP + 'Featuredark', 0.25, "1 if parent().par.Featureon else 0"])])
    no = c.op('null_out')
    no.inputConnectors[0].disconnect()
    fc.outputConnectors[0].connect(no.inputConnectors[0])

    rd = c.create(textDAT, 'feat_README')
    rd.text = FACE_README
    _fplace(rd, X0 - 3, Y0 + 2)
    _flog('OK', '五官層建好：%s（Facepoints = %s）' % (c.path, c.par.Facepoints.val or '（空白）'))
    return c


FACE_README = '''五官層（face_features.py 產生）
Face 分頁：Featureon 開關、Facepoints 臉部點 CHOP、Featurewidth 粗細、Featuredark 加深、Featurepasses 重描次數、
Featurejitter 抖動、Featurepupil 瞳孔、Featuremouth 張嘴嘴內塗暗、Featurebrow/nose/lips/oval 各部位濃淡、
Featurefade 沒臉時淡出秒數、Featureflipx 左右翻（五官跟臉左右相反時打開）、Featureoffx/y 位置微調。'''

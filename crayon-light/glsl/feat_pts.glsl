// feat_pts.glsl —— 五官：把 MediaPipe 臉部點（CHOP → 478x1 貼圖）換成「蠟筆畫面座標」並做 sample & hold
// 輸入 0：feat_raw（CHOP to TOP，r = x，g = y，每個像素 = 一個點；沒臉時全是 0）
// 輸入 1：自己上一格的輸出（Feedback TOP）
// 輸出（478x1）：rg = 畫面 uv（0~1，y 向上），b = 拿到過有效的點（1/0），a = 存點時的 boil 格號 + 10
// uP.x  y 格式：0 = 乾淨（y 向上 0~1，例如 rename1 / 測試假臉）；1 = face_tracking 的 facePoints（y = (1-y影像)*ratio + 0.202）
// uP.y  facePoints 的 ratio（Resolutionh / Resolutionw）
// uP.z  1 = x 左右翻（x = 1 - x）
// uP.w  boil 格號（跟上一次存的格號不同 → 換新點；格號存在輸出的 a = 格號 + 10）
// uFit.x 來源畫面寬高比（cam_sel），uFit.y 蠟筆畫面寬高比（640x360 = 1.778），uFit.zw 手動微調位移
uniform vec4 uP;
uniform vec4 uFit;
uniform vec4 uT;      // x absTime.frame（只是讓這個 TOP 每格都 cook）
out vec4 fragColor;

vec2 rawPt(int i) { return texelFetch(sTD2DInputs[0], ivec2(i, 0), 0).rg; }

void main()
{
    ivec2 ip = ivec2(gl_FragCoord.xy);
    vec4 old = texelFetch(sTD2DInputs[1], ip, 0);
    ivec2 rs = textureSize(sTD2DInputs[0], 0);
    // 有沒有臉：沒臉時插件輸出全部 0（facePoints 模式 y = 0.202 但 x = 0）→ 看幾個點的 x
    float s = 0.0;
    if (rs.x >= 468) s = abs(rawPt(1).x) + abs(rawPt(10).x) + abs(rawPt(152).x) + abs(rawPt(263).x);
    bool present = s > 1e-4;
    // 不是新 boil 格、或這一格沒臉 → 維持舊點（沒臉時淡出要用最後一組點，b = 「拿到過有效的點」）
    float tag = uP.w + 10.0;
    if (abs(old.a - tag) < 0.5 || !present) { fragColor = TDOutputSwizzle(old); return; }
    int i = min(ip.x, rs.x - 1);
    vec2 r = rawPt(i);
    float x = r.x;
    float y = uP.x > 0.5 ? (r.y - 0.202) / max(uP.y, 0.05) : r.y;
    if (uP.z > 0.5) x = 1.0 - x;
    // Fit TOP 'fitoutside'（等比放大填滿、多的裁掉）
    float sa = max(uFit.x, 0.1), oa = max(uFit.y, 0.1);
    if (sa < oa) y = 0.5 + (y - 0.5) * oa / sa;
    else         x = 0.5 + (x - 0.5) * sa / oa;
    fragColor = TDOutputSwizzle(vec4(x + uFit.z, y + uFit.w, 1.0, tag));
}

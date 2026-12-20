// stroke_vert.glsl —— GLSL MAT 頂點：每個 instance 讀筆觸資料貼圖，把一個 1x1 方塊變成一筆直線筆觸
// 取樣器：sData0 = (x, y, 角度, 長度)，sData1 = (寬度, 色票編號, 透明度, 層別)，sPal = 色票
uniform sampler2D sData0;
uniform sampler2D sData1;
uniform sampler2D sPal;
uniform vec4 uV;      // x 寬高比, y 層別的透明度倍率, z -, w -

out Vertex {
    vec2 local;       // 筆觸內座標：x 沿長度 -0.5~0.5，y 沿寬度 -0.5~0.5
    vec2 sizeH;       // (長度, 寬度)（畫面高度單位）
    vec3 color;
    float alpha;
    float seed;
} oVert;

void main()
{
    int id = TDInstanceID();
    ivec2 ts = textureSize(sData0, 0);
    ivec2 tc = ivec2(id % ts.x, id / ts.x);
    vec4 d0 = texelFetch(sData0, tc, 0);
    vec4 d1 = texelFetch(sData1, tc, 0);
    float A = uV.x;
    vec2 local = P.xy;                       // Rectangle SOP 1x1，置中
    float len = max(d0.w, 0.0), wid = d1.x;
    vec2 dir = vec2(cos(d0.z), sin(d0.z)), nrm = vec2(-dir.y, dir.x);
    vec2 h = vec2(d0.x * A, d0.y) + dir * local.x * len + nrm * local.y * wid;   // 高度單位
    vec2 ndc = vec2(h.x / A, h.y) * 2.0 - 1.0;
    float alive = d1.z > 0.001 && d0.x > -5.0 ? 1.0 : 0.0;
    gl_Position = alive > 0.5 ? vec4(ndc, 0.0, 1.0) : vec4(-9.0, -9.0, 0.0, 1.0);
    oVert.local = local;
    oVert.sizeH = vec2(len, wid);
    oVert.color = texelFetch(sPal, ivec2(int(d1.y + 0.5), 0), 0).rgb;
    oVert.alpha = d1.z * uV.y * alive;
    oVert.seed = fract(float(id) * 0.61803398 + d0.x * 13.7);
}

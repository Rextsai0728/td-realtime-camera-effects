// src_pack.glsl —— 把來源整理成兩張貼圖（GLSL Multi TOP，uWhich 決定輸出哪一張）
//   uWhich = 0 → rgb = 攝影機顏色，a = 人物遮罩（1 = 人）
//   uWhich = 1 → r = 臉部皮膚遮罩，g = 頭髮遮罩
// 輸入 0：攝影機（或測試畫面），輸入 1：MediaPipe segmentation（Selfie Multiclass 類別顏色）
// uSrc.x = 0 用 MediaPipe 分割；1 = 測試來源（輸入 0 的 a = 人，輸入 1 的 r = 臉）；2 = 沒有遮罩（整張當人）
uniform vec4 uSrc;      // x 模式, y 顏色容差, z uWhich
uniform vec4 uBgCol;    // 背景類別顏色（Scolor0）
uniform vec4 uFaceCol;  // 臉部皮膚類別顏色（Scolor3）
uniform vec4 uHairCol;  // 頭髮類別顏色（Scolor1）

out vec4 fragColor;

float near(vec3 a, vec3 b, float tol) { return 1.0 - smoothstep(tol * 0.6, tol, distance(a, b)); }

void main()
{
    vec2 uv = vUV.st;
    vec4 cam = texture(sTD2DInputs[0], uv);
    float person, face, hair;
    if (uSrc.x < 0.5) {
        vec3 s = texture(sTD2DInputs[1], uv).rgb;
        person = 1.0 - near(s, uBgCol.rgb, uSrc.y);
        face = near(s, uFaceCol.rgb, uSrc.y);
        hair = near(s, uHairCol.rgb, uSrc.y);
    } else if (uSrc.x < 1.5) {
        person = cam.a;
        vec4 f = texture(sTD2DInputs[1], uv);
        face = f.r; hair = f.g;
    } else {
        person = 1.0; face = 0.0; hair = 0.0;
    }
    if (uSrc.z < 0.5)
        fragColor = TDOutputSwizzle(vec4(cam.rgb, person));
    else
        fragColor = TDOutputSwizzle(vec4(face, hair, 0.0, 1.0));
}

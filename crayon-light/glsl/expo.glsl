// expo.glsl —— 自動曝光用：算「人物區域的平均亮度」（之後縮成 1x1 = 平均）
// 輸入 0：hold_cam（rgb + 人物遮罩 a）
// 輸出：r = 亮度×遮罩，g = 遮罩，b = 亮度，a = 1
out vec4 fragColor;
void main()
{
    vec4 c = texture(sTD2DInputs[0], vUV.st);
    float l = dot(c.rgb, vec3(0.299, 0.587, 0.114));
    fragColor = TDOutputSwizzle(vec4(l * c.a, c.a, l, 1.0));
}

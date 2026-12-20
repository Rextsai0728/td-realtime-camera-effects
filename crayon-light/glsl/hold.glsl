// hold.glsl —— sample & hold（逐格感的關鍵）
// 輸入 0：新的畫面；輸入 1：自己上一格的輸出（Feedback TOP）
// uHold.x = 1 → 這一格是新的 boil 格，換成新畫面；0 → 維持舊的
// 這樣分析貼圖只在每個 boil 格更新一次，人移動時筆觸不會在兩格之間滑動。
uniform vec4 uHold;
out vec4 fragColor;
void main()
{
    vec4 nw = texture(sTD2DInputs[0], vUV.st);
    vec4 old = texture(sTD2DInputs[1], vUV.st);
    fragColor = TDOutputSwizzle(uHold.x > 0.5 ? nw : old);
}

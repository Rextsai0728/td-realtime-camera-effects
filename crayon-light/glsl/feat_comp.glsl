// feat_comp.glsl —— 把五官筆觸層（r_feat）用「蠟疊色」蓋到 composite 成品上
// 輸入 0：composite（原本的成品），輸入 1：r_feat（五官筆觸，premultiplied）
// uK.x Debugview（不是 0 = 在看分析圖 → 不畫五官）, uK.y Featuredark（0~1，越大越接近黑）,
// uK.z 疊色 multiply 比例, uK.w Featureon
uniform vec4 uK;
out vec4 fragColor;

void main()
{
    vec2 uv = vUV.st;
    vec4 base = texture(sTD2DInputs[0], uv);
    if (uK.w < 0.5 || uK.x > 0.5) { fragColor = TDOutputSwizzle(base); return; }
    vec4 f = texture(sTD2DInputs[1], uv);
    if (f.a < 1e-4) { fragColor = TDOutputSwizzle(base); return; }
    vec3 src = f.rgb * (1.0 - uK.y);                   // 壓暗（premultiplied 一樣可以直接乘）
    vec3 over = base.rgb * (1.0 - f.a) + src;
    vec3 srcCol = src / f.a;
    vec3 mul = base.rgb * mix(vec3(1.0), srcCol, f.a);
    vec3 col = mix(over, mul, uK.z * f.a);
    fragColor = TDOutputSwizzle(vec4(col, base.a));
}

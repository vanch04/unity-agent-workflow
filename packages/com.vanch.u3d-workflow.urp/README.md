# U3D Workflow — URP 6 (`com.vanch.u3d-workflow.urp`)

Package chuyên biệt cho dự án Unity 6 chạy **Universal Render Pipeline (URP 17+)**.

## Shaders đi kèm (`Shaders/`)

| File | Shader Name | Vai trò |
| --- | --- | --- |
| `URP_MobileTerrainAntiTile.shader` | `Custom/URP_MobileTerrainAntiTile` | Địa hình URP 6 1-pass `<= 4` layers (`drawInstanced = true`), Heitz-Neyret Hex-Grid Stochastic UV, World Macro Painterly Tint, `_Layer2Tint` Contact AO và công tắc `_Layer3Orthogonal` cho nền đá lát thẳng hàng. |
| `URP_MobileTerrainGrassBlended.shader` | `UnityAgentWorkflow/URP_MobileTerrainGrassBlended` | Cỏ 3D GPU-Instanced & SRP Batcher hòa màu trực tiếp với TerrainLayer qua `_TerrainColorMap` (`UniversalFragmentPBR` + Photometric Ratio Transfer chuẩn Linear/Gamma + đủ 4 pass `ForwardLit`/`ShadowCaster`/`DepthOnly`/`DepthNormals`). *(Lưu ý: dùng cho Prefab rải trực tiếp; Terrain Detail URP 6.x dùng `DetailRenderMode.Grass` + `useInstancing = false`.)* |
| `URP_MobileFoliageCutout.shader` | `UnityAgentWorkflow/URP_MobileFoliageCutout` | Lá cây thực vật URP Mobile (SRP Batcher + GPU Instancing, Soft Wrap Lighting, Backlit Translucency, World-Space Hue & Dawn Tip Variation, Vertex Wind đồng bộ `ForwardLit`/`ShadowCaster`/`DepthOnly`). |
| `URP_MobileWeatheredArch.shader` | `UnityAgentWorkflow/URP_MobileWeatheredArch` | **[Bắt buộc Stage 1]** Shader phong hóa kiến trúc world-space `0` tris (tương thích 1:1 `URP/Lit`, ẩm mép nước, rêu/bụi theo khe & chiều pháp tuyến, vệt mưa chảy dọc, `_ZoneTint` phân vùng & viền đọc nét góc iso — `L-PBR-07`). |
| `URP_MobileOrthoSafeMist.shader` | `UnityAgentWorkflow/URP_MobileOrthoSafeMist` | **[Bắt buộc Stage 1]** Sương mù cuộn thủ tục không tốn texture VRAM, có nhánh `unity_OrthoParams.w` chống lóa trắng khi chiếu camera Orthographic. |
| `URP_MobileStylizedWater.shader` | `UnityAgentWorkflow/URP_MobileStylizedWater` | **[Bắt buộc Stage 1]** Nước stylized trong suốt `unity_OrthoParams.w` (3 tầng màu độ sâu, bọt tiếp xúc viền kép, caustics mềm, lấp lánh bề mặt, nhận bóng Directional Shadow, tùy chọn `_WaterDepthMap` bake hoặc `SceneDepth` — `L-PBR-08`). |

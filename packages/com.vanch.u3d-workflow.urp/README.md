# U3D Workflow — URP 6 (`com.vanch.u3d-workflow.urp`)

Package chuyên biệt cho dự án Unity 6 chạy **Universal Render Pipeline (URP 17+)**.

## Shaders đi kèm (`Shaders/`)

| File | Shader Name | Vai trò |
| --- | --- | --- |
| `URP_MobileTerrainAntiTile.shader` | `Custom/URP_MobileTerrainAntiTile` | Địa hình URP 6 1-pass `<= 4` layers (`drawInstanced = true`), Heitz-Neyret Hex-Grid Stochastic UV, World Macro Painterly Tint, và `_Layer2Tint` Contact Moss AO (mặc định trung tính `1,1,1,1`). |
| `URP_MobileTerrainGrassBlended.shader` | `UnityAgentWorkflow/URP_MobileTerrainGrassBlended` | Cỏ 3D GPU-Instanced & SRP Batcher hòa màu trực tiếp với TerrainLayer qua `_TerrainColorMap` (`UniversalFragmentPBR` + Photometric Ratio Transfer chuẩn Linear/Gamma + đủ 4 pass `ForwardLit`/`ShadowCaster`/`DepthOnly`/`DepthNormals` tương thích SSAO). |
| `URP_MobileFoliageCutout.shader` | `UnityAgentWorkflow/URP_MobileFoliageCutout` | Lá cây thực vật URP Mobile (SRP Batcher + GPU Instancing, Soft Wrap Lighting, Backlit Translucency, Vertex Wind đồng bộ `ForwardLit`/`ShadowCaster`/`DepthOnly`). |

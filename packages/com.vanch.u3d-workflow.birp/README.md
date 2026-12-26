# U3D Workflow — BIRP (`com.vanch.u3d-workflow.birp`)

Package chuyên biệt cho dự án Unity 6 chạy **Built-in Render Pipeline (BIRP)** (`GraphicsSettings.defaultRenderPipeline == null`).

## Shaders đi kèm (`Shaders/`)

| File | Shader Name | Vai trò |
| --- | --- | --- |
| `BIRP_MobileTerrainAntiTile.shader` | `Custom/BIRP_MobileTerrainAntiTile` | Địa hình 1-pass `<= 4` layers (`drawInstanced = true`), Heitz-Neyret Hex-Grid Stochastic UV + World Macro Tint + `_Layer2Tint` Contact AO. |
| `BIRP_MobileTerrainGrassBlended.shader` | `AI_Generated/BIRP_MobileTerrainGrassBlended` | Cỏ 3D GPU-Instanced hòa màu 1:1 theo `_TerrainColorMap` (`surf Standard fullforwardshadows`, hết lỗi sáng rực `× 2.0` của BIRP). |
| `BIRP_MobileFoliageCutout.shader` | `Custom/BIRP_MobileFoliageCutout` | Lá cây thực vật Mobile (`Cull Off`, Soft Wrap Lighting, Backlit Translucency, Vertex AO & Wind). |

> **Lưu ý:** Không cài package này chung với `com.vanch.u3d-workflow.urp` trong cùng một dự án trừ khi dự án đó cài sẵn URP và đang trong giai đoạn migration BIRP → URP.

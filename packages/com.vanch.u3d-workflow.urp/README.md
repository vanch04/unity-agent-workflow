# U3D Workflow — URP 6 (`com.vanch.u3d-workflow.urp`)

Package chuyên biệt cho dự án Unity 6 chạy **Universal Render Pipeline (URP 17+)**.

## Shaders đi kèm (`Shaders/`)

| File | Shader Name | Vai trò |
| --- | --- | --- |
| `URP_MobileTerrainAntiTile.shader` | `Custom/URP_MobileTerrainAntiTile` | Địa hình URP 6 1-pass `<= 4` layers (`drawInstanced = true`), Heitz-Neyret Hex-Grid Stochastic UV + World Macro Painterly Tint. |
| `URP_MobileFoliageCutout.shader` | `UnityAgentWorkflow/URP_MobileFoliageCutout` | Lá cây thực vật URP Mobile (SRP Batcher + GPU Instancing, Soft Wrap Lighting, Backlit Translucency, Vertex Wind đồng bộ `ForwardLit`/`ShadowCaster`/`DepthOnly`). |

> **Roadmap đồng bộ với BIRP:** `URP_MobileTerrainGrassBlended.shader` (bản URP 6 của shader cỏ hòa màu `_TerrainColorMap`) sẽ được bổ sung vào `Shaders/` trong đợt nâng cấp tiếp theo.

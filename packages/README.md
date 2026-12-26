# Shared Unity 6 UPM Packages (`packages/`)

Bộ **3 Unity Package dùng chung** tách bạch rõ phần **Pipeline-Agnostic Core** khỏi phần **Render Pipeline (BIRP vs URP)** — giúp mọi dự án Unity 6 và cả 2 project mẫu (`samples/jx3d-birp-sample`, `samples/jx3d-urp-sample`) tái sử dụng chung shader, toán học và interface mà **không bao giờ dính lỗi compile shader chéo pipeline**.

> **Tương thích ngược:** Thư mục `scripts/unity/Templates/` vẫn được giữ nguyên song song để không làm gãy các skill/script cũ trong lúc kiểm thử và chuyển đổi dần các dự án mẫu.

## 1. Cấu trúc 3 Package

| Package | Tên UPM | Phụ thuộc | Nội dung chính |
| --- | --- | --- | --- |
| **Core** | `com.vanch.u3d-workflow.core` | Không (0 phụ thuộc pipeline) | `WorkflowMath` (`SmoothStepEdge`, `CoordBridge`), `IRegionController`, và `Samples~/Builders/` (`SampleStudyBuilder`, `SampleTerrainBuilder`). |
| **BIRP** | `com.vanch.u3d-workflow.birp` | `com.vanch.u3d-workflow.core` | 3 shader Built-in Mobile: `BIRP_MobileTerrainAntiTile`, `BIRP_MobileTerrainGrassBlended`, `BIRP_MobileFoliageCutout`. |
| **URP** | `com.vanch.u3d-workflow.urp` | `com.vanch.u3d-workflow.core`, `com.unity.render-pipelines.universal` | 2 shader URP 6 Mobile: `URP_MobileTerrainAntiTile`, `URP_MobileFoliageCutout` *(đang lên kế hoạch port thêm `URP_MobileTerrainGrassBlended`)*. |

## 2. Cách cài vào Dự án Unity 6 Đích

**Không tự sửa tay `Packages/manifest.json`** — dùng Unity Package Manager UI (*Add package from disk / git URL*) hoặc `unity-cli`:

### Dự án Built-in Render Pipeline (BIRP)
- **Add package from disk (khuyên dùng khi dev chung máy):**
  1. `<kit>/packages/com.vanch.u3d-workflow.core/package.json`
  2. `<kit>/packages/com.vanch.u3d-workflow.birp/package.json`
- **Add package from git URL:**
  - `<repo-git-url>?path=/packages/com.vanch.u3d-workflow.core`
  - `<repo-git-url>?path=/packages/com.vanch.u3d-workflow.birp`

### Dự án Universal Render Pipeline (URP 6)
- **Add package from disk:**
  1. `<kit>/packages/com.vanch.u3d-workflow.core/package.json`
  2. `<kit>/packages/com.vanch.u3d-workflow.urp/package.json`
- **Add package from git URL:**
  - `<repo-git-url>?path=/packages/com.vanch.u3d-workflow.core`
  - `<repo-git-url>?path=/packages/com.vanch.u3d-workflow.urp`

## 3. Quy tắc tách tài nguyên

- **Mọi thứ không phụ thuộc Shader/Volume/RenderGraph** (math, interface, camera rig, `PF_Ref_Human170`, noise/LUT textures) → đặt vào `com.vanch.u3d-workflow.core`.
- **Mọi thứ phụ thuộc `Packages/com.unity.render-pipelines.universal`** → đặt riêng vào `com.vanch.u3d-workflow.urp`.
- **Mọi thứ phụ thuộc `UnityCG.cginc` / `Surface Shader` / Post-Processing v2** → đặt riêng vào `com.vanch.u3d-workflow.birp`.

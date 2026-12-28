# Shared Unity 6 UPM Packages (`packages/`)

Bộ **3 Unity Package dùng chung** tách bạch rõ phần **Pipeline-Agnostic Core** khỏi phần **Render Pipeline (BIRP vs URP)** — giúp mọi dự án Unity 6 và cả 2 project mẫu (`samples/jx3d-birp-sample`, `samples/jx3d-urp-sample`) tái sử dụng chung shader, toán học và interface mà **không bao giờ dính lỗi compile shader chéo pipeline**.

> **Nguồn duy nhất (Single Source of Truth):** Mọi **Shader URP/BIRP**, **Runtime C#** (`WorkflowMath`, `IRegionController`) và **Builder mẫu (`Samples~/Builders/`)** chỉ sống duy nhất tại `packages/` (không copy trùng sang `scripts/` hay `Assets/_AI_Generated/.../Shaders/`). Trong khi đó, `scripts/` chỉ chứa công cụ CLI chạy ngoài dự án (`scripts/python/`, `scripts/unity/{Checks,Tools}/` — `0` Domain Reload).

## 1. Cấu trúc 3 Package

| Package | Tên UPM | Phụ thuộc | Nội dung chính |
| --- | --- | --- | --- |
| **Core** | `com.vanch.u3d-workflow.core` | Không (0 phụ thuộc pipeline) | `WorkflowMath` (`SmoothStepEdge`, `CoordBridge`), `IRegionController`, và `Samples~/Builders/` (`SampleTerrainBuilder` + legacy `SampleStudyBuilder` wiring reference; mọi 3D mesh v4.0 dùng `scripts/blender/blender_asset_template.py`). |
| **BIRP** | `com.vanch.u3d-workflow.birp` | Không *(khuyên cài kèm `core`)* | 3 shader Built-in Mobile: `BIRP_MobileTerrainAntiTile`, `BIRP_MobileTerrainGrassBlended`, `BIRP_MobileFoliageCutout`. |
| **URP** | `com.vanch.u3d-workflow.urp` | `com.unity.render-pipelines.universal` *(khuyên cài kèm `core`)* | 5 shader URP 6 Mobile: `URP_MobileTerrainAntiTile`, `URP_MobileTerrainGrassBlended`, `URP_MobileFoliageCutout`, `URP_MobileWeatheredArch`, `URP_MobileOrthoSafeMist`. |

> **Vì sao không khai báo `com.vanch.u3d-workflow.core` trong `dependencies` của `birp`/`urp`?** Khi cài package qua Git URL hoặc cài `birp`/`urp` trước `core`, Unity UPM sẽ tra dependency theo semver trên Unity Official Registry và báo lỗi nếu `core` chưa được publish lên registry. Tách độc lập giúp cài theo bất kỳ thứ tự nào đều xanh ngay!

## 2. Cách cài vào Dự án Unity 6 Đích

**Không tự sửa tay `Packages/manifest.json`** — dùng Unity Package Manager UI (*Add package from disk / git URL*) hoặc `unity command package add`:

```bash
# Cài qua unity-cli (dùng đường dẫn file: tương đối từ Packages/ để portable trên mọi máy!)
unity command package add --project-path "<project>" --name "file:<relPathFromPackages>/packages/com.vanch.u3d-workflow.core" --confirm true --wait true
unity command package add --project-path "<project>" --name "file:<relPathFromPackages>/packages/com.vanch.u3d-workflow.<birp|urp>" --confirm true --wait true
```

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

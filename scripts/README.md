# Shared Automation Scripts (`scripts/`)

Toàn bộ công cụ Python và C# dùng chung được gom tại đây — **gọi trực tiếp từ `<kit>/scripts/` vào bất kỳ dự án Unity nào qua `--project-path`, tuyệt đối không copy trùng sang dự án đích**.

## 1. Python Pipeline & QA Tools (`scripts/python/` — `13` scripts, 0 pip dependency)

| Script | Vai trò |
| --- | --- |
| `validate_pack.py` | Kiểm định 3 tầng: `plugin.json`, `.agents/skills.json`, `skill-router.json`, frontmatter, giới hạn dung lượng (`<= 6 KB` skill / `<= 12 KB` lesson), `0` file `.yaml`, chống lọt đường dẫn cứng máy tính, và toàn bộ liên kết Markdown. |
| `export_context_worktree.py` | Tự động xuất `<project>/docs/PROJECT_WORKTREE.md` theo đường dẫn portable cho bất kỳ dự án Unity nào (`--project <path>`) để phiên AI mới nắm ngay Unity version, packages, scenes, catalogs & cây `Assets/`. |
| `query_asset_catalog.py` | Truy vấn offline siêu nhẹ (`~300–500 tokens`) trên `asset-library-catalog.json` (`--category`, `--region`, `--target-size WxDxH` tự so khớp xoay 90°, `--needs-opt`, `--terrain-layers`, `--format table\|paths\|json`) và `artifacts/ai-asset-report.json` (`--mode report`) để chống tràn context. |
| `rectify_ground_plane.py` | Giải Camera/Homography (`ortho_camera`, `ortho_3pt`, `perspective_4pt`), chiếu ngược mặt đất `Y=0` sang ảnh Top-Down gắn lưới mét Unity (`0%` ảo giác) và quy đổi `ground-anchors.json` kèm `anchor-check.png`. |
| `rectified_to_terrain_mask.py` | Trích xuất mask địa hình đa biome thuần từ ảnh `rectified-ground.png` (`--biome {temperate,autumn,snow,desert,urban}` hoặc `--palette <json>` — đất / đường / nước / vách đá, không phụ thuộc 2D Tilemap cũ). |
| `spatial_layout_solver.py` | Giải ràng buộc kiến trúc Gate 2.5 (`--analyze`, `--solve`, `--audit`, `--out-audit-png`): đối xứng trục, soi gương, khoảng đệm `1.70 m`, khớp nối thang/cầu/tường khít. |
| `overlay_compare.py` | Chồng đè trực tiếp 50/50 + viền cạnh Sobel cyan của Unity Graybox/Final lên `reference.png` (`--mode full`), ghép bảng 2×2, và chế độ **`--mode plinth`** khóa đúng tỷ lệ 1:1 theo Plinth Width & `Y=0` kèm lưới thước `10%` cho Stage 2 Study (`L-REF-02`). |
| `grid_topdown_plan.py` | Phủ lưới mét `1 m / 5 m` và vẽ đè khung `placement-catalog.json` lên ảnh Top-Down. |
| `crop_ref.py` | Cắt chính xác vùng chi tiết từ ảnh Ref / Master Turnaround (PNG/JPG) chống lệch dáng Sub-Part. |
| `image_to_pbr.py` | Chuyển ảnh phẳng sang PBR/Stylized (`_D` Delighted, `_N` Multi-Scale Scharr Normal, `_M` Cavity MaskMap) với `--weathering`, **`--make-seamless`** (xóa đường nối biên 0 px cho Terrain/Tile), tách nền thực vật **nền trắng `#FFFFFF` khử viền toán học** `--alpha-cutout --chroma-mode white --dilate-px 18 --seat-bottom` và xuất Contour 2.5D JSON (`--contour-out`). |
| `verify_terrain_grass_blend.py` | **★ Tự kiểm chứng định lượng độ blend sắc độ & chuyển sắc Cỏ ↔ TerrainLayer (`L-TER-08` / `L-FOL-08`):** so sánh cặp ảnh cùng góc máy (`Terrain OFF` vs `Grass ON`), kiểm tra `meanLumaDelta`, `meanHueDeltaDeg`, `clashPixelPct`, `coveragePct` và xuất ảnh 3 khung kèm **Chromatic Blend Heatmap**. |
| `compare_captures.py` | Kiểm định ảnh chụp Play Mode (variance, `--max-mean-delta`, `--max-changed`, `--min-changed`, `--roi`, `--diff-out`). |
| `build_contact_sheet.py` | Ghép lưới Contact Sheet đa góc / nhiều đối tượng có nhãn và Scale Lineup so chiều cao. |

## 2. Unity Out-of-Assets C# Scripts (`scripts/unity/` — 0 Domain Reload)

Chạy trực tiếp qua `unity command script run --project-path "<project>" --file "<kit>/scripts/unity/..."`:

| Thư mục / File | Vai trò |
| --- | --- |
| `Checks/BootstrapAiSandbox.cs` | Khởi tạo nhanh sandbox đa scene cho **mọi dự án Unity 6 (URP/BIRP)** mà không sửa bản gốc (`InitProjectJson`, `InitSceneJson`, `UpdateSceneStageJson`). |
| `Checks/VerifySceneGeometry.cs` | **★ Bộ tự QA hình học bắt buộc trước mọi `HC-1`/`HC-2`/`HC-3` (`L-CLI-05`):** tự động bắt lỗi lơ lửng (`FLOATING_OBJECT`), thuyền cắm sườn đồi/bay trên nước (`BOAT_ON_DRY_LAND`, `BOAT_FLOATING_ABOVE_WATER`), bến tàu hở bờ/nước (`DOCK_DISCONNECTED_FROM_SHORE`), cây đâm đường/nhà (`FOLIAGE_ON_ROAD`), khe tường/rào, vách dốc trơ `> 50°`, đường bờ răng cưa & shader hồng. |
| `Tools/AssetStudyTools.cs` | **★ Bộ công cụ Stage 2 dùng chung (URP + BIRP, 0 Domain Reload):** `AuditPrefabGeometryJson` (bắt mặt lộn LH, Z-fighting đồng phẳng, scale âm, Study slab lọt Prefab, LOD/Collider/Instancing), `ConfigurePbrTextureSetJson` (ASTC + `mipMapsPreserveCoverage`), `CaptureStudySheetJson` (6 góc `1280×720` gồm `-low` + tọa độ `--ren-plinth`), và `RenderTurntableJson` (4 góc `0/90/180/270°` chuẩn camera map `L-LAY-07`). |
| `Tools/LevelAssemblyTools.cs` | **★ Bộ lắp ráp dữ liệu dùng chung cho mọi map (thay thế file C# 2,000 dòng cứng):** `PlaceDirectSlotsJson` (xếp thẳng source read-only có `Slot_*` giữ Z-up & `pivotMinY`, không copy/optimize), `BuildWallAndFenceChainsJson` (tường/rào khép kín `U`/`L` bám dốc địa hình + cổng), `SmoothCoastlineTerrainJson` (làm mượt đường bờ Gaussian chống răng cưa), `CaptureSelfQaViewsJson` (chụp `1280×720` 16:9). |
| `Checks/AuditMobileBudget.cs` | Kiểm toán Mobile/PC (chạy trên Type A scratch hoặc khi User bật **Optimization Pass** — tạm bỏ qua trong giai đoạn Design-First). |
| `Checks/IndexAssetLibrary.cs` | Đọc chỉ mục không phá hủy kho FBX/Prefab sẵn có (Type B) với **cache `GUID` + `Hash128` incremental** (`< 1 s` khi re-index), xuất **2 tầng** (`asset-library-summary.json` `< 6 KB` + `asset-library-catalog.json`), dọn RAM định kỳ và chụp contact sheet theo danh sách lọc (`RenderSpecificPathsJson`). |
| `Checks/ExportAiAssetReport.cs` | Xuất báo cáo tài sản AI chung gồm bản tóm tắt gọn `artifacts/ai-asset-report.md` (`<= 8 KB` KPI + Subtree + Delta + Top 25) và DB đầy đủ `artifacts/ai-asset-report.json` kèm kiểm tra nguyên vẹn bản gốc (`allOriginalsIntact: true`). |
| `Checks/SampleSceneProbe.cs` | Đọc `RuntimeMetrics` JSON trong Play Mode, chuyển preset camera và kiểm định khoảng hở tiếp xúc mặt đất `< 5 mm`. |
| `Templates/SampleStudyBuilder.cs` | Mẫu C# Builder tạo Study Scene & Prefab GUID-safe (đặt bản đặc thù dự án tại `<project>/AgentBuilders/`). |
| `Templates/SampleTerrainBuilder.cs` | Mẫu C# Builder sculpt & paint Unity Terrain 4 lớp chuẩn Mobile (Graybox/starter — bản Final dùng PBR trích từ ref theo `u3d-terrain-craft`). |
| `Templates/URP_MobileFoliageCutout.shader` | Shader lá thực vật URP Mobile (`Cull Off`, `AlphaClip`, Soft Wrap Lighting, Backlit Subsurface Translucency & Vertex Wind) cho `u3d-foliage-craft`. |
| `Templates/BIRP_MobileFoliageCutout.shader` | Bản cổng BIRP Mobile của shader lá cây thực vật (`Cull Off`, Soft Wrap, Backlit Translucency, Vertex AO & Wind). |
| `Templates/URP_MobileTerrainGrassBlended.shader` | **★ Shader cỏ 3D URP 6 GPU-Instanced + SRP Batcher hòa màu trực tiếp với TerrainLayer (`L-TER-08` / `L-FOL-08`):** `UniversalFragmentPBR` + Photometric Ratio Chromatic Transfer chuẩn Linear/Gamma từ `_TerrainColorMap` + đủ 4 pass (`ForwardLit`/`ShadowCaster`/`DepthOnly`/`DepthNormals` SSAO). |
| `Templates/BIRP_MobileTerrainGrassBlended.shader` | **★ Shader cỏ 3D BIRP GPU-Instanced hòa màu trực tiếp với TerrainLayer (`L-TER-08` / `L-FOL-08`):** `surf Standard fullforwardshadows` + Photometric Ratio Chromatic Transfer từ `_TerrainColorMap` (gốc cỏ tiệp màu 1:1 với lớp đất bên dưới, bảo toàn sắc hoa dại, hết lỗi sáng rực `× 2.0` của BIRP). |
| `Templates/URP_MobileTerrainAntiTile.shader` | Shader địa hình URP 6 Mobile 1-Pass (`<= 4` layers, `drawInstanced`): **Heitz-Neyret Hex-Grid Stochastic UV** + **World-Space Macro Painterly Tint** + `_Layer2Tint` Contact Moss AO (`u3d-terrain-craft`, `L-TER-05`). |
| `Templates/BIRP_MobileTerrainAntiTile.shader` | Bản cổng Built-in Render Pipeline (BIRP) của shader chống lộ tile 1-Pass `<= 4` layers (`drawInstanced = true`, kèm `_Layer2Tint` cho Contact Moss AO). |

### Lệnh chạy mẫu (từ mọi dự án Unity)

```bash
# Khởi tạo khung dự án Unity mới + tạo hộp cô lập cho 1 scene mới (chạy từ ngoài dự án, 0 Domain Reload)
unity command script run --project-path "<project>" --caller plugin --skill u3d-scene-director -- \
  --file "<kit>/scripts/unity/Checks/BootstrapAiSandbox.cs" --entry BootstrapAiSandbox.InitProjectJson --args '[""]'

unity command script run --project-path "<project>" --caller plugin --skill u3d-scene-director -- \
  --file "<kit>/scripts/unity/Checks/BootstrapAiSandbox.cs" --entry BootstrapAiSandbox.InitSceneJson --args '["ba-lang-huyen", "Ba Lang Huyen"]'

# Tự QA hình học bắt buộc TRƯỚC khi trình user xem ảnh HC-1/HC-2/HC-3
unity command script run --project-path "<project>" --caller plugin --skill u3d-qa-release -- \
  --file "<kit>/scripts/unity/Checks/VerifySceneGeometry.cs" --entry VerifySceneGeometry.RunJson \
  --args '["Assets/_AI_Generated/Maps/<sceneId>/Data/placement-catalog.json"]'

# Xếp thẳng asset gốc read-only theo JSON slots (Design-First, 0 OPT_* copies)
unity command script run --project-path "<project>" --caller plugin --skill u3d-world-expansion -- \
  --file "<kit>/scripts/unity/Tools/LevelAssemblyTools.cs" --entry LevelAssemblyTools.PlaceDirectSlotsJson \
  --args '["Assets/_AI_Generated/Maps/<sceneId>/Data/slots.json"]'

# Kiểm toán Mobile Budget trên Scene đang mở (chỉ chạy trong Optimization Pass / Type A)
unity command script run --project-path "<project>" --caller plugin --skill u3d-qa-release -- \
  --file "<kit>/scripts/unity/Checks/AuditMobileBudget.cs" --entry AuditMobileBudget.RunJson

# Xuất báo cáo tài sản AI chung sau khi đổi Assets/_AI_Generated/
unity command script run --project-path "<project>" --caller plugin --skill u3d-asset-library-ops -- \
  --file "<kit>/scripts/unity/Checks/ExportAiAssetReport.cs" --entry ExportAiAssetReport.RunJson

# Truy vấn offline ứng viên trong thư viện asset (không đọc thẳng catalog JSON)
python -B "<kit>/scripts/python/query_asset_catalog.py" "<project>/Assets/_AI_Generated/Data/Catalogs/asset-library-catalog.json" \
  --category Architecture --target-size 10x8x6 --top 12

# Xuất snapshot Worktree cho dự án đích
python -B "<kit>/scripts/python/export_context_worktree.py" --project "<project>"
```

## 3. Quy tắc Thăng hạng Script Dùng chung (Shared Script Promotion Protocol)

Khi triển khai thực tế trong một dự án cụ thể (`<project>/AgentBuilders/` hoặc script hỗ trợ tạm):
1. **Giữ cục bộ trong lúc thử nghiệm:** Mọi script đặc thù hoặc đang thí nghiệm sống trong `<project>/AgentBuilders/`.
2. **Đánh giá & đề xuất sau khi User xác nhận cách làm là OK:** Nếu script giải quyết một bài toán lặp lại được cho nhiều dự án Unity (ví dụ: bootstrap sandbox, copy-optimize prefab/material, chuyển đổi shader BIRP↔URP, trích xuất/kiểm định dữ liệu, tối ưu texture/LOD), AI **chủ động đề xuất** (hoặc thực hiện khi User đồng ý) tách bỏ tham số/đường dẫn cứng của dự án đó và **lưu ra `<kit>/scripts/`**:
   - Công cụ CLI/xử lý ảnh/JSON/audit chạy ngoài Unity → `<kit>/scripts/python/<name>.py` (pure stdlib + `--self-test`).
   - Công cụ kiểm toán / lập chỉ mục / thao tác thư viện chạy trên mọi dự án Unity → `<kit>/scripts/unity/Checks/<Name>.cs`.
   - Mẫu Builder / Shader chuẩn dùng lại cho nhiều map/dự án → `<kit>/scripts/unity/Templates/<Name>.{cs,shader}`.
3. **Đồng bộ & kiểm định:** Cập nhật bảng mục lục trong `scripts/README.md` + skill liên quan, xóa bản trùng nếu không cần giữ ở dự án đích, và chạy `python -B <kit>/scripts/python/validate_pack.py --self-test`.

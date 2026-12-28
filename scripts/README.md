# Shared Automation Scripts (`scripts/`)

Toàn bộ công cụ Python và C# dùng chung được gom tại đây — **gọi trực tiếp từ `<kit>/scripts/` vào bất kỳ dự án Unity nào qua `--project-path`, tuyệt đối không copy trùng sang dự án đích**.

## 1. Python Pipeline & QA Tools (`scripts/python/` — `16` scripts)

| Script | Vai trò |
| --- | --- |
| `validate_pack.py` | Kiểm định toàn bộ Kit v4.0: `plugin.json`, `.agents/skills.json`, `skill-router.json`, frontmatter, giới hạn dung lượng (`<= 4.5 KB` skill / `<= 9 KB` lesson), `packages/` single source (cấm mirror `Templates/`), `scripts/dispatch/` (`roles.json` + `qa-skills/*.md` + schemas), `0` file `.yaml`, chống lọt đường dẫn cứng máy tính, và toàn bộ liên kết Markdown. |
| `lint_shaders.py` | **★ Static Shader & Ortho-Safety Linter (`qa-shader`):** Quét `.shader`/`.hlsl`, bắt lỗi `LinearEyeDepth`/`SampleSceneDepth` thiếu nhánh `unity_OrthoParams.w`, lỗi `CGPROGRAM` trong URP, thiếu `CBUFFER_START(UnityPerMaterial)` / `multi_compile_instancing` và xuất thẳng `shader-audit.json`. |
| `export_context_worktree.py` | Tự động xuất `<project>/docs/PROJECT_WORKTREE.md` theo đường dẫn portable cho bất kỳ dự án Unity nào (`--project <path>`) để phiên AI mới nắm ngay Unity version, packages, scenes, catalogs & cây `Assets/`. |
| `query_asset_catalog.py` | Truy vấn offline siêu nhẹ (`~300–500 tokens`) trên `asset-library-catalog.json` (`--category`, `--region`, `--target-size WxDxH` tự so khớp xoay 90°, `--needs-opt`, `--terrain-layers`, `--format table\|paths\|json`) và `artifacts/ai-asset-report.json` (`--mode report`) để chống tràn context. |
| `index_ref_catalog.py` | Lập chỉ mục thư viện ảnh ref cục bộ theo SHA256 incremental (`scan` đóng gói Contact Sheet `4×4` chỉ cho ảnh mới chưa gắn nhãn; `merge` hợp nhất kết quả Vision vào `ref-catalog.json` + xuất `ref-catalog-summary.json` gọn). |
| `query_ref_catalog.py` | Truy vấn offline `0`-context trên `ref-catalog.json` theo `--style`, `--category`, `--roof`, `--material`, `--motif`, `--min-res`, hỗ trợ xuất bảng ảnh mẫu `--sheet-out` cho Stage 2. |
| `rectify_ground_plane.py` | Giải Camera/Homography (`ortho_camera`, `ortho_3pt`, `perspective_4pt`), chiếu ngược mặt đất `Y=0` sang ảnh Top-Down gắn lưới mét Unity (`0%` ảo giác) và quy đổi `ground-anchors.json` kèm `anchor-check.png`. |
| `rectified_to_terrain_mask.py` | Trích xuất mask địa hình đa biome thuần từ ảnh `rectified-ground.png` (`--biome {temperate,autumn,snow,desert,steppe,jungle,urban}` khớp 1:1 với `lessons/biome-recipes.md`, hoặc `--palette <json>` — đất / đường / nước / vách đá, không phụ thuộc 2D Tilemap cũ). |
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
| `Tools/AssetStudyTools.cs` | **★ Bộ công cụ Stage 2 dùng chung (URP + BIRP, 0 Domain Reload):** `AuditPrefabGeometryJson` (bắt mặt lộn LH, Z-fighting đồng phẳng, scale âm, Study slab lọt Prefab, cổng bắt buộc LOD Tier A–D & tỷ lệ giảm lưới, Collider/Instancing), `ConfigurePbrTextureSetJson` (ASTC + `mipMapsPreserveCoverage`), `CaptureStudySheetJson` (khóa `LOD0` chụp 6 góc `1280×720` gồm `-low` + tọa độ `--ren-plinth` + tự xuất dải ảnh `study-LODs.png` khi có đa tầng LOD), và `RenderTurntableJson` (4 góc `0/90/180/270°` chuẩn camera map `L-LAY-07`). |
| `Tools/LevelAssemblyTools.cs` | **★ Bộ lắp ráp dữ liệu dùng chung cho mọi map (thay thế file C# 2,000 dòng cứng):** `PlaceDirectSlotsJson` (xếp thẳng source read-only có `Slot_*` giữ Z-up & `pivotMinY`, không copy/optimize), `BuildWallAndFenceChainsJson` (tường/rào khép kín `U`/`L` bám dốc địa hình + cổng), `SmoothCoastlineTerrainJson` (làm mượt đường bờ Gaussian chống răng cưa), `CaptureSelfQaViewsJson` (chụp `1280×720` 16:9), **`BakeTerrainColorMapJson`** (bake `_TerrainColorMap` sRGB + `_TerrainBounds` chuẩn URP/BIRP), và **`BuildBlendedGrassPrefabsJson`** (nạp mesh búi cỏ `.fbx` dựng từ Blender + đo `_BladeMeanColor` GPU + bind shader cỏ URP/BIRP). |
| `Checks/AuditMobileBudget.cs` | Kiểm toán Mobile/PC (chạy trên Type A scratch hoặc khi User bật **Optimization Pass** — tạm bỏ qua trong giai đoạn Design-First). |
| `Checks/IndexAssetLibrary.cs` | Đọc chỉ mục không phá hủy kho FBX/Prefab sẵn có (Type B) với **cache `GUID` + `Hash128` incremental** (`< 1 s` khi re-index), xuất **2 tầng** (`asset-library-summary.json` `< 6 KB` + `asset-library-catalog.json`), dọn RAM định kỳ và chụp contact sheet theo danh sách lọc (`RenderSpecificPathsJson`). |
| `Checks/ExportAiAssetReport.cs` | Xuất báo cáo tài sản AI chung gồm bản tóm tắt gọn `artifacts/ai-asset-report.md` (`<= 8 KB` KPI + Subtree + Delta + Top 25) và DB đầy đủ `artifacts/ai-asset-report.json` kèm kiểm tra nguyên vẹn bản gốc (`allOriginalsIntact: true`). |
| `Checks/SampleSceneProbe.cs` | Đọc `RuntimeMetrics` JSON trong Play Mode, chuyển preset camera và kiểm định khoảng hở tiếp xúc mặt đất `< 5 mm`. |

## 3. Blender 5.2+ Headless Templates (`scripts/blender/`) & Specialist Dispatch (`scripts/dispatch/`)

| Thư mục / File | Vai trò |
| --- | --- |
| `blender/blender_asset_template.py` | **★ Mẫu chuẩn v4.0 Blender-Only:** dựng/sculpt 3D metric `1 unit = 1 m` + `-0.40 m` skirt → UV unwrap → Cycles CPU PBR bake (`_D/_N/_AO`) → tạo 3-LOD (`LOD0/LOD1/LOD2`) → xuất 1 file `.fbx` chuẩn Unity + `lod-stats.json` cho Blind QA `qa-blender-asset`. |
| `run_pipeline.ps1` | **★ Entry-point thống nhất UI + CLI (`v4.2`):** kiểm tra `pipeline.json` (`-Mode status`), in sẵn lệnh cho cả AGY UI (`run_workflow`) lẫn CLI (`-Mode cli` chạy 1 lượt / `-Mode watch` chạy nền). |
| `workflows/u3d_stage_qa_workflow.py` | **★ AGY UI Runner (`run_workflow`):** đọc/ghi chung `100%` file `artifacts/dispatch/pipeline.json`, `roles.json`, `qa-skills/*.md`, schemas và `result-/qa-report-<stepId>.json` với CLI; tự bỏ qua bước `"done"` để resume chéo UI↔CLI. |
| `dispatch/watch_dispatch.ps1` + `start_watcher.bat` | **★ CLI Runner (`%TEMP%` Blind QA Sandbox):** đọc/ghi chung `100%` file `pipeline.json`, cô lập Blind QA vật lý ở `%TEMP%` (`--sandbox`, `allow: []`), tự dò `agy.exe`/`blender.exe`, dừng ngay trên `qa_failed`/`needs_human`. Xem [AGY_DISPATCH_BRIDGE.md](../docs/AGY_DISPATCH_BRIDGE.md). |
| `dispatch/roles/roles.json` & `qa-skills/qa-*.md` | 4 vai trò Builder (`blender-asset`, `shader-lookdev`, `flora-terrain`, `level-assembly`) ghép cặp 1:1 với 4 Blind QA Critic (`qa-blender-asset`, `qa-shader`, `qa-flora`, `qa-level`). |

> **Shared Shaders & Runtime C# (`packages/`):** Toàn bộ 8 shader (`5` URP gồm `TerrainAntiTile`, `TerrainGrassBlended`, `FoliageCutout`, `WeatheredArch`, `OrthoSafeMist` + `3` BIRP), `WorkflowMath` và `IRegionController` được quản lý **duy nhất** qua 3 UPM Package tại [packages/README.md](../packages/README.md).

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

## 4. Quy tắc Thăng hạng Script Dùng chung (Shared Script Promotion Protocol)

Khi triển khai thực tế trong một dự án cụ thể (`<project>/AgentBuilders/` hoặc script hỗ trợ tạm):
1. **Giữ cục bộ trong lúc thử nghiệm:** Mọi script đặc thù hoặc đang thí nghiệm sống trong `<project>/AgentBuilders/`.
2. **Đánh giá & đề xuất sau khi User xác nhận cách làm là OK:** Nếu script giải quyết một bài toán lặp lại được cho nhiều dự án Unity (ví dụ: bootstrap sandbox, copy-optimize prefab/material, chuyển đổi shader BIRP↔URP, trích xuất/kiểm định dữ liệu, tối ưu texture/LOD), AI **chủ động đề xuất** (hoặc thực hiện khi User đồng ý) tách bỏ tham số/đường dẫn cứng của dự án đó và **lưu ra `<kit>/scripts/`**:
   - Công cụ CLI/xử lý ảnh/JSON/audit chạy ngoài Unity → `<kit>/scripts/python/<name>.py` (pure stdlib + `--self-test`).
   - Công cụ kiểm toán / lập chỉ mục / thao tác thư viện chạy ngoài `Assets/` (`0` Domain Reload) → `<kit>/scripts/unity/{Checks,Tools}/<Name>.cs`.
   - Shader URP/BIRP, Runtime C# & Builder mẫu dùng trong dự án Unity → `<kit>/packages/com.vanch.u3d-workflow.{core,birp,urp}/`.
3. **Đồng bộ & kiểm định:** Cập nhật bảng mục lục trong `scripts/README.md` + skill liên quan, xóa bản trùng nếu không cần giữ ở dự án đích, và chạy `python -B <kit>/scripts/python/validate_pack.py --self-test`.

# Shared Automation Scripts (`scripts/`)

Toàn bộ công cụ Python và C# dùng chung được gom tại đây — **gọi trực tiếp từ `<kit>/scripts/` vào bất kỳ dự án Unity nào qua `--project-path`, tuyệt đối không copy trùng sang dự án đích**.

## 1. Python Pipeline & QA Tools (`scripts/python/` — `11` scripts, 0 pip dependency)

| Script | Vai trò |
| --- | --- |
| `validate_pack.py` | Kiểm định 3 tầng: `plugin.json`, `.agents/skills.json`, `skill-router.json`, frontmatter, giới hạn dung lượng (`<= 6 KB` skill / `<= 12 KB` lesson), `0` file `.yaml`, và toàn bộ liên kết Markdown. |
| `export_context_worktree.py` | Tự động xuất `<project>/docs/PROJECT_WORKTREE.md` cho bất kỳ dự án Unity nào (`--project <path>`) để phiên AI mới nắm ngay Unity version, packages, scenes, catalogs & cây `Assets/`. |
| `rectify_ground_plane.py` | Giải Camera/Homography (`ortho_camera`, `ortho_3pt`, `perspective_4pt`), chiếu ngược mặt đất `Y=0` sang ảnh Top-Down gắn lưới mét Unity (`0%` ảo giác) và quy đổi `ground-anchors.json` kèm `anchor-check.png`. |
| `rectified_to_terrain_mask.py` | Trích xuất mask địa hình đa biome thuần từ ảnh `rectified-ground.png` (`--biome {temperate,autumn,snow,desert,urban}` hoặc `--palette <json>` — đất / đường / nước / vách đá, không phụ thuộc 2D Tilemap cũ). |
| `spatial_layout_solver.py` | Giải ràng buộc kiến trúc Gate 2.5 (`--analyze`, `--solve`, `--audit`, `--out-audit-png`): đối xứng trục, soi gương, khoảng đệm `1.70 m`, khớp nối thang/cầu/tường khít. |
| `overlay_compare.py` | Chồng đè trực tiếp 50/50 + viền cạnh Sobel cyan của Unity Graybox/Final lên `reference.png` và ghép bảng kiểm duyệt 2×2. |
| `grid_topdown_plan.py` | Phủ lưới mét `1 m / 5 m` và vẽ đè khung `placement-catalog.json` lên ảnh Top-Down. |
| `crop_ref.py` | Cắt chính xác vùng chi tiết từ ảnh Ref / Master Turnaround (PNG/JPG) chống lệch dáng Sub-Part. |
| `image_to_pbr.py` | Chuyển ảnh phẳng sang PBR/Stylized URP (`_D` Delighted, `_N` Multi-Scale Scharr Normal, `_M` Cavity MaskMap) với `--weathering`, **`--make-seamless`** (xóa đường nối biên 0 px cho Terrain/Tile), tách nền thực vật `--alpha-cutout --chroma-mode blue --dilate-px 14` và xuất Contour 2.5D JSON (`--contour-out`). |
| `compare_captures.py` | Kiểm định ảnh chụp Play Mode (variance, `--max-mean-delta`, `--max-changed`, `--min-changed`, `--roi`, `--diff-out`). |
| `build_contact_sheet.py` | Ghép lưới Contact Sheet đa góc / nhiều đối tượng có nhãn và Scale Lineup so chiều cao. |

## 2. Unity Out-of-Assets C# Scripts (`scripts/unity/` — 0 Domain Reload)

Chạy trực tiếp qua `unity command script run --project-path "<project>" --file "<kit>/scripts/unity/..."`:

| Thư mục / File | Vai trò |
| --- | --- |
| `Checks/AuditMobileBudget.cs` | Kiểm toán tự nhận diện **URP / BIRP**: trần tam giác LOD0, Terrain `<= 4` layers & `drawInstanced`, shader hợp lệ, GPU Instancing, ASTC/mipmaps/`isReadable`, `LODGroup`, và `0` `MeshCollider` nặng. |
| `Checks/IndexAssetLibrary.cs` | Đọc chỉ mục không phá hủy kho FBX/Prefab sẵn có (Type B): kích thước thực sau `globalScale`, pivot đáy `Y`, số tris/submesh, shader, LOD, Collider & thumbnail contact sheet. |
| `Checks/ExportAiAssetReport.cs` | Xuất báo cáo tài sản AI chung (`artifacts/ai-asset-report.md` & `.json`) kèm kiểm tra nguyên vẹn bản gốc (`allOriginalsIntact: true`) sau mọi chỉnh sửa trong `Assets/_AI_Generated/`. |
| `Checks/SampleSceneProbe.cs` | Đọc `RuntimeMetrics` JSON trong Play Mode, chuyển preset camera và kiểm định khoảng hở tiếp xúc mặt đất `< 5 mm`. |
| `Templates/SampleStudyBuilder.cs` | Mẫu C# Builder tạo Study Scene & Prefab GUID-safe (đặt bản đặc thù dự án tại `<project>/AgentBuilders/`). |
| `Templates/SampleTerrainBuilder.cs` | Mẫu C# Builder sculpt & paint Unity Terrain 4 lớp chuẩn Mobile (Graybox/starter — bản Final dùng PBR trích từ ref theo `u3d-terrain-craft`). |
| `Templates/URP_MobileFoliageCutout.shader` | Shader lá thực vật URP Mobile (`Cull Off`, `AlphaClip`, Soft Wrap Lighting, Backlit Subsurface Translucency & Vertex Wind) cho `u3d-foliage-craft`. |
| `Templates/URP_MobileTerrainAntiTile.shader` | Shader địa hình URP 6 Mobile 1-Pass (`<= 4` layers, `drawInstanced`): **Heitz-Neyret Hex-Grid Stochastic UV** (offset + xoay ngẫu nhiên + `SAMPLE_TEXTURE2D_GRAD` + xoay ngược normal) kết hợp **World-Space Macro Painterly Tint** triệt hoàn toàn lỗi lộ tile (`u3d-terrain-craft`, `L-TER-05`). |

### Lệnh chạy mẫu (từ mọi dự án Unity)

```bash
# Kiểm toán Mobile Budget trên Scene đang mở
unity command script run --project-path "<project>" --caller plugin --skill u3d-qa-release -- \
  --file "<kit>/scripts/unity/Checks/AuditMobileBudget.cs" --entry AuditMobileBudget.RunJson

# Xuất báo cáo tài sản AI chung sau khi đổi Assets/_AI_Generated/
unity command script run --project-path "<project>" --caller plugin --skill u3d-asset-library-ops -- \
  --file "<kit>/scripts/unity/Checks/ExportAiAssetReport.cs" --entry ExportAiAssetReport.RunJson

# Xuất snapshot Worktree cho dự án đích
python -B "<kit>/scripts/python/export_context_worktree.py" --project "<project>"
```

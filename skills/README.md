# Unity 6 Portable Skill Pack (`skills/`)

Bộ **20 skill tổ chức phẳng 1 cấp (`skills/u3d-*/SKILL.md`)** để tương thích nguyên bản với cả **Antigravity Plugin (`plugin.json`)** lẫn **`.agents/skills.json`**, nhưng được **phân tầng logic 3 lớp & tách 3 trục độc lập (Archetype × Render Pipeline URP/BIRP × Platform Mobile)** qua [`skill-router.json`](skill-router.json) (mỗi `SKILL.md <= 4.5 KB`, `0` file `.yaml` thừa).

## Tầng 1 — Core Orchestrators (`6` skills)

| Skill | Giai đoạn / Checkpoint | Vai trò & Ủy quyền |
| --- | --- | --- |
| [u3d-scene-director](u3d-scene-director/SKILL.md) | `Phase 0` (`HC-0`) | Nhận diện 3 trục (Archetype × URP/BIRP × Mobile/PC), khởi tạo Multi-Scene (`BootstrapAiSandbox.cs` + `SCENES_INDEX.json`), chốt Art Direction, khóa `HC-0..HC-3`, điều phối qua `skill-router.json` |
| [u3d-level-layout](u3d-level-layout/SKILL.md) | `Stage 1` (`HC-1`) | Khung bố cục thuần ảnh Ref (Mode A & Mode B, cấm 2D Tilemap) → gọi `u3d-camera-calib`, `u3d-spatial-architecture` & `u3d-terrain-craft` |
| [u3d-asset-generation](u3d-asset-generation/SKILL.md) | `Stage 2` Type A (`HC-2`) | Khóa `No Silent Downgrade` + tối đa `1–2 assets/batch` → gọi tuần tự `u3d-ref-blueprint` → `u3d-material-textures` → `u3d-mesh-architecture` (hoặc `u3d-foliage-craft`) → `u3d-study-verification` |
| [u3d-asset-library-ops](u3d-asset-library-ops/SKILL.md) | `Stage 2` Type B (`HC-2`) | **Design-First Direct Source:** Index `Hash128` (`IndexAssetLibrary.cs` → `asset-library-summary.json`), lọc offline (`query_asset_catalog.py`), Asset Match Gate (`>= 60%`), xếp thẳng source read-only qua `LevelAssemblyTools.cs` (**tạm tắt Optimize** đến khi chốt Level Design!) |
| [u3d-world-expansion](u3d-world-expansion/SKILL.md) | `Stage 3A–3D` (`HC-3`) | Lắp ghép từng lớp **Vertical Slice (`3A→3B→3C→3D`)** bằng `LevelAssemblyTools.cs` + JSON gọn, **tự QA `VerifySceneGeometry.cs` trước `HC-3`**, Additive Scenes & `Terrain.SetNeighbors` |
| [u3d-qa-release](u3d-qa-release/SKILL.md) | `Stage 4` / Pre-HC | **Vòng tự QA bắt buộc (`VerifySceneGeometry.cs` + 7-Point Visual Self-Audit)** trước mỗi checkpoint, Play-mode loop, `compare_captures.py`, build & Git release |

## Tầng 2 — Specialized Leaf Skills (`14` skills)

| Skill | Gọi từ | Chuyên trách (chỉ đọc đúng khi vào bước này) |
| --- | --- | --- |
| [u3d-art-direction](u3d-art-direction/SKILL.md) | `u3d-scene-director` | Phase 0 (`HC-0`): khóa trục 2 chiều `visualStyleMix` (1 Primary + 1–2 Secondary, Layer Ownership & thông số số học) × `architecturalStyle` → xuất 1 file `art-direction.md` duy nhất |
| [u3d-camera-calib](u3d-camera-calib/SKILL.md) | `u3d-level-layout` | Template 1 làm rõ vùng mờ, `rectify_ground_plane.py` + `elevationTiers` (`world3d`), chấm điểm chân đế `anchor-check.png` & Tri-View `overlay_compare.py` |
| [u3d-spatial-architecture](u3d-spatial-architecture/SKILL.md) | `u3d-level-layout` | 10 định luật kiến trúc + kiểm định hợp lý (`SUSPECT_SPLIT_AXIS`, `WALL_STEP_JOG`, ...) & `spatial_layout_solver.py` (Gate 2.5) |
| [u3d-terrain-craft](u3d-terrain-craft/SKILL.md) | `u3d-level-layout` / `u3d-world-expansion` | Mask đa biome (`rectified_to_terrain_mask.py`), bờ biển mượt Gaussian, Sculpt→Paint (`-0.03 m`, `world3d`), chống giãn UV vách `> 40°`, `URP/BIRP_MobileTerrainAntiTile` & cỏ hòa màu Slice 3D (`URP/BIRP_MobileTerrainGrassBlended`) |
| [u3d-ref-blueprint](u3d-ref-blueprint/SKILL.md) | `u3d-asset-generation` | Bước 1–3: Crop/clarify ref, Turnaround 3-View / **5-View (`2A+2B` gồm `Rear` & `90° Top-Down`)**, **Pixel-Ruler `0.5 m`**, `crop_ref.py` & **Roof Topology Table** |
| [u3d-material-textures](u3d-material-textures/SKILL.md) | `u3d-asset-generation` / `u3d-terrain-craft` | **Dùng chung mọi bề mặt 2D:** Template 4A–4D + `image_to_pbr.py` (PBR/Stylized/Toon/LUT), **Low-Anchor `--make-seamless` `TerrainLayer`**, Trim Sheet, Contour 2.5D, cutout nền trắng `#FFFFFF` & `AssetStudyTools` ASTC |
| [u3d-mesh-architecture](u3d-mesh-architecture/SKILL.md) | `u3d-asset-generation` / `u3d-world-expansion` | Bước 5–7 & Import ngoài: Mobile `50–85%`, luật mái đa khối, UV song song, bevel rim 2.5D, Prefab module sạch, LH winding, Unity 6 `existing.Clear()`, LOD Tier A–D, Primitive Colliders, `CoordBridge` & FBX/glTF |
| [u3d-foliage-craft](u3d-foliage-craft/SKILL.md) | `u3d-asset-generation` | Cây & thực vật theo phong cách: cutout atlas 2×2 nền trắng `#FFFFFF` (`Template 4D`), thân S-curve liền ngọn, cụm tán đa trục, normal cầu, shader `URP/BIRP_MobileFoliageCutout` (`packages/`) & ngân sách 2 tầng Hero + Grove |
| [u3d-study-verification](u3d-study-verification/SKILL.md) | `u3d-asset-generation` | Bước 8: `AssetStudyTools.cs` (`AuditPrefabGeometryJson` + `CaptureStudySheetJson` 6 góc `1280×720` gồm `-low`), `overlay_compare.py --mode plinth` (`<= 2–3%`), cận cảnh 4 Khớp nối, Reject/Redo trước `HC-2` |
| [u3d-urp-rendering](u3d-urp-rendering/SKILL.md) | `u3d-scene-director` | **Render Pipeline thuần URP** (mọi nền tảng): Render Graph, Shader Graph, Rendering Layers, Volumes & URP tiers |
| [u3d-birp-rendering](u3d-birp-rendering/SKILL.md) | `u3d-scene-director` | **Render Pipeline thuần BIRP** (mọi nền tảng): Standard/Cutout, GPU Instancing, BIRP Terrain, Post-Processing v2 & clone BIRP→URP |
| [u3d-mobile-optimization](u3d-mobile-optimization/SKILL.md) | `u3d-scene-director` | **Tạm ẩn mặc định (Opt-In sau khi xong Level Design):** chuẩn nền tảng Mobile độc lập (URP & BIRP), ASTC, LOD Tier A–D, `<= 4` TerrainLayer & `AuditMobileBudget` |
| [u3d-environment-life](u3d-environment-life/SKILL.md) | `u3d-world-expansion` | Hệ thống động ngoài trời (KHÔNG model thân/tán cây — gọi `u3d-foliage-craft`): mật độ rải rừng, gió, mưa/tuyết, Jobs/Burst wildlife & NPC footing/IK |
| [u3d-interaction](u3d-interaction/SKILL.md) | `u3d-scene-director` | Reference camera, Cinemachine, Input System, UI Toolkit & gameplay |

## Tầng 3 — Kinh nghiệm Thực chiến & Bộ Phong cách (`lessons/`)

Xem tổng mục lục tại [`lessons/README.md`](../lessons/README.md) (`<= 9 KB`/file, ánh xạ trực tiếp trong [`skill-router.json`](skill-router.json)):
- **Kinh nghiệm kỹ thuật (`7` files):** [`mesh-and-roof-lessons.md`](../lessons/mesh-and-roof-lessons.md), [`proportion-and-ref-lessons.md`](../lessons/proportion-and-ref-lessons.md), [`pbr-and-weathering-lessons.md`](../lessons/pbr-and-weathering-lessons.md), [`layout-spatial-lessons.md`](../lessons/layout-spatial-lessons.md), [`unity-cli-and-ops-lessons.md`](../lessons/unity-cli-and-ops-lessons.md), [`foliage-and-organic-lessons.md`](../lessons/foliage-and-organic-lessons.md), [`terrain-lessons.md`](../lessons/terrain-lessons.md).
- **Thể loại kiến trúc (`lessons/arch-styles/` — chỉ nạp đúng 1 style):** [`east-asian-classical.md`](../lessons/arch-styles/east-asian-classical.md), [`european-medieval-fantasy.md`](../lessons/arch-styles/european-medieval-fantasy.md), [`modern-urban-scifi.md`](../lessons/arch-styles/modern-urban-scifi.md).
- **Phong cách thị giác (`lessons/art-styles/` — chỉ đọc 1–3 file lúc `HC-0` để bake `art-direction.md`):** [`semi-realistic-pbr.md`](../lessons/art-styles/semi-realistic-pbr.md), [`handpainted-stylized.md`](../lessons/art-styles/handpainted-stylized.md), [`anime-cel-toon.md`](../lessons/art-styles/anime-cel-toon.md), [`lowpoly-flat-minimal.md`](../lessons/art-styles/lowpoly-flat-minimal.md), [`ink-wash-painterly.md`](../lessons/art-styles/ink-wash-painterly.md).

## Kiểm định toàn vẹn bộ skill

```bash
python -B scripts/python/validate_pack.py --self-test
```

# Unity 6 Portable Skill Pack (`skills/`)

Bộ **15 skill tổ chức phẳng 1 cấp (`skills/u3d-*/SKILL.md`)** để tương thích nguyên bản với cả **Antigravity Plugin (`plugin.json`)** lẫn **`.agents/skills.json`**, nhưng được **phân tầng logic 3 lớp** qua [`skill-router.json`](skill-router.json) (mỗi `SKILL.md <= 6 KB`, `0` file `.yaml` thừa) để **chống bội thực context**.

## Tầng 1 — Core Orchestrators (`6` skills)

| Skill | Giai đoạn / Checkpoint | Vai trò & Ủy quyền |
| --- | --- | --- |
| [u3d-scene-director](u3d-scene-director/SKILL.md) | `Phase 0` (`HC-0`) | Nhận diện Type A/B & URP/BIRP, lập `production-plan.md`, chốt `HC-0..HC-3`, điều phối qua `skill-router.json` |
| [u3d-level-layout](u3d-level-layout/SKILL.md) | `Stage 1` (`HC-1`) | Khung bố cục thuần ảnh Ref (Mode A & Mode B, cấm 2D Tilemap) → gọi `u3d-camera-terrain-calib` & `u3d-spatial-architecture` |
| [u3d-asset-generation](u3d-asset-generation/SKILL.md) | `Stage 2` Type A (`HC-2`) | Khóa `No Silent Downgrade` + tối đa `1–2 assets/batch` → gọi tuần tự `u3d-ref-pbr-extraction` → `u3d-mesh-architecture` → `u3d-study-verification` |
| [u3d-asset-library-ops](u3d-asset-library-ops/SKILL.md) | `Stage 2` Type B (`HC-2`) | Index kho FBX/Prefab sẵn (`IndexAssetLibrary.cs`), Copy-Before-Optimize vào `Assets/_AI_Generated/Optimized/`, xuất `ExportAiAssetReport.cs` |
| [u3d-world-expansion](u3d-world-expansion/SKILL.md) | `Stage 3` (`HC-3`) | Additive Scenes, Addressables, nối địa hình, Occlusion Culling và vòng đời region |
| [u3d-qa-release](u3d-qa-release/SKILL.md) | `Stage 4` | Kiểm thử 3 tầng (`AuditMobileBudget`, `ExportAiAssetReport`, Play-mode loop, `compare_captures.py`), build Web/Mobile & Git release |

## Tầng 2 — Specialized Leaf Skills (`9` skills)

| Skill | Gọi từ | Chuyên trách (chỉ đọc đúng khi vào bước này) |
| --- | --- | --- |
| [u3d-camera-terrain-calib](u3d-camera-terrain-calib/SKILL.md) | `u3d-level-layout` | Template 1 làm rõ vùng mờ, `rectify_ground_plane.py`, `rectified_to_terrain_mask.py`, `Y=0` anchors, Terrain 4-layer & Dual-Scale `overlay_compare.py` |
| [u3d-spatial-architecture](u3d-spatial-architecture/SKILL.md) | `u3d-level-layout` | 10 định luật kiến trúc & `spatial_layout_solver.py` (Gate 2.5: đối xứng, soi gương, khoảng đệm `1.70 m`, khớp nối khít) |
| [u3d-ref-pbr-extraction](u3d-ref-pbr-extraction/SKILL.md) | `u3d-asset-generation` | Bước 1–4: Turnaround 3-View / **5-View (`2A+2B` gồm `Rear` & `90° Top-Down`)**, **Pixel-Ruler `0.5 m`**, `crop_ref.py`, **Roof Topology Table**, `image_to_pbr.py --weathering` & 2.5D Contours |
| [u3d-mesh-architecture](u3d-mesh-architecture/SKILL.md) | `u3d-asset-generation` / `u3d-world-expansion` | Bước 5–7 & Import ngoài: Mobile `50–85%`, **10 luật chống lỗi mái đa khối, UV song song, bevel rim 2.5D & Concave-Safe Simplify**, Unity 6 `existing.Clear()`, LOD Tier A–D, Primitive Colliders, `CoordBridge` & FBX/glTF |
| [u3d-study-verification](u3d-study-verification/SKILL.md) | `u3d-asset-generation` | Bước 8: Study Scene cạnh `1.70 m`, **`1280×720` (`16:9`) `RenderTexture`**, **Overlay 50/50 khóa bệ đá 3 mặt (`<= 2–3%`)**, Lineup 4 mặt, **Tự kiểm Cận cảnh 4 Khớp nối**, Reject/Redo trước `HC-2` |
| [u3d-urp-rendering](u3d-urp-rendering/SKILL.md) | `u3d-scene-director` | URP 6 Render Graph, Shader Graph, Rendering Layers, Volumes & profiling |
| [u3d-birp-rendering](u3d-birp-rendering/SKILL.md) | `u3d-scene-director` | BIRP Standard/Cutout, GPU Instancing, BIRP Terrain, Post-Processing v2 & clone chuyển đổi BIRP→URP |
| [u3d-environment-life](u3d-environment-life/SKILL.md) | `u3d-world-expansion` | Cây cối, gió, thời tiết, Jobs/Burst wildlife & NPC footing/IK |
| [u3d-interaction](u3d-interaction/SKILL.md) | `u3d-scene-director` | Reference camera, Cinemachine, Input System, UI Toolkit & gameplay |

## Tầng 3 — Kinh nghiệm Thực chiến & Bộ Thể loại Kiến trúc (`lessons/`)

Xem tổng mục lục tại [`lessons/README.md`](../lessons/README.md) (`<= 12 KB`/file, ánh xạ trực tiếp trong [`skill-router.json`](skill-router.json)):
- **Kinh nghiệm kỹ thuật:** [`mesh-and-roof-lessons.md`](../lessons/mesh-and-roof-lessons.md), [`proportion-and-ref-lessons.md`](../lessons/proportion-and-ref-lessons.md), [`pbr-and-weathering-lessons.md`](../lessons/pbr-and-weathering-lessons.md), [`layout-and-unity-cli-lessons.md`](../lessons/layout-and-unity-cli-lessons.md).
- **Thể loại kiến trúc (`lessons/styles/` — chỉ nạp đúng 1 style):** [`east-asian-classical.md`](../lessons/styles/east-asian-classical.md), [`european-medieval-fantasy.md`](../lessons/styles/european-medieval-fantasy.md), [`modern-urban-scifi.md`](../lessons/styles/modern-urban-scifi.md).

## Kiểm định toàn vẹn bộ skill

```bash
python -B scripts/python/validate_pack.py --self-test
```

---
name: u3d-level-layout
description: "Convert any oblique scene reference into a mathematically calibrated Unity 6 Level Layout and 4-layer Mobile Unity Terrain: solve camera/homography from ground geometry (ortho_3pt or perspective_4pt), rectify the Y=0 ground plane with zero AI hallucination, pick Y=0 ground-contact anchors and snap to the Manhattan 0/90 architectural grid, author placement-catalog.json with relational constraints and cameraPresets, sculpt/paint 4-layer Terrain, and pass a Direct-Overlay (50/50 + Sobel edge) Graybox Gate before final assembly."
---

# Unity Level Layout & 3D Spatial Calibration (Homography + Direct-Overlay Pipeline v2)

Eliminate oblique perspective drift and AI layout hallucinations by deriving Unity world space **mathematically from the original reference image** — never by asking an image generator to redraw the visible core as a 90° top-down map.

Read [spatial calibration and terrain guide](references/topdown-calibration-and-terrain.md), [project structure rules](../../../docs/PROJECT_STRUCTURE_RULES.md), [mobile asset standards](../../../docs/MOBILE_ASSET_STANDARDS.md), and [ref-to-level pipeline](../../../docs/REF_TO_LEVEL_PIPELINE.md) before authoring new level layouts or terrains. Store layout JSONs strictly in `Assets/Data/Layout/`, AI-generated Terrain & Graybox assets in `Assets/_AI_Generated/{Terrain,Textures/Terrain,Materials/Graybox}/`, Region Scenes in `Assets/Scenes/Regions/`, and Study/Graybox Scenes in `Assets/Scenes/Studies/`.

## 5 Core Spatial Rules (Mandatory for Every Agent)

1. **Solve Projection Mathematically (No AI Top-Down for Visible Core):** Classify the ref as **Orthographic/Isometric** (`ortho_3pt` / `ortho_camera`) or **Perspective** (`perspective_4pt` 3×3 Homography) and warp its `Y = 0` ground plane directly via `agent/scripts/python/rectify_ground_plane.py` (`0%` AI hallucination!). Use AI top-down (Template 5) **ONLY optionally** to outpaint blind spots outside the camera frame while locking the rectified visible core.
2. **Measure Strictly at Ground Contact (`Y = 0`), NEVER at Roofs (`Y = H`):** At elevation `φ`, a roof of height `H` shifts diagonally on the ground plane by `H · cot(φ)` (e.g. `~11 m` for a `6 m` roof at `28°`!). Always pick footprint coordinates strictly at plinth bases, stair bottoms, wall-meets-ground seams, tree trunks, and villager feet (`Y = 0` error = `0 cm`); measure height `H` separately as vertical pixels straight above a base corner.
3. **Lock to the Dominant Manhattan Architectural Grid (`0° / 90°` Prior):** Align Unity `+X / +Z` directly to the courtyard/plaza/street orthogonal axes. Snap buildings and walls to exact `0° / 90° / 180° / -90°` unless rectified ground-contact seams prove a genuine oblique angle (`> 5°`).
4. **Represent 3D Space via Verified Ground Anchors + Relational Constraints:** Never eyeball raw `(X, Z)` floats from an oblique image. Pick pixel anchors in `ground-anchors.json`, visually inspect `anchor-check.png` (dots overlaid on `reference.png`) to confirm every pick sits at `Y = 0`, let `rectify_ground_plane.py` project exact `(X, Z, H)` meters, and author `placement-catalog.json` with explicit `relation` constraints (`FLUSH_EDGE`, `COLINEAR_WITH`, `ADJACENT`, `SETBACK`) + auto-synced `cameraPresets`.
5. **Pass the Direct-Overlay 50/50 + Edge Graybox Gate (No Side-by-Side Guessing):** Composite the Unity Graybox directly on top of `reference.png` via `agent/scripts/python/overlay_compare.py` (`50/50` blend + cyan Sobel silhouette edges) alongside `rectified-ground.png` vs. Unity `TopDown90`. Only proceed to Final Prefabs once every Graybox footprint and height hugs its real `reference.png` counterpart!

## Mandatory 5-Phase Workflow

1. **Phase L1 — Camera & Ground-Plane Calibration:**
   - Lock the canonical Unity World Compass (`+Z = North/Rear`, `-Z = South/Front`, `+X = East/Right`, `-X = West/Left`) aligned squarely to the dominant courtyard/street grid and lock the `1.70 m` human scale anchor.
   - Pick 3 orthogonal ground rectangle corners (`ortho_3pt`) or 4 coplanar ground corners (`perspective_4pt`) on `reference.png` and run `python -B agent/scripts/python/rectify_ground_plane.py <ref> --calib <input-calib.json> --save-calib Assets/Data/Layout/camera-calibration.json --out-rectified artifacts/references/multiview/<level>-rectified-ground.png`.
   - Visually inspect `<level>-rectified-ground.png`: verify floor tiles / courtyard borders become strictly horizontal/vertical `0° / 90°` on the `1 m / 5 m` Unity metric grid!
2. **Phase L2 — `Y = 0` Ground-Contact Anchors & `placement-catalog.json`:**
   - Author `Assets/Data/Layout/ground-anchors.json` with ground-contact (`Y = 0`) pixel points/segments/quads + optional vertical `heightBaseUV`→`heightTopUV` pairs for every building, wall, plaza, road, boulder, and tree trunk visible in `reference.png`.
   - Run `agent/scripts/python/rectify_ground_plane.py --anchors ground-anchors.json --out-anchor-check anchor-check.png --out-anchors-metric anchors-metric.json`.
   - Visually inspect `anchor-check.png` to confirm zero points drifted onto roofs, then author `Assets/Data/Layout/placement-catalog.json` (snapped to `0°/90°` Manhattan axes, with `relation` metadata & `cameraPresets`) and verify its wireframe overlay on `<level>-rectified-ground.png` via `--catalog placement-catalog.json`.
3. **Phase L3 — Ref-Matched 4-Layer Mobile Unity Terrain (Sculpt FIRST → Paint SECOND):**
   - Analyze ground layers directly from `<level>-rectified-ground.png` + `reference.png`: separate hard-edge architectural paving (thin normal-mapped plaza mesh `< 100 tris`) from `<= 4` seamless delighted `TerrainLayer`s (`512²`, ASTC `6×6`/`5×5`, `isReadable = false`, Mipmaps ON, `drawInstanced = true`).
   - **Sculpt Heightmap FIRST** (flatten all plaza & building pads from `placement-catalog.json` using GLSL-style `SmoothStepEdge`, NEVER Unity `Mathf.SmoothStep`), then **Paint Splatmap SECOND** from calibrated road corridors, wall bases, and canopy zones (`sum == 1.0`).
4. **Phase L4 — Closed-Loop Direct-Overlay Graybox Verification Gate:**
   - Run the out-of-Assets builder (`AgentBuilders/`) in **Graybox Mode** (`exact W × D × H` proxies, cyan front facade bars, `1.70 m` human scale refs, exact solved camera from `camera-calibration.json`).
   - Capture Unity `RefCamera` (`same W × H as reference.png`) and `TopDown90`, then run `python -B agent/scripts/python/overlay_compare.py <reference.png> <graybox-ref.png> --out graybox-overlay.png --topdown-ref <rectified-ground.png> --topdown-unity <graybox-topdown90.png> --out-sheet layout-overlay-gate.png`.
   - **Reject/Redo Loop:** Inspect `graybox-overlay.png` and `layout-overlay-gate.png` visually; adjust any mismatched anchor/box/height in `placement-catalog.json` and re-capture until every building footprint, wall line, and roof envelope locks onto `reference.png`!
5. **Phase L5 — Final Prefab Assembly & Mobile QA Handoff:**
   - Switch the exact same builder to **Final Prefab Mode** (mounting Modular Prefabs from [u3d-asset-generation](../u3d-asset-generation/SKILL.md) with verified `pivotOffsetZ` and `cameraPresets`).
   - Verify final `overlay_compare.py` (`final-overlay.png`), run `AuditMobileBudget.cs` + Play-Mode QA via [u3d-qa-release](../u3d-qa-release/SKILL.md).

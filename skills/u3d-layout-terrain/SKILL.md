---
name: u3d-layout-terrain
description: Step 1 (HC-1) Layout, Camera Calibration, Spatial Solve & 4-Layer Terrain skill for Unity 6: calibrates ortho/perspective refs, solves architectural footprints, sculpts organic water-bounded terrain + graybox, and passes Tri-View Overlay + Unity Blind QA (qa-layout).
---

# Layout, Calibration & Terrain Graybox (`u3d-layout-terrain`)

Executes **Step 1 (`step-01-layout-terrain`)** from visual references directly into a calibrated Unity 6 Terrain + Graybox scene (zero 2D Tilemaps).

## 1. Camera & Multi-Tier Elevation Calibration
- If the overview ref is blurry in detail regions, crop and clarify first (`scripts/python/crop_ref.py`).
- Derive true elevation tiers from visible architectural cues (stair risers `~0.20 m/step`, retaining walls, quay drops, waterfall cliffs) — **never flatten real 3–6 m terraced cliffs into a single flat slab**.
- Run `scripts/python/rectify_ground_plane.py` to solve camera pitch/yaw/orthoSize and emit `Assets/_AI_Generated/Maps/<sceneId>/Data/calibration.json` (`reprojectionErrorPx <= 2.0`).
- Generate the pure-image ground mask (`terrain-mask.json`) via `scripts/python/rectified_to_terrain_mask.py`.

## 2. Spatial Plausibility Solve
- Run `scripts/python/spatial_layout_solver.py` to enforce classical level-design invariants:
  - Bilateral symmetry / axial frontage for formal complexes; `>= 1.70 m` clear circulation paths; flush stair-to-plaza junctions; clear isometric sightlines.
- Emit `placement-catalog.json` + `spatial-audit.json` (`0` overlap/orphan errors).

## 3. Water-Bounded Terrain & Coastline Rule (Zero Plastic Skirts!)
- Build the base 4-layer Unity Terrain (`<= 4` `TerrainLayer`s, `drawInstanced = true`, `URP_MobileTerrainAntiTile` or BIRP equivalent) + Graybox proxies via `scripts/unity/Tools/GenericLayoutBuilder.cs`.
- **Island / Coastal Maps:** Sculpt outer void cells smoothly below `waterY` (`>= 12` cells smooth taper) and place a wide calm outer-lake water plane (`>= 1200×1200 m` so zero plane corners appear in overview). **NEVER wrap water-bounded islands in flat green outer-meadow slabs (`GB_OuterSkirt_*`).**
- **Cliffs & Terraces:** Keep genuine multi-tier elevation drops sharp (`3–6 m`) and mark them with cliff proxy volumes to be dressed by instanced 3D rock cliff belts in Assembly.
- **No Terrain Detail Grass Yet:** Defer grass scatter until Step 4 so Graybox footprints & ground masks remain 100% readable.

## 4. Unity Verification & `HC-1` Gate
1. Capture `tri-view-overlay.png` via `scripts/python/overlay_compare.py` and `unity-overview-graybox.png` (`1280×720`) from the calibrated Unity Main Camera.
2. Run `scripts/unity/Checks/VerifySceneGeometry.cs` -> `geo.json` (`errorCount == 0`).
3. Submit ONLY real Unity captures + `geo.json` to `qa-layout` Blind QA, then **PAUSE (`pauseAfter: true`) for Human `HC-1` approval**.

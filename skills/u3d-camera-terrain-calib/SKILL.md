---
name: u3d-camera-terrain-calib
description: "Specialized Stage 1 calibration and terrain skill (called by u3d-level-layout): clarify blurry refs (Template 1), solve exact camera/homography via rectify_ground_plane.py, extract pure-image terrain masks (rectified_to_terrain_mask.py), pick verified Y=0 anchors (anchor-check.png), sculpt/paint 4-layer Unity Terrain, and run Dual-Scale overlay_compare.py."
---

# Camera Calibration, Pure-Image Terrain Mask & Overlay Gate

Execute the mathematical measurement, 4-layer Unity Terrain, and direct-overlay mechanics for [u3d-level-layout](../u3d-level-layout/SKILL.md) with **0% AI top-down hallucination** and **zero legacy 2D Tilemap dependency**.

Read [spatial calibration and terrain guide](references/topdown-calibration-and-terrain.md) for exact JSON schemas, relief-shift math, and splatmap formulas.

## 5 Mandatory Rules

1. **Clarify Blurry Overview Zones First (Template 1):** If target buildings occupy `< 100 px` in the overview ref, crop with `<kit>/scripts/python/crop_ref.py` and run Template 1 (`0%` layout change) before measuring footprints or choosing assets.
2. **Solve Projection Mathematically (`rectify_ground_plane.py`):** Classify the ref as `ortho_3pt` / `ortho_camera` or `perspective_4pt` (3×3 Homography), align world `+X / +Z` directly to the dominant courtyard/street grid (Manhattan `0° / 90°`), and verify `reprojectionErrorPx < 1.5 px` on `<level>-rectified-ground.png`. Never guess elevation angles (e.g. assuming `30°` when true isometric is `35.26°`).
3. **Pick Strictly at Ground Contact (`Y = 0`):** Roofs of height `H` shift diagonally by `H · cot(φ)`. Pick plinth bases, stair bottoms, wall-meets-ground seams, and tree trunks in `ground-anchors.json`, inspect `anchor-check.png` visually to verify `0` points drifted onto roofs, and measure height `H` separately as vertical pixels above a base corner.
4. **Extract Terrain Masks Purely from Image (`rectified_to_terrain_mask.py`) & Sculpt→Paint 4 Layers:** Never read legacy `*_Tilemap` prefabs. Extract land/water/road/cliff masks directly from `<level>-rectified-ground.png`. Configure `<= 4` `TerrainLayer`s per tile (`512²` ASTC, `drawInstanced = true`, `isReadable = false`), **Sculpt Heightmap plateaus FIRST** (using GLSL `SmoothStepEdge`, never `Mathf.SmoothStep`), then **Paint Splatmap SECOND** (`sum == 1.0`). Apply exact relief-projection compensation (`ΔX, ΔZ = ±cot(φ)·Δy`) across multi-tier elevation drops.
5. **Pass Dual-Scale Direct-Overlay Gate (`overlay_compare.py`):** Composite Graybox (`exact W×D×H`, front-axis bars, `1.70 m` human ref, exact solved camera) over BOTH full-map **Macro** AND **2× zoomed Micro** crops plus `TopDown90` vs `rectified-ground.png`. Fix all drifts in `placement-catalog.json` before `HC-1`.

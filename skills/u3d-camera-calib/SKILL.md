---
name: u3d-camera-calib
description: "Specialized Stage 1 camera & spatial calibration skill (called by u3d-level-layout): clarify blurry refs (Template 1), solve exact ortho/perspective homography and multi-tier elevationTiers (world3d) via rectify_ground_plane.py, verify per-tier ground-contact anchors (anchor-check.png), and pass the Tri-View Overlay Gate (overlay_compare.py)."
---

# Camera Calibration, Multi-Tier Elevation Anchors & Tri-View Overlay Gate

Run mathematical measurement, per-tier elevation triangulation, and Tri-View direct-overlay verification for [u3d-level-layout](../u3d-level-layout/SKILL.md) (no AI top-down redrawing for core measurement; no legacy 2D Tilemaps).

Read [camera & spatial calibration guide](references/camera-and-spatial-calibration.md) for JSON schemas/math and consult [layout-spatial-lessons.md](../../lessons/layout-spatial-lessons.md) (`L-LAY-01..05`) when troubleshooting.

## Five Calibration Steps

1. **Clarify Blurry Overview Zones (Template 1):** If key buildings span `< 100 px`, crop with `crop_ref.py` and sharpen via Template 1 (0% layout change) before measuring.
2. **Solve Projection Mathematically (`rectify_ground_plane.py`):** Solve `ortho_3pt` / `ortho_camera` or `perspective_4pt` aligned to the dominant Manhattan `0°/90°` street/courtyard grid (`reprojectionErrorPx < 1.5 px`). Measure true camera pitch rather than assuming `30°`.
3. **Triangulate `elevationTiers` & Output `"world3d"` (`L-LAY-03`):** On stepped maps, triangulate each tier's `Δy` via stair step count (`N × 0.17 m`), cliff/quay wall height (`Δv / (ppm · cos φ)`), and inverse axis lock (`Δy = -ΔX_split / (cot φ · sin az)`). Declare `elevationTiers` + per-anchor `tierId`/`groundY` so `placement-catalog.json` stores True-3D World `(X, Z, groundY)` (`"coordinateSpace": "world3d"`), without screen-projection C# offset hacks.
4. **Pick Strictly at Tier Ground Contact (`L-LAY-05`):** Pick plinth bases, stair feet, wall-ground seams, and trunks (never elevated roofs). Measure tight clusters, ridge axes, and wall-vs-tower occlusion on the highest-resolution closeup refs available, and audit `anchor-check.png` (`0` roof picks).
5. **Pass Tri-View + All-Closeup Overlay Gate:** Single-view isometric overlay has ray ambiguity. Before `HC-1`, verify: (1) `OverviewIso` Macro + Micro 2× `overlay_compare.py` on every closeup zone, (2) True-3D `TopDown90` (`spatial-audit-after.png`), and (3) rotated close-ups of elevation junctions.

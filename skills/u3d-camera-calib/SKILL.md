---
name: u3d-camera-calib
description: "Specialized Stage 1 camera & spatial calibration skill (called by u3d-level-layout): clarify blurry refs (Template 1), solve exact ortho/perspective homography and multi-tier elevationTiers (world3d) via rectify_ground_plane.py, verify per-tier ground-contact anchors (anchor-check.png), and pass the Tri-View Overlay Gate (overlay_compare.py)."
---

# Camera Calibration, Multi-Tier Elevation Anchors & Tri-View Overlay Gate

Execute the mathematical measurement, per-tier elevation triangulation, and Tri-View direct-overlay verification for [u3d-level-layout](../u3d-level-layout/SKILL.md) with **0% AI top-down hallucination** and **zero legacy 2D Tilemap dependency**. (For terrain mask extraction, 4-layer sculpting/painting, cliff anti-stretching, and shaders, delegate to [u3d-terrain-craft](../u3d-terrain-craft/SKILL.md).)

Read [camera & spatial calibration guide](references/camera-and-spatial-calibration.md) and [layout-and-unity-cli-lessons.md](../../lessons/layout-and-unity-cli-lessons.md) (`L-LAY-01..04`) for exact JSON schemas and relief-shift math.

## 5 Mandatory Calibration Rules

1. **Clarify Blurry Overview Zones First (Template 1):** If target buildings occupy `< 100 px` in the overview ref, crop with `<kit>/scripts/python/crop_ref.py` and run Template 1 (`0%` layout change) before measuring footprints or choosing assets.
2. **Solve Projection Mathematically (`rectify_ground_plane.py`):** Classify the ref as `ortho_3pt` / `ortho_camera` or `perspective_4pt` (3×3 Homography), align world `+X / +Z` directly to the dominant courtyard/street grid (Manhattan `0° / 90°`), and verify `reprojectionErrorPx < 1.5 px` on `<level>-rectified-ground.png`. Never guess elevation angles (e.g. assuming `30°` when true isometric is `35.26°`).
3. **Estimate Multi-Tier Terrain Elevations (`elevationTiers`) & Emit True-3D `"world3d"` Anchors (`L-LAY-03`):** On terraced/stepped maps, **NEVER** project lower or higher terraces onto a single flat `Y = 0` plane! Triangulate each tier's `Δy` via **3 cross-checks**: (a) stair step count `N × 0.17 m`, (b) vertical cliff/quay wall pixels `Δv / (ppm · cos φ)`, and (c) inverse architectural axis lock `Δy = -ΔX_split / (cot φ · sin az)`. Declare `elevationTiers` + per-anchor `tierId`/`groundY` in `ground-anchors.json` so `rectify_ground_plane.py` outputs **True 3D World `(X, Z, groundY)`** (`"coordinateSpace": "world3d"`). Never store screen-projected `(x0, z0)` in `placement-catalog.json` or hack C# `ToWorldCompensated` on buildings/walls!
4. **Pick Strictly at Tier Ground Contact (Never Roofs):** Roofs of height `H` above their tier shift diagonally by `H · cot(φ)`. Pick plinth bases, stair feet, wall-meets-ground seams, and tree trunks, visually inspect `anchor-check.png` (`0` points on roofs, cyan `Y=±X` tags on non-zero tiers), and measure height `H` separately via `heightBaseUV → heightTopUV`.
5. **Break Isometric Ray Ambiguity (`Tri-View Overlay Gate`):** Single-view isometric `overlay_compare.py` has **ray ambiguity** — wrong `(X, Y, Z)` sliding along the view ray still looks `100%` aligned! Always verify **3 independent views** before `HC-1`: (1) `OverviewIso` Macro + 2× Micro `overlay_compare.py`, (2) True-3D `TopDown90` (`spatial-audit-after.png`), and (3) a rotated close-up **Elevation-Junction Angle** proving unbroken axes, stairs, and perimeter walls across terrain steps.

---
name: u3d-level-layout
description: "Stage 1 level-layout orchestrator for both Mode A (Greenfield URP) and Mode B (Existing Library-First BIRP/URP) purely from visual refs (zero legacy 2D Tilemaps): routes camera & elevationTiers (world3d) to u3d-camera-calib, Gate 2.5 architectural plausibility solving to u3d-spatial-architecture, terrain crafting to u3d-terrain-craft, and enforces Tri-View Overlay Gate + HC-1 approval."
---

# Unity Level Layout (Stage 1 Orchestrator)

Convert oblique references or isometric minimaps into mathematically calibrated Unity 6 layouts and 4-layer Terrains purely from visual refs — do not read legacy 2D `*_Tilemap` prefabs and do not ask image generators to redraw the visible core top-down for measurement.

Store per-scene layout JSONs in `Assets/_AI_Generated/Maps/<sceneId>/Data/` (or `Assets/Data/Layout/` on single-map Type A) and builders in `AgentBuilders/scenes/<sceneId>/`. See [REF_TO_LEVEL_PIPELINE.md](../../docs/REF_TO_LEVEL_PIPELINE.md) as needed, and load each specialized child skill only during its gate.

## Stage 1 Gate Sequence (Mode A & Mode B)

| Gate | Objective | Specialized Skill | Exit Gate |
| :--- | :--- | :--- | :--- |
| **Gate 1 — Clarify** | Sharpen blurry regions (`< 100 px` buildings) via `crop_ref.py` + Template 1 (0% layout change) | [u3d-camera-calib](../u3d-camera-calib/SKILL.md) | Crop vs. clarified verified |
| **Gate 2 — Calibrate (`world3d`)** | Solve `ortho_3pt` / `perspective_4pt` (`rectify_ground_plane.py`), triangulate `elevationTiers`, pick per-tier ground-contact anchors (`anchor-check.png`) on Manhattan `0°/90°` grid → `"coordinateSpace": "world3d"` `placement-catalog.json` | [u3d-camera-calib](../u3d-camera-calib/SKILL.md) | `reprojectionErrorPx < 1.5 px`; 0 roof picks |
| **Gate 2.5 — Spatial Solve** | Remove pixel jitter and run architectural plausibility + frontage audits via `spatial_layout_solver.py` | [u3d-spatial-architecture](../u3d-spatial-architecture/SKILL.md) | `spatial-audit.png` `passed: true`, 0 errors (`drift <= 2.2 m`) |
| **Gate 3 — Terrain & Graybox** | Extract biome/palette mask (`rectified_to_terrain_mask.py`), sculpt pads (`floorY - 0.03 m`) first → paint `<= 4` layers second, place `W×D×H` Graybox proxies at True-3D coords with front-axis bars | [u3d-terrain-craft](../u3d-terrain-craft/SKILL.md) | Grounded pads; 0 bare steep cliffs; True-3D locked |
| **Gate 4 — Tri-View Overlay (`HC-1`)** | Break isometric ray ambiguity across: (1) Macro + Micro 2× `overlay_compare.py`, (2) True-3D `TopDown90`, (3) rotated Elevation-Junction close-up | [u3d-camera-calib](../u3d-camera-calib/SKILL.md) | All 3 views locked + `VerifySceneGeometry` `0` err → **STOP at `HC-1`** |

## Anti-Compression & Fail-Closed Macro Rules (Mandatory)

- **Fail-Closed Ref Requirement:** Never invent coordinates, hand-code fake ponds/islands, or skip `rectify_ground_plane.py`, `rectified_to_terrain_mask.py`, or `overlay_compare.py` when ref images are missing on disk — return `status: "blocked"` until refs exist in `artifacts/references/<sceneId>/`. Before `HC-1`, emit `rectified-ground.png`, `anchor-check.png`, `terrain-mask-preview.png`, `overlay-macro-overview.png`, and `tri-view-gate-sheet.png`.
- **Full-Map Span (`>= 75%`) & Compound Masses:** Spread zones, loops, and clearings across `75–85%` of playable terrain; preserve multi-wing silhouettes (dual halls, U/L-galleries, 2-tier terraces, diamond/lotus bridge decks).
- **Connected Loops & Dense Forest Walls:** Keep every secondary loop, footbridge, and door connected (`0` dead-end stubs); frame narrow channels with dense overlapping canopy walls & accent trees within mobile LOD0/instancing budgets.

## Mode B Notes

- Pair Gate 3/5 with [u3d-asset-library-ops](../u3d-asset-library-ops/SKILL.md) (Design-First read-only placement via `LevelAssemblyTools.cs`; no premature optimization).
- Resolve all `(x, z)` and `yawDeg` drift during Graybox before updating `production-plan.md` and requesting `HC-1` approval.

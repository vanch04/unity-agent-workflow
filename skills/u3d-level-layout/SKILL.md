---
name: u3d-level-layout
description: "Stage 1 level-layout orchestrator for both Mode A (Greenfield URP) and Mode B (Existing Library-First BIRP/URP) purely from visual refs (zero legacy 2D Tilemaps): routes camera & elevationTiers (world3d) to u3d-camera-calib, Gate 2.5 architectural plausibility solving to u3d-spatial-architecture, terrain crafting to u3d-terrain-craft, and enforces Tri-View Overlay Gate + HC-1 approval."
---

# Unity Level Layout (Stage 1 Orchestrator)

Convert oblique scene references OR large-map isometric minimaps into mathematically calibrated Unity 6 layouts and 4-layer Terrains — **NEVER rely on legacy 2D `*_Tilemap` prefabs** and **NEVER let an image generator redraw the visible core top-down for measurement**.

Read [project structure rules](../../docs/PROJECT_STRUCTURE_RULES.md) and [ref-to-level pipeline](../../docs/REF_TO_LEVEL_PIPELINE.md) as needed. Keep per-scene layout JSONs in `Assets/_AI_Generated/Maps/<sceneId>/Data/` (or `Assets/Data/Layout/` in single-map greenfield), builders in `AgentBuilders/scenes/<sceneId>/`, and **load each specialized child skill ONLY when executing its gate**.

## Delegated Stage 1 Pipeline (Mode A & Mode B)

| Gate | Objective | Load Specialized Skill | Hard Exit Condition |
| :--- | :--- | :--- | :--- |
| **Gate 1 — Ref Clarification** | Sharpen blurry overview zones (`< 100 px` buildings) via `crop_ref.py` + Template 1 (`0%` layout change) | [u3d-camera-calib](../u3d-camera-calib/SKILL.md) | `crop` vs `clarified` visually verified |
| **Gate 2 — Math Calib, Elevation Tiers & True-3D Anchors** | Solve `ortho_3pt`/`perspective_4pt` (`rectify_ground_plane.py`), triangulate `elevationTiers` (`steps` + `cliff px` + `axis lock`), verify per-tier ground-contact picks (`anchor-check.png`) on Manhattan `0°/90°` grid → True-3D `"coordinateSpace": "world3d"` `placement-catalog.json` | [u3d-camera-calib](../u3d-camera-calib/SKILL.md) | `reprojectionErrorPx < 1.5 px`; `0` points on roofs; per-tier `groundY` locked |
| **Gate 2.5 — Spatial Architecture & Plausibility Solve** | Remove blurry-ref micro-jitter (`0.5–1.5 m`) AND run automated **Common-Sense Plausibility Audits** (`SUSPECT_SPLIT_AXIS`, `WALL_STEP_JOG`, `ENCLOSURE_ASYMMETRY`, `STAIR_SLOPE_IMPLAUSIBLE`, zero `CATALOG_MIXES_SCREEN_RELIEF`) + 5-question human sanity review via `spatial_layout_solver.py` | [u3d-spatial-architecture](../u3d-spatial-architecture/SKILL.md) | `spatial-audit.png` `passed: true`, `0` errors (`drift <= 2.2 m`) |
| **Gate 3 — Style-Aware Terrain & Graybox** | Extract biome/palette terrain mask (`rectified_to_terrain_mask.py`), Sculpt plateaus (`floorY - 0.03 m`, `SmoothStepEdge`) FIRST → Paint `<= 4` `TerrainLayer`s SECOND (ref-extracted PBR for Final, cliff rock/wall dressing `> 40°`), and place exact `W×D×H` Graybox proxies directly at True-3D `(x, baseRefY + yOffset, z)` with locked front-axis bars | [u3d-terrain-craft](../u3d-terrain-craft/SKILL.md) | Zero floating pads; zero stretched bare cliffs; True-3D coords locked |
| **Gate 4 — Tri-View Overlay Gate (`HC-1`)** | Break isometric ray ambiguity: verify (1) Macro + Micro 2× `overlay_compare.py`, (2) True-3D `TopDown90` (`spatial-audit.png`), AND (3) rotated close-up **Elevation-Junction** capture. Fix mismatches in `elevationTiers` / `placement-catalog.json` until locked! | [u3d-camera-calib](../u3d-camera-calib/SKILL.md) | All 3 views pass → **STOP at `HC-1`** |

## Mode B Additions & Zero Post-Gate Drift

- **Mode B (Existing Library-First):** Pair Gate 3/5 with [u3d-asset-library-ops](../u3d-asset-library-ops/SKILL.md) to index assets (`IndexAssetLibrary.cs` → `asset-library-summary.json`), filter candidates offline via `query_asset_catalog.py`, and clone into `Assets/_AI_Generated/Shared/Optimized/` with unified bottom-center `Y=0` pivot and canonical front axis before mounting.
- **Zero Post-Gate Drift Rule:** Fix all footprint `(x, z)` and `yawDeg` errors inside the Graybox loop. **NEVER** alter coordinates or rotations when swapping Graybox to Final Prefabs without re-running BOTH Macro & Micro `overlay_compare.py`!
- **Mandatory `HC-1` Stop:** Present Macro + Micro overlay sheets and `spatial-audit.png`, update `docs/scenes/<sceneId>/production-plan.md` (or `docs/studies/<map>-production-plan.md`), and **WAIT for explicit user approval** before starting Stage 2 assets or Stage 3 assembly.

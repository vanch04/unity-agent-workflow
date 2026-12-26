# Tier 3 Lessons — Level Layout, Spatial Solving, Orientation & Seams (`L-LAY-01..11`)

> On-demand reference for Stage 1 layout (`u3d-level-layout`, `u3d-camera-calib`, `u3d-spatial-architecture`) and Stage 3 assembly (`u3d-world-expansion`).

## `L-LAY-01` — Pure-Image Calibration (Zero Legacy 2D Tilemaps)
- **Cause:** Tracing hallucinated AI top-downs, reading legacy `*_Tilemap` prefabs, or ignoring oblique relief shift causes 2–6 m layout drift and `3°–5°` skew.
- **Fix:** Solve `ortho_3pt`/`perspective_4pt` via `rectify_ground_plane.py`, pick ground-contact anchors (`anchor-check.png`), snap Manhattan structures (`0°/90°`), extract masks via `rectified_to_terrain_mask.py`, and verify with `overlay_compare.py`.
- **Check:** Direct-Overlay 50/50 + Sobel edges lock landmarks within `<= 2 px`.

## `L-LAY-02` — Gate 2.5 Spatial Constraint Solving Catches Micro-Layout Flaws
- **Cause:** Raw pixel anchors carry `0.5–2.0 m` noise, causing close-up overlaps, skewed wings, or dangling wall corners.
- **Fix:** Run `spatial_layout_solver.py` with axial symmetry, bilateral mirrors, `>= 1.70 m` circulation, and flush 90° junctions until `audit.passed == true` (`0` errors).
- **Check:** `spatial-audit-after.png` shows zero red overlap/gap markers and aligned symmetry axes.

## `L-LAY-03` — Multi-Tier Elevation Parallax & Isometric Ray Ambiguity
- **Cause:** Projecting non-zero terrain tiers onto `Y = 0` or hacking C# screen-offset shifts aligns single-view `OverviewIso` along the view ray while shifting buildings `1–5 m` sideways in True-3D `TopDown90`.
- **Fix:** Triangulate each tier's `groundY` (stair count `N×0.17 m`, cliff pixels, inverse axis lock), emit True-3D `"coordinateSpace": "world3d"`, and verify 3 independent views (`OverviewIso` + `TopDown90` + rotated elevation-junction close-up).
- **Check:** Unbroken axis in `TopDown90` and flush stairs/walls in rotated close-ups.

## `L-LAY-04` — Common-Sense Plausibility Beats Blind Pixel Trust
- **Cause:** Treating noisy pixel picks across a step as two separate axes passes mechanical solvers while looking obviously broken to humans.
- **Fix:** Run `spatial_layout_solver.py --calib` so Plausibility Audits (`SUSPECT_SPLIT_AXIS`, `WALL_STEP_JOG`, `CATALOG_MIXES_SCREEN_RELIEF`, `ENCLOSURE_ASYMMETRY`, `STAIR_SLOPE_IMPLAUSIBLE`) block contradictory plans, paired with human review of `spatial-audit.png`.
- **Check:** Zero unexcused plausibility errors and balanced gate enclosures.

## `L-LAY-05` — High-Res Closeup Anchors, Foreground-Wall Occlusion & Gate Clearance
- **Cause:** Picking dense clusters or tall towers on low-res overview (`~10 px/m`) misses foreground wall coping running across a tower base, slicing walls through towers or choking front avenues (`< 4.5 m`).
- **Fix:** Measure tight clusters, ridge axes, and wall-vs-tower occlusion directly on high-res closeup refs, run Micro `overlay_compare.py` on every closeup zone, and enforce `BUILDING_WALL_INTERSECTION == 0`, `HERO_GATE_AVENUE_CHOKED == 0` (`>= 4.5 m`), and `BUILDING_TOO_CLOSE` (`>= 1.2 m`).
- **Check:** Every closeup passes Micro `overlay_compare.py` (`<= 2 px`) with zero wall-building intersections.

## `L-LAY-06` — Road-Graph Connectivity & 2D→3D Decompression
- **Cause:** Canopy-occluded raster masks break roads, and copying flat 2D sprite spacing into 3D cramps walkways and eaves.
- **Fix:** Connect every door, plaza, gate, and dock with vector `roads[]` (Main `5.5–7.5 m`, Secondary `3.8–5.0 m`, Feeders `2.2–3.2 m`) and decompress detached buildings (`>= 2.2–3.5 m` gaps, `>= 1.2–2.0 m` setback). During terrain painting, blend `roads[]` softly only to bridge canopy gaps (`L-TER-07`).
- **Check:** `spatial_layout_solver.py` reports 0 `ROAD_NETWORK_DISCONNECTED`, `DOOR_DISCONNECTED_FROM_ROAD`, or `BUILDING_ON_ROAD`.

## `L-LAY-07` — 4-Angle Turntable Rotation Gate & Z-Up FBX Preservation
- **Cause:** Guessing local axes from one 3/4 thumbnail turns buildings backward, and resetting FBX root `localRotation`/`localScale` flips Z-up Maya/Max assets sideways.
- **Fix:** Wrap source prefabs in grounded `Slot_*` parents preserving native `localRotation`/`localScale` (`LevelAssemblyTools.cs`), and render asymmetric buildings, corners, and docks via `AssetStudyTools.RenderTurntableJson` (`0°/90°/180°/270°` under the map camera) before locking `yawDeg`.
- **Check:** Ref-vs-3D close-ups show 100% matching facing directions and clean outward corners.

## `L-LAY-08` — Modular Wall Solid-Core Pitch, Corners & Slope Alignment
- **Cause:** Spacing walls by full `Renderer.bounds` (inflated by eaves/moss) leaves `10–20 cm` vertical gaps; horizontal placement on slopes creates V-notches.
- **Fix:** Space segments by solid masonry/top-crest width (`LevelAssemblyTools.BuildWallAndFenceChainsJson`), overlap `+2–3 cm` (`>= 20 cm` into gatehouse masonry flanks), alternate `0°/180°` yaw + slight stagger on organic stone walls, sink bases underground at `1:1:1` scale instead of squishing `scaleY`, and align segments to terrain slope (`SampleHeight`).
- **Check:** `VerifySceneGeometry.cs` reports 0 `WALL_SEAM_GAP` / `FLOATING_OBJECT` and close-ups show zero daylight cracks.

## `L-LAY-09` — Closed Yard Fence & Gate Enclosure Circuits
- **Cause:** Placing loose fence segments manually leaves disconnected sticks rotated perpendicular to gates.
- **Fix:** Author each yard as a closed `U`/`L` chain in `walls-fences.json` via `LevelAssemblyTools.BuildWallAndFenceChainsJson`: anchor endpoints flush into house walls, seat gates cleanly in the road-facing span (`>= 1.8 m` walkway), follow terrain slope, and tuck shrubs/props into inner corners.
- **Check:** `VerifySceneGeometry.cs` reports 0 `FENCE_SEAM_GAP` and yards read as coherent enclosed plots.

## `L-LAY-10` — Urban Frontage, Mutual-Facing Rows & Perimeter Backing
- **Cause:** Defaulting all buildings to camera-facing `-Z` turns south-edge houses away from the main street toward perimeter walls, tempting AI to invent fake back-alley roads.
- **Fix:** Enforce urban frontage in `spatial_layout_solver.py` (`DOOR_FACING_PERIMETER_WALL` error, `BUILDING_BACK_TO_MAIN_ROAD` warn): face main streets, keep opposite rows facing each other, orient gate-front rows inward toward the landmark/plaza, and back perimeter houses onto outer walls (zero fake back-alleys).
- **Check:** Zero frontage errors; Graybox cyan front indicators face streets/plazas naturally.

## `L-LAY-11` — Native Prefab Built-In Stairs, Equal Courtyards & Live Container Telemetry
- **Cause:** Adding fabricated stair ramps onto gatehouses that already have built-in entry steps causes double-step collisions; hardcoding guessed hierarchy container names causes live-scene AO/grass scans to silently find 0 anchors.
- **Fix:** Inspect hero gatehouse/building prefabs in 3D before adding stairs or courtyard elevation splits — if built-in steps already bridge front/back thresholds at equal height, keep forecourt and inner courtyard level (blending terrain paving organically instead of a hard box cliff). Always assert `anchorsFound > 0` telemetry when scanning live scene containers.
- **Check:** Flush thresholds with zero double-step collisions and non-zero scan telemetry across all expected container groups.

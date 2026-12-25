# Tier 3 Lessons — Level Layout, Spatial Solving, Orientation & Seams (`L-LAY-01..09`)

> Read during Stage 1 layout (`u3d-level-layout`, `u3d-camera-calib`, `u3d-spatial-architecture`) or Stage 3 assembly (`u3d-world-expansion`). Keep entries crisp (`<= 12 KB` total).

---

## `L-LAY-01` — Pure-Image Calibration & Relief Compensation (Zero Legacy 2D Tilemaps)
- **Symptom:** Level layouts drift 2–6 m, angles skew `3°–5°`, or upper terraces shift off-target.
- **Root Cause:** Tracing hallucinated top-downs, reading legacy `*_Tilemap` prefabs, or ignoring oblique relief shift (`Δy > 0`).
- **Proven Fix:** Solve `ortho_3pt`/`perspective_4pt` homography (`rectify_ground_plane.py`), pick `Y=0` ground-contact anchors (`anchor-check.png`), snap Manhattan structures (`0°/90°`), extract pure-image terrain masks (`rectified_to_terrain_mask.py`), and verify Dual-Scale `overlay_compare.py`.
- **Regression Check:** Direct-Overlay 50/50 + Sobel gate locks landmarks within `<= 2 px` across all elevation tiers.

## `L-LAY-02` — Gate 2.5 Spatial Constraint Solving Catches Micro-Layout Flaws Early
- **Symptom:** Macro overlay looks right yet close-ups reveal buildings clipping ponds, misaligned wings, or dangling corners.
- **Root Cause:** Raw pixel anchors carry `0.5–2.0 m` noise without symmetry/clearance constraints.
- **Proven Fix:** Run `spatial_layout_solver.py` (Gate 2.5) with axial symmetry, bilateral mirrors, `>= 1.70 m` circulation, and flush 90° junctions until `audit.passed == true` (`0` errors).
- **Regression Check:** `spatial-audit-after.png` shows zero red overlap/gap circles and clean symmetry axes.

## `L-LAY-03` — Multi-Tier Elevation Parallax & Single-View Isometric Ray Ambiguity
- **Symptom:** Lower-tier gates/walls shift `1–5 m` sideways in `TopDown90`/Play Mode even when `OverviewIso` aligns.
- **Root Cause:** De-projecting non-zero tiers onto `Y=0`, storing screen-projected `(x0, z0)` with C# offset hacks, and single-view ray ambiguity.
- **Proven Fix:** Triangulate each tier's `groundY` (stair count `N×0.17 m`, cliff pixels, inverse axis lock), emit True-3D `"coordinateSpace": "world3d"`, and verify 3 independent views (`OverviewIso` + `TopDown90` + rotated stair/cliff close-up).
- **Regression Check:** `OverviewIso` `<= 2 px`, `TopDown90` shows ONE unbroken axis, rotated close-up shows flush stairs/walls.

## `L-LAY-04` — Common-Sense Architectural Plausibility Beats Blind Pixel Trust
- **Symptom:** Solver passes mechanically yet humans spot split ceremonial axes or off-center gates in 1 second.
- **Root Cause:** Legalizing noisy pixel picks as split axes without architectural sanity checks.
- **Proven Fix:** Run `spatial_layout_solver.py --calib` so Plausibility Audits (`SUSPECT_SPLIT_AXIS`, `WALL_STEP_JOG`, `CATALOG_MIXES_SCREEN_RELIEF`, `ENCLOSURE_ASYMMETRY`, `STAIR_SLOPE_IMPLAUSIBLE`) block absurd plans, plus complete the 5-question Pre-`HC-1` audit.
- **Regression Check:** `0` unexcused plausibility errors and balanced gate enclosures.

## `L-LAY-05` — High-Res Closeup Anchors, All-Zone Micro Overlays & Hero Gate Clearance
- **Symptom:** Tight clusters look okay on `~10 px/m` macro overview yet closeups/`TopDown90` show rotated boxes, merged eaves, or choked front avenues (`< 4.5 m`).
- **Root Cause:** Picking tight clusters on low-res overview (relief shift `+3–5 m`), merging adjacent structures, and running Micro `overlay_compare.py` on only one zone.
- **Proven Fix:** Measure tight clusters/ridge axes on high-res closeup refs (`25–35 px/m`), run Micro `overlay_compare.py` on every closeup zone, and enforce `HERO_GATE_AVENUE_CHOKED` (`>= 4.5 m`) & `BUILDING_TOO_CLOSE` (`>= 1.2 m`).
- **Regression Check:** Every closeup passes Micro `overlay_compare.py` (`<= 2 px`) with `0` choked-avenue errors.

## `L-LAY-06` — Level-Design Road-Graph Connectivity, Building Frontage & 2D→3D Decompression
- **Symptom:** Dirt roads break under ref tree canopies; houses sit stranded in grass; 3D clusters feel cramped with no room for playable streets/props.
- **Root Cause:** Relying only on canopy-occluded raster masks, omitting vector `roads[]`, and copying tight 2D sprite spacing into 3D without `1.70 m` hero + eave/fence clearance.
- **Proven Fix:** Author connected vector `roads[]` in `placement-catalog.json` (**Main `5.5–7.5 m` → Secondary `3.8–5.0 m` → Frontage Feeders `2.2–3.2 m`**) linking every door, plaza, gate, and dock; decompress detached buildings (`>= 2.2–3.5 m` eave clearance, `>= 1.2–2.0 m` road setback); in terrain painting use `roads[]` softly to bridge canopy breaks without turning outer trails into rigid racetracks (`L-TER-07`).
- **Regression Check:** `spatial_layout_solver.py` passes with `0` `ROAD_NETWORK_DISCONNECTED`, `0` `DOOR_DISCONNECTED_FROM_ROAD`, `0` `BUILDING_ON_ROAD`.

## `L-LAY-07` — 4-Angle Turntable Rotation Gate & Z-Up FBX Transform Preservation
- **Symptom:** Buildings face backwards, wall/border corners stick stubs inward, or Z-up Maya/Max FBX towers (`270° X`, `100×` scale) index sideways (`2.3 m` vs `6.0 m`).
- **Root Cause:** Guessing local axes from a single 3/4 thumbnail, or clobbering native FBX `localRotation`/`localScale` with `Quaternion.identity` / `Vector3.one`.
- **Proven Fix:** Preserve native FBX root transforms inside a grounded `Slot_*` wrapper (`LevelAssemblyTools.cs` & `IndexAssetLibrary.cs`), and verify asymmetric buildings, corners, and docks on a 4-angle turntable (`0°/90°/180°/270°`) before locking `yawDeg`.
- **Regression Check:** Ref-vs-3D close-ups confirm `100%` matching orientations and `0` backward corners/stubs.

## `L-LAY-08` — Modular Wall Solid-Core Pitch, Centerline Corners & Slope Alignment
- **Symptom:** Tiled walls show `10–20 cm` vertical cracks at joints/corners/gate flanks, or mossy stone walls show `40–65 cm` V-notches and stair-steps on sloped terrain.
- **Root Cause:** Spacing walls by full `Renderer.bounds` (inflated by moss/eaves or wider buried bases), stopping at roof eaves instead of solid side walls, and placing sloped segments horizontally.
- **Proven Fix:** Measure solid masonry width (or top-crest width on tapered stone walls) for segment pitch (`LevelAssemblyTools.BuildWallAndFenceChainsJson`), overlap `+2–3 cm` between segments (`>= 20 cm` into gatehouse masonry flanks), alternate `0°/180°` yaw + `±2 cm` perpendicular stagger on organic stone walls, keep uniform `1:1:1` scale (sink underground instead of squishing `scaleY`), and align each segment to 3D terrain slope (`SampleHeight`).
- **Regression Check:** `VerifySceneGeometry.cs` reports `0` `WALL_SEAM_GAP` / `FLOATING_OBJECT`, and close-ups show `0 mm` daylight cracks.

## `L-LAY-09` — Purposeful Yard Fence & Gate Enclosure Circuits
- **Symptom:** Bamboo/wood yard fences and cottage gates look like disconnected sticks rotated perpendicular to the gate with no coherent yard boundary.
- **Root Cause:** Mixing inconsistent native axes (`Z` vs `X`) and placing individual fence sticks manually instead of solving a closed enclosure circuit.
- **Proven Fix:** Author each yard as a declarative closed `U`/`L` chain in `walls-fences.json` via `LevelAssemblyTools.BuildWallAndFenceChainsJson`: anchor endpoints flush into house walls/corners (zero floating ends), integrate gates into the road-facing span (`>= 1.8 m` walkway to doorway), follow terrain slope, and tuck story props + shrubs/wildflowers cleanly into inner fence corners.
- **Regression Check:** `VerifySceneGeometry.cs` reports `0` `FENCE_SEAM_GAP`, and close-ups show natural enclosed yards with clear walkways.

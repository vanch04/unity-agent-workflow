# Tier 3 Lessons — Architectural Mesh, Compound Roofs & UV Craft (`L-MESH-01..12`)

> On-demand reference for `u3d-mesh-architecture`. Style-specific ornaments/motifs live in `lessons/arch-styles/<style>.md`.

## `L-MESH-01` — Interior / Buried Roof Fascia Slicing Adjacent Roofs
- **Cause:** Floating upper eaves above lower valleys and emitting full perimeter fascia quads on buried edges.
- **Fix:** Seat upper roof edges cleanly below intersecting valleys and gate fascia quads with per-edge flags (`addFrontFascia` / `addRearFascia`) so buried edges emit no fascia.
- **Check:** Porch/valley junctions and rear elevations show zero fascia bars slicing neighboring roofs.

## `L-MESH-02` — Bilateral Gable Symmetry & 45° Valley-Mitered T-Junctions
- **Cause:** Shortening one gable slope to dodge an adjacent wing (`innerSpan != outerSpan`) or dropping straight rectangular transverse roofs between perpendicular wings.
- **Fix:** Keep paired gable slopes 100% symmetric (`leftSpan == rightSpan`, matching pitch/sag). Taper T-junction transverse roofs along the 45° valley plane (`halfW(t) = Lerp(ridgeHalfW, eaveHalfW, t)`) so ridges bury `15–25 cm` inside wing slopes with world-axis tile UVs.
- **Check:** Valleys are watertight with symmetric gables and zero sky slits.

## `L-MESH-03` — Multi-Segment Curved Soffits & Surface-Sampled Attachments (`Pt(u, t)`)
- **Cause:** Bridging curved undersides with a single flat chord quad (tearing dark triangular flaps below concave eaves) or placing rafters/brackets at fixed `Y`.
- **Fix:** Step underside soffits across every `vSegs` station (`Pt(s, t_j, -thick)`) and sample rafters, brackets, and fascia directly from `Pt(u, t)` along the interior eave span.
- **Check:** Low-angle corner close-ups show clean curved soffits and zero floating rafters/brackets.

## `L-MESH-04` — Continuous Swept Eave Tips & Sculpted Ornaments Over Blunt Stubs
- **Cause:** Appending untapered rectangular corner sticks or primitive cones/pyramids instead of continuous profiles and style-authentic details.
- **Fix:** Sweep corner eave tips as a continuous 2–3 segment tapering curve from the eave slope to the curled tip; derive gable pendants and ridge ornaments from `lessons/arch-styles/<style>.md` within the LOD0 budget.
- **Check:** Corner and gable close-ups read as sculpted silhouettes with zero disconnected blocks.

## `L-MESH-05` — World-Meter Planar Masonry UVs
- **Cause:** Mapping fixed `[0..1]` UV intervals onto plinths, stair treads/risers, and sloped kerbs of varying physical dimensions.
- **Fix:** Project all stone/masonry faces in uniform world meters (`u = along * uvPerMeter`, `v = heightOrDepth * uvPerMeter`, using true `p.y` on sloped kerbs) on dedicated square masonry textures.
- **Check:** Plinths, steps, and kerbs share uniform 1:1 brick/stone proportions with zero diagonal shear.

## `L-MESH-06` — Unity 6 GPU-Safe In-Place Mesh Baking & Prefab Hygiene
- **Cause:** Calling `DeleteAsset`+`CreateAsset` (breaks Prefab GUIDs), setting deprecated `OccluderStatic` (`CS0618` in Unity `6000.7`), or parenting Study ground slabs inside Prefabs.
- **Fix:** Update existing meshes in place (`existing.Clear()` → buffers + per-submesh `SetTriangles` → `RecalculateTangents/Bounds` → `UploadMeshData(false)` → `SetDirty`), use `BatchingStatic | ReflectionProbeStatic | ContributeGI`, and keep Study helpers outside Prefabs.
- **Check:** `script run` reports 0 diagnostics and `AssetStudyTools.AuditPrefabGeometryJson` returns `passed: true`.

## `L-MESH-07` — World-Parallel Roof Tile UVs & Curve-Matched Gable Pediments
- **Cause:** Mapping uniform `u ∈ [0..1]` across trapezoidal/hipped roof quads (causes diagonal GPU S-waviness) or placing straight triangle pediments beneath concave eaves.
- **Fix:** Derive roof tile `U` from world `X/Z` (`(p.x + halfW) * colsPerMeter`); keep straight gables level (`gableEndLift = 0`) with multi-segment curve-matched pediments seated `~5 cm` inside the roof slab.
- **Check:** Hipped roof tiles run straight and parallel; gable verges show 0 mm daylight gaps.

## `L-MESH-08` — 2.5D Extruded Ornament Bevel UVs & Concave-Safe Contours
- **Cause:** Repeating front/back border UVs across extruded thickness (barcode striping) or dropping concave (reflex) contour vertices during polygon simplification.
- **Fix:** Assign extruded side rims a matching tileable trim material with arc-length × thickness UVs (`v ∈ [0.24..0.76]`), inset front/back face UVs `3–5%` toward centroid, and preserve reflex vertices (`image_to_pbr.py --contour-out`).
- **Check:** 3/4 and 90° side close-ups show clean textured bevel rims with zero striping or `#808080` backdrop bleed.

## `L-MESH-09` — Full Hip/Verge Continuity & Motif-Driven Ornamentation
- **Cause:** Stopping hip ridge or gable verge loops 1 segment early above valleys, or improvising ornaments with crude primitives.
- **Fix:** Run every hip ridge and verge rib `100%` (`j = 0..vSegs - 1`) into the intersecting valley; craft ornaments from ref-extracted 2.5D contours and swept curves guided by `lessons/arch-styles/<style>.md`.
- **Check:** Valleys and eave tips show continuous unbroken ridge lines and authentic carved details.

## `L-MESH-10` — Modular Semantic Component Prefabs (No Monolithic Hero Meshes)
- **Cause:** Merging unrelated parts into one multi-submesh `.asset`, preventing artists from editing individual parts, or mirroring parts with negative scale.
- **Fix:** Split multi-part UniqueAssets into single-material semantic child GameObjects with local pivots; reuse symmetric meshes via `rot Y = 180°` (positive scale only). Static Batching + GPU Instancing keep runtime batches identical.
- **Check:** `AssetStudyTools.AuditPrefabGeometryJson` reports single-material semantic children and `negativeScaleNodes: []`.

## `L-MESH-11` — Outward LH Winding, Parallel-Transport Splines & Coplanar Z-Fighting Audit
- **Cause:** Inverted Unity LH winding on custom cylinders/tubes, unstable Frenet frames pinching curved limbs `180°`, missing bottom caps, or flush `0 mm` overlapping quads between adjacent parts.
- **Fix:** Enforce outward LH winding (`invertedTriangles == 0`), use Parallel-Transport Bishop frames on curved tubes, maintain `>= 2 cm` clearance between stacked surfaces (e.g. timber over stone), and verify with `AssetStudyTools.AuditPrefabGeometryJson` + `study-Low.png` underside capture.
- **Check:** `AuditPrefabGeometryJson` reports `invertedTriangles: 0`, `coplanarOverlaps: 0`, and `study-Low.png` shows solid undersides.

## `L-MESH-12` — Blender 5.x Compat, `5–15 mm` Join Overlap, Multires Cage Bake & UV Coverage Gate
- **Cause:** Calling removed `Mesh.use_auto_smooth` or indexing `enabled=False` `Principled BSDF` inputs in Blender 5.x; leaving stale depsgraph after `bmesh` edits; abutting separate architectural parts at exact `0.0 mm` boundaries (visible hairline light leaks); baking Multires normals at wrong subdivision level; or leaving extruded cross-section faces with `0`-area UVs.
- **Fix:** Always use `u3d_blender_lib.mesh_ops` (`safe_shade_smooth`, `set_bsdf_input`, `refresh_depsgraph`, `audit_uv_coverage`) and `uv_bake.bake_multires_normal` (locks `multires.levels = 0` before baking so bake cage == export cage, and restores `use_multires` before `bake.type`). Interpenetrate adjoining non-coplanar parts (columns into plinths, beams into brackets) by `5–15 mm` so no hairline seam leaks light; gate `zeroAreaUvFaces == 0` in `lod-stats.json` and `silhouette IoU >= 0.65` / `aspectRatioDriftPct <= 8%` via `overlay_compare.py --out-metrics` before Blind QA.
- **Check:** `lod-stats.json` reports `uvLayerCount >= 1`, `zeroAreaUvFaces == 0`, and `qa_precheck.py` passes with 0 token retries.

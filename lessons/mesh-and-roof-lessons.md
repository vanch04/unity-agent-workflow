# Tier 3 Lessons — Architectural Mesh, Compound Roofs & UV Craft (`L-MESH-01..18`)

> On-demand reference for `u3d-mesh-architecture`. Style motifs live in `lessons/arch-styles/<style>.md`.

## `L-MESH-01` — Buried Roof Fascia Slicing Adjacent Roofs
- **Fix:** Seat upper eaves cleanly below intersecting valleys; gate fascia quads with per-edge flags (`addFrontFascia`/`addRearFascia`) so buried edges emit zero fascia.

## `L-MESH-02` — Bilateral Gable Symmetry & 45° Valley-Mitered T-Junctions
- **Fix:** Keep paired gables symmetric (`leftSpan == rightSpan`). Taper T-junction transverse roofs along the 45° valley plane (`halfW(t) = Lerp(ridgeHalfW, eaveHalfW, t)`) burying ridges `15–25 cm` inside wing slopes with world-axis tile UVs.

## `L-MESH-03` — Multi-Segment Curved Soffits & `Pt(u, t)` Attachments
- **Fix:** Step underside soffits across every `vSegs` station (`Pt(s, t_j, -thick)`) and sample rafters, brackets, and fascia directly from `Pt(u, t)` — never bridge concave eaves with 1 flat chord quad.

## `L-MESH-04` — Continuous Swept Eave Tips & Sculpted Ornaments
- **Fix:** Sweep corner eave tips as a continuous 2–3 segment tapering curve from eave slope to curled tip; derive gable pendants/ridge finials from `lessons/arch-styles/<style>.md` (no blunt sticks/primitive cones).

## `L-MESH-05` — World-Meter Planar Masonry UVs
- **Fix:** Project all stone/masonry faces in uniform world meters (`u = along * uvPerMeter`, `v = heightOrDepth * uvPerMeter`, using true `p.y` on sloped kerbs) on dedicated square masonry textures (zero diagonal shear).

## `L-MESH-06` — Unity 6 GPU-Safe In-Place Mesh Baking & Prefab Hygiene
- **Fix:** Update meshes in place (`existing.Clear()` → buffers + `SetTriangles` → `RecalculateTangents/Bounds` → `UploadMeshData(false)` → `SetDirty`) to preserve Prefab GUIDs; use `BatchingStatic | ReflectionProbeStatic | ContributeGI` (never deprecated `OccluderStatic`); keep Study slabs outside Prefabs.

## `L-MESH-07` — World-Parallel Roof Tile UVs & Curve-Matched Gable Pediments
- **Fix:** Derive roof tile `U` from world `X/Z` (`(p.x + halfW) * colsPerMeter`); keep straight gables level (`gableEndLift = 0`) with multi-segment curve-matched pediments seated `~5 cm` inside the roof slab.

## `L-MESH-08` — 2.5D Extruded Ornament Bevel UVs & Concave-Safe Contours
- **Fix:** Give extruded rims a tileable trim material with arc-length × thickness UVs (`v ∈ [0.24..0.76]`), inset front/back UVs `3–5%` toward centroid, and preserve reflex vertices (`image_to_pbr.py --contour-out`).

## `L-MESH-09` — Full Hip/Verge Continuity & Motif-Driven Ornamentation
- **Fix:** Run every hip ridge and verge rib `100%` (`j = 0..vSegs - 1`) into intersecting valleys; build ornaments from ref-extracted 2.5D contours and swept curves.

## `L-MESH-10` — Modular Semantic Component Prefabs (Positive Scale Only)
- **Fix:** Split multi-part UniqueAssets into clean semantic child GameObjects with local pivots; mirror via `rot Y = 180°` (zero negative scales). Verify `negativeScaleNodes: []` in `AuditPrefabGeometryJson`.

## `L-MESH-11` — Outward LH Winding, Bishop Splines & Coplanar Z-Fighting Audit
- **Fix:** Enforce outward LH winding (`invertedTriangles == 0`), Parallel-Transport Bishop frames on curved tubes, `>= 2 cm` clearance on stacked surfaces, and solid undersides verified in `study-Low.png`.

## `L-MESH-12` — Blender 5.x Compat, `5–15 mm` Joins, Multires Bake & UV Gate
- **Fix:** Use `u3d_blender_lib.mesh_ops` (`safe_shade_smooth`, `set_bsdf_input`, `refresh_depsgraph`, `audit_uv_coverage`) and `uv_bake.bake_multires_normal` (`levels=0`, restore `use_multires` before `bake.type`). Overlap non-coplanar joins `5–15 mm`; gate `zeroAreaUvFaces == 0`, `IoU >= 0.65`, `aspectRatioDriftPct <= 8%`.

## `L-MESH-13` — Pre-UV Texture Inspection, Parametric Slope UVs & Trim Bands
- **Fix:** Inspect every `_BaseMap` PNG before UV authoring (`Tileable`, `TrimSheet v_band`, `FramedCutout`, `BakedAtlas`). Reuse `u3d_blender_lib.arch_primitives` (`add_gable/shed/cupola_thatch_roof`, `add_bishop_tube(v_band=..., uv_along_u=True)`, `add_framed_panel`, `make_textured_preview_material`). Cap thatch `_MossStrength <= 0.30`.

## `L-MESH-14` — Semantic LOD1/LOD2 Construction & Post-Build Token Hygiene
- **Fix:** Never blind-decimate LOD2 (collapses columns/balustrades and spikes eaves). Strip interior props/icicles/fine lattice first; keep solid low-poly plinth, intact columns, and simplified roof shells with protected UV seams & weighted normals. Keep Blender script `< 350` lines; pass `--skip-bake` when 2K PBR maps already passed; inspect composite sheets only; combine Unity packaging + ASTC + `AuditPrefabGeometryJson` + `CaptureStudySheetJson` in 1 call.

## `L-MESH-15` — Closed Concave Soffits, Safe AO Margin, Matte BIRP & `+Z` Forward
- **Fix:** Cap hip-ridge curl to a low-slung concave arc and seal soffits/fascia tightly against the drum (0 sky gaps). Unify outward normals/caps on stair cheek stringers, keep `>= 4–8 px` UV padding at 2K, and clamp AO bake distance (0 floor/tabletop speckles). In BIRP `Standard` `_MetallicGlossMap` (`R=Metallic`, `A=1-Roughness`), enforce `R=0` and matte `A <= 0.15` (snow) / `<= 0.25` (stone/timber). Face front entrance toward Unity `+Z`.

## `L-MESH-16` — Multi-LOD Submesh Parity, Trapezoid Roof UVs, Open Clerestory & Clean Overlay
- **Fix:** Sort polygons by `material_index` (slot-0 first) identically across LOD0/1/2 and remap by material name in Unity (`ImportViaMaterialDescription` + `AddRemap`). On tapered roof sectors, scale `U` around `0.5` by true chord width `w(t) = lerp(r_eave, r_top, t)` (0 apex pinching). Cap BIRP snow `_GlossMapScale <= 0.30`, `_BumpScale <= 0.70`, albedo `<= 0.85`. Keep multi-tier lantern drums open (no inner blocker cylinder). Run `overlay_compare.py` on clean Blender ortho `*_front.png`, NEVER Unity `study-Front.png` containing the `1.70 m` mannequin.

## `L-MESH-17` — Turnaround Material Decomposition, Non-Stretched Ridges & Seamless Lathes
- **Fix:** Derive exact per-component material classes from the approved turnaround before texturing. Give hip ridges dedicated dark charcoal ceramic (`RidgeCeramic`) with uniform arc-length UVs (never a narrow roof-tile `v_band`) and seat upper ends `8–12 cm` inside the apex finial. Separate tiled masonry (plinth/stairs) from monolithic carved stone (tables/stools = mortar-free `TableStone`). Build curved stools/tables as 1 continuous lathe profile (`12+` / `10+` segs) with beveled rims (0 mid-belly seams).

## `L-MESH-18` — 1-Atlas 1-Material Custom Shader, Local Box UVs & Snow-Cap Ridge Clearance
- **Fix:** (1) Pack all decomposed `_D/_N/_M` tiles into **1 power-of-2 Atlas** (`2×2` or `4×2` in `2048×1024`), pass `tile_col_row=(col, row)` to `PartBuilder` (`UV0` tiling, `UV1` lightmap, `UV2`/`TEXCOORD2` tile coords), and bind **1 GPU-instanced custom multi-material atlas shader** (e.g., project-local `MultiMatAtlas` shader for BIRP or URP using `frac(uv0)` + half-texel inset + `tex2Dgrad` for 0 mip-bleed seams + per-tile `Metallic`/`Smoothness`/`BumpScale` = **1 Draw Call/LOD**, zero LOD slot swaps). (2) Use `PartBuilder.add_box(..., local_uv=True, rot_uv_90=True)` on rotated beams so wood grain stays strictly longitudinal. (3) Taper `snow_cap` to `0` near hip seams (`|s| -> 1`), embed ridge skirt `-2 cm` into `roof_tile`, and raise ceramic ridge spine `+5..7 cm` above snow across `TOPDOWN`, `ISO`, and `FRONT`.

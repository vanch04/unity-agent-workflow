# Tier 3 Lessons — Architectural Mesh, Compound Roofs & UV Craft (`L-MESH-01..11`)

> Read before authoring or debugging any `AgentBuilders/*.cs` procedural mesh builder (`u3d-mesh-architecture`). Keep entries crisp (`<= 12 KB`).

---

## `L-MESH-01` — Interior / Buried Roof Fascia Slicing Adjacent Roofs
- **Symptom:** Brown/red eave fascia bands slice across neighboring roof tiles at porch (`Bao Sha`) or rear-hall valleys.
- **Root Cause:** Floating upper eaves above lower roof valleys and emitting full perimeter fascia quads on buried edges.
- **Proven Fix:** Bury upper roof edges cleanly below lower roof/valley surfaces and gate fascia quads with `addFrontFascia` / `addRearFascia` flags so buried edges emit zero fascia.
- **Regression Check:** `JunctionB`, `JunctionC`, and `RearOrtho` show `0` fascia bars intersecting tiles.

## `L-MESH-02` — Bilateral Gable Symmetry & 45° Valley-Mitered T-Junctions
- **Symptom:** Side-wing gables look lopsided, or transverse rear roofs leave floating stub gables/notches against perpendicular wings.
- **Root Cause:** Shortening one slope (`innerSpan != outerSpan`) or dropping straight rectangular rear roofs between wings.
- **Proven Fix:** Keep every gable 100% symmetric (`leftSpan == rightSpan`, equal sag). Taper T-junction transverse roofs `halfW(t) = Lerp(ridgeHalfW, eaveHalfW, t)` along the 45° valley plane so ridges bury `15–25 cm` inside wing slopes with world-X tile UVs.
- **Regression Check:** `JunctionC`, `JunctionD`, and `TopDown90` show symmetric gables, watertight valleys, and `0` sky slits.

## `L-MESH-03` — Multi-Segment `vSegs` Curved Soffits & `Pt(u,t)`-Sampled `Chuan` Rafters
- **Symptom:** Dark triangular flaps tear below upturned roof corners; `Chuan` dentil rafters float near corners.
- **Root Cause:** Bridging soffits in 1 flat quad (cutting chord-wise below concave corners) or placing rafters at fixed `Y`.
- **Proven Fix:** Step underside soffits through every `vSegs` station (`Pt(s, t_j, -thick)`), keep verge boards (`0.09–0.11 m`), and place every `Chuan` via `AddChuanRafter(Pt(s, 0.70, -thick-0.035f), Pt(s, 0.94, -thick-0.035f))` inside `s ∈ [-0.84..+0.84]`.
- **Regression Check:** Low-angle `JunctionA` shows `0` torn dark soffit flaps and `0` floating rafters.

## `L-MESH-04` — Sculpted Signature Details (`Qiao Jiao`, `Xuan Yu`, `Zou Shou`) vs. Blunt Sticks
- **Symptom:** Upturned corners show disconnected rectangular sticks; gable apexes look bare/boxy.
- **Root Cause:** Untapered offset corner stubs and omitted classical ornaments.
- **Proven Fix:** Sweep `Qiao Jiao` as a continuous 2–3 segment tapering curve from `t = 0.92 → 1.0 → curled tip`, add carved `Xuan Yu` apex pendants and stylized ridge `Zou Shou` within `<= 6,500` Hero LOD0 tris.
- **Regression Check:** `JunctionA` & `JunctionD` show smooth upturned sweeps and zero blocky stubs.

## `L-MESH-05` — World-Meter Planar Stone UVs (Zero Stretched Plinth / Stair / Kerb Bricks)
- **Symptom:** Ashlar bricks stretch on plinths, squish on risers, or shear diagonally on sloped stair kerbs.
- **Root Cause:** Fixed UV intervals (`0..0.9`) mapped onto faces of different physical lengths or mismatched trim strips.
- **Proven Fix:** Project all stone faces (plinths, treads, risers, sloped kerb top/side/end) in uniform world meters (`u = along * 0.55`, `v = heightOrDepth * 0.55`, using true `p.y * 0.55` on sloped kerbs).
- **Regression Check:** `DetailPortal` & `IsoRefMatch` show uniform square stone grain across plinth, stairs, and kerbs.

## `L-MESH-06` — Unity 6 GPU-Safe In-Place Mesh Baking & Clean Prefab Hygiene
- **Symptom:** Rebuilds break Prefab GUIDs, emit `CS0618` warnings, or bake Study ground planes into Prefabs.
- **Root Cause:** `DeleteAsset`+`CreateAsset`, obsolete `OccluderStatic`, or parenting Study helpers under the Prefab root.
- **Proven Fix:** Update meshes in place (`existing.Clear()` + buffers + `RecalculateTangents/Bounds` + `UploadMeshData(false)` + `SetDirty`), use `BatchingStatic | ReflectionProbeStatic`, and keep `StudyOnly_Y0_GroundBaseline` outside Prefabs.
- **Regression Check:** `script run` reports `0` compile diagnostics, `0` domain reloads, `AuditMobileBudget` PASS.

## `L-MESH-07` — World-Parallel Roof Tile UVs & Curve-Matched Gable Pediments
- **Symptom:** Hipped/trapezoidal roof tiles pinch and bend into wavy S-curves; dark wedges open beneath gable verges.
- **Root Cause:** Uniform `(u0..u1)` on trapezoidal quads causes GPU diagonal UV shear; straight triangle pediments gap under concave roofs.
- **Proven Fix:** Compute roof tile `U` from world position (`(p.x + halfW) * tileColsPerMeter` or `p.z`); keep straight `Xuan Shan` gables level (`gableEndLift = 0`) with multi-segment curve-matched pediments (`y(t) - 0.05 m`).
- **Regression Check:** `JunctionB` & `JunctionD` show straight parallel tile columns and `0.0 mm` verge seams.

## `L-MESH-08` — 2.5D Extruded Ornament Bevel UVs (Zero Barcode Striping / BG Bleed)
- **Symptom:** Extruded 2.5D ornaments (`Chiwen`, `Crest`, `Que Ti`) show barcode stripes (`kẻ kẻ`) and grey edge smudges on side rims.
- **Root Cause:** Reusing identical border UVs across front/back rim edges and decimating concave reflex contour vertices.
- **Proven Fix:** Assign extruded rims a tileable trim material (e.g. `_mGoldRidge`) with arc-length × thickness UVs (`v ∈ [0.24..0.76]`), inset face UVs `3–5%` toward centroid, and **never drop reflex (concave) vertices** when simplifying contours.
- **Regression Check:** 3/4 and 90° side close-ups show clean textured rims with `0` barcode striping or backdrop bleed.

## `L-MESH-09` — Complete Roof Hip/Verge Continuity & Motif-Driven Ornamentation
- **Symptom:** Hip ridges/verges stop short above valleys leaving bare tiles, or ornaments use crude cones/pyramids.
- **Root Cause:** Truncating ridge loops early (`j < vSegs - 1`) and improvising ornaments with primitives.
- **Proven Fix:** Run every hip ridge & verge rib **100% (`j = 0..vSegs - 1`)** into the valley; build ornaments from ref-extracted 2.5D contours and swept curves guided by `lessons/arch-styles/<style>.md`.
- **Regression Check:** All valleys & eave tips show continuous ridge lines and authentic carved motifs.

## `L-MESH-10` — Modular Semantic Component Prefabs (Zero Monolithic Hero Meshes)
- **Symptom:** Artists cannot tweak individual bollards, stairs, railings, boughs, or canopy cards in Unity Hierarchy because the Hero asset is 1 fused multi-submesh `.asset`.
- **Root Cause:** Merging unrelated structural components into a single mesh buffer.
- **Proven Fix:** Split multi-part UniqueAssets into clean **semantic child GameObjects** (`Stone_CheekWall_L/R`, `Wood_PlankDeck`, `Wood_Bollards/Bollard_01..04`, `Trunk_Core`, `Roots_Gnarled`, `Canopy_Foliage`), **1 material per child**, local pivots, reusing symmetric meshes via **`rot Y = 180°` (NEVER negative scale!)**. Static Batching + GPU Instancing keep draw calls identical while preserving 100% editability.
- **Regression Check:** Prefab Hierarchy shows single-material semantic children, `localScale > 0`, zero merged monoliths.

## `L-MESH-11` — Automated LH Outward-Winding, Parallel-Transport Splines & Coplanar Z-Fighting Audit
- **Symptom:** Dock undersides turn invisible (inside-out faces), curved tree boughs pinch `180°`, or timber decks Z-fight against stone sub-bases.
- **Root Cause:** Inverted Unity LH triangle winding in `AddCylinder`/`AddOrganicTube`, missing box bottom faces, unstable Frenet frames, and flush `0 mm` stone-vs-wood coplanar quads.
- **Proven Fix:** Enforce LH outward winding (`AddCylinder` side `(a0,b0,a1)` & `(b0,b1,a1)`; Parallel-Transport Bishop frames on curved splines; 6-face closed boxes -> assert `invertedTriangles == 0` & signed volume `> 0`), run automated `CountCoplanarQuadOverlaps() == 0` (`>= 2 cm` stone-to-wood deck clearance), and capture a mandatory **low underside (`-low`)** Study view before `HC-2`.
- **Regression Check:** Builder JSON reports `invertedTriangles: 0`, `coplanarSameFace: 0`, and Study `-low` proves solid undersides.

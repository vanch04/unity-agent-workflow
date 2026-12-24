# Tier 3 Lessons — Architectural Mesh, Compound Roofs & UV Craft

> Read before authoring or debugging any `AgentBuilders/*.cs` procedural mesh builder (`u3d-mesh-architecture`). Keep entries crisp (`<= 12 KB` total).

---

## `L-MESH-01` — Interior / Buried Roof Fascia Slicing Across Adjacent Roofs
- **Symptom:** A brown/red horizontal eave fascia band slices right across green roof tiles where a higher roof meets a lower porch (`Bao Sha`) or rear connecting hall (`Hậu Cung`), or creates a double-stepped strip in `RearOrtho`.
- **Root Cause:** Building an upper gable roof with its eave floating above the lower roof/valley (`mainEaveY > lowerRoofTopY`) and emitting full perimeter fascia quads on **interior buried edges**.
- **Proven Fix:** Extend the upper roof slope down so its bottom edge buries cleanly **below** the lower roof/porch/rear valley surface, AND add explicit `bool addFrontFascia, bool addRearFascia` flags to suppress fascia strips along edges tucked inside another roof mass.
- **Regression Check:** Zoom `JunctionB_BaoShaPorch`, `JunctionC_WingsAndRear`, and `RearOrtho` — ZERO wooden fascia bands intersecting green tile faces.

## `L-MESH-02` — Bilateral Gable Symmetry & 45° Valley-Mitered T-Junctions
- **Symptom:** Side-wing gables look lopsided, or a transverse rear hall roof leaves floating stub gables / notches against perpendicular side wings.
- **Root Cause:** Shortening one slope (`innerSpan != outerSpan`) to dodge a neighboring roof, or dropping a straight rectangular rear roof between wings with `halfW` narrower than wing ridge separation.
- **Proven Fix:** Keep every gable roof **100% bilaterally symmetric** (`leftSpan == rightSpan`, identical `curveSag` & `gableEndLift`). For transverse roofs meeting perpendicular wings at a T-junction, taper `halfW(t) = Lerp(ridgeHalfW, eaveHalfW, t)` along the 45° valley plane so the ridge buries `15–25 cm` cleanly inside the wing slopes with world-X tile UVs (`(p.x + ridgeHalfW) * tileColsPerMeter`).
- **Regression Check:** Verify `JunctionC_WingsAndRear`, `JunctionD_GableSymmetry`, and `TopDown90` — symmetric triangles, watertight T-junctions, ZERO floating gable ends or sky slits.

## `L-MESH-03` — Multi-Segment `vSegs` Curved Soffits & `Pt(u,t)`-Sampled `Chuan` Rafters
- **Symptom:** Dark triangular flaps tear downward beneath upturned roof corners, and wooden `Chuan` dentil rafters float in mid-air near corners.
- **Root Cause:** Bridging the underside soffit in 1 flat quad from `t=1` straight to `t=0` (cutting chord-wise below a concave upturned corner), or placing rafters at a constant `Y` instead of evaluating the curved roof surface.
- **Proven Fix:** Step underside soffit quads through **every `vSegs` station** (`Pt(s, t_j, -thick)`), keep gable verge boards (`Bo Feng Ban`) at uniform slab thickness (`0.09–0.11 m`), and place every `Chuan` rafter via `AddChuanRafter(Pt(s, 0.70, -thick - 0.035f), Pt(s, 0.94, -thick - 0.035f))` inside `s ∈ [-0.84..+0.84]`.
- **Regression Check:** Zoom `JunctionA_CornerEave` from low-angle below the upturned corner — ZERO torn dark soffit triangles, ZERO floating rafters.

## `L-MESH-04` — Sculpted Signature Details (`Qiao Jiao`, `Xuan Yu`, `Zou Shou`) vs. Blunt Sticks
- **Symptom:** Close-ups of upturned roof corners show an ugly disconnected rectangular stick glued onto the verge edge, and gable apexes look bare/boxy compared to the turnaround.
- **Root Cause:** Modeling corner horns as a single untapered box segment offset with a gap, and omitting signature classical ornaments (`Xuan Yu` gable pendants, `Zou Shou` ridge beasts).
- **Proven Fix:** Build upturned corner horns (`Qiao Jiao`) as a **continuous 2–3 segment curved, smoothly tapering swept rib** starting flush at the penultimate hip/verge joint (`t = 0.92 → 1.0 → curled tip`), add compact carved golden `Xuan Yu` drop pendants at each gable apex, and place stylized miniature golden `Zou Shou` ridge figures along outer diagonal hip ridges (staying within `<= 6,500` Hero LOD0 tris).
- **Regression Check:** Zoom `JunctionD_GableSymmetry` & `JunctionA_CornerEave` — smooth continuous upturned curves, zero disconnected boxy stubs.

## `L-MESH-05` — World-Meter Planar Stone UVs (Zero Stretched Plinth / Stair / Kerb Bricks!)
- **Symptom:** Stone ashlar bricks look visibly stretched horizontally on plinth walls, squished on stair risers, or wildly sheared diagonally on sloped stair kerbs (`SlopedKerb`).
- **Root Cause:** Mapping fixed UV intervals (`V = 0..0.9`) onto faces of vastly different physical lengths (e.g., `0.22 m` flat kerb top vs. `1.83 m` sloped kerb ramp), or mapping a thin trim-sheet strip onto a wide wall with mismatched `uPerMeter`.
- **Proven Fix:** Project ALL tiled stone faces (plinth walls, coping lips, stair risers/treads, and every top/side/end face of `SlopedKerb`) using **uniform world-meter planar coordinates** (`u = worldAlong * scale`, `v = worldHeightOrDepth * scale`, identical `scale ≈ 0.55 tiles/m` on both axes; use true `p.y * scale` on sloped kerb sides instead of `0..0.8`!).
- **Regression Check:** Inspect `DetailPortal` and `IsoRefMatch` close-ups — uniform square ashlar stone grain across plinth, every stair tread/riser, and both sloped kerbs.

## `L-MESH-06` — Unity 6 GPU-Safe In-Place Mesh Baking & Clean Prefab Hygiene
- **Symptom:** Rebuilding a builder breaks Prefab mesh references, triggers `CS0618` warnings, or bakes Study ground planes into the Prefab.
- **Root Cause:** Using `DeleteAsset` + `CreateAsset` (destroying `.meta` GUIDs), using obsolete `StaticEditorFlags.OccluderStatic`, or parenting Study-only helpers under the Prefab root.
- **Proven Fix:** Always update existing meshes in place via `existing.Clear()` + `SetVertices`/`SetNormals`/`SetUVs`/`SetTriangles` + `RecalculateTangents()` + `RecalculateBounds()` + `UploadMeshData(false)` + `EditorUtility.SetDirty`; use `StaticEditorFlags.BatchingStatic | StaticEditorFlags.ReflectionProbeStatic`; keep `StudyOnly_Y0_GroundBaseline` strictly in the Study Scene root, NEVER inside the Prefab.
- **Regression Check:** `script run` reports `0` compile diagnostics, `0` domain reloads, and `AuditMobileBudget` confirms `passed: true` with `0` errors/warnings.

## `L-MESH-07` — World-Coordinate Parallel Roof Tile UVs & Curve-Matched Gable Pediments
- **Symptom:** (a) Glazed barrel tiles on trapezoidal hipped roofs (`Bao Sha` / lower skirt) pinch horizontally near the ridge and bend into wavy S-curves (`uốn éo`) along every quad diagonal; (b) a dark shaded gap or wedge appears beneath a gable verge (`Bo Feng Ban`) where a straight pediment triangle or `Z`-lifted overhang meets a concave curved roof.
- **Root Cause:** (a) Mapping uniform `(u0..u1)` onto tapering trapezoidal quads causes GPU affine triangle-diagonal UV shearing; (b) straight `TriFacing` pediments leave gaps under concave slopes, and lifting gable ends along `Z` (`gableEndLift > 0`) makes the inner soffit plunge down below the front verge.
- **Proven Fix:** (a) Always compute horizontal roof tile `U` directly from **real-world vertex position** (`U = (p.x + halfW) * tileColsPerMeter` on Front/Rear; `U = (p.z + halfD) * tileColsPerMeter` on Left/Right) so every tile column stays razor-straight & parallel; (b) keep straight `Xuan Shan` gables level along `Z` (`gableEndLift = 0`, upward flair ONLY in curved `Qiao Jiao` horns) and build gable pediment infills as multi-segment quads tracking the exact concave roof curve (`y(t) - 0.05 m`).
- **Regression Check:** Zoom `JunctionB_BaoShaPorch` & `JunctionD_GableSymmetry` — razor-straight parallel tile columns with zero S-waviness and 0.0 mm seam gap beneath gable verges.

## `L-MESH-08` — 2.5D Extruded Ornament Bevel UVs (Zero Barcode Striping / Background Bleed!)
- **Symptom:** Extruded 2.5D silhouette ornaments (`Chiwen`, `Crest`, `Que Ti`, wrought-iron signs) show ugly horizontal barcode stripes (`kẻ kẻ`) and grey studio-background smudges along their cut side rim when viewed at 3/4 or side angles.
- **Root Cause:** Assigning identical border UVs (`ua, ua, ub, ub`) to front (`z0`) and back (`z1`) vertices of each extruded rim quad stretches a 1-pixel border sliver (plus anti-aliased `#808080` edge pixels) across the entire extrusion depth!
- **Proven Fix:** Route the extruded side-bevel quads of `ExtrudeContourZ` / `ExtrudeContourX` / `ExtrudeContourPlane` into a clean tileable trim material matching the ornament's body (e.g., `_mGoldRidge` for gilt bronze ornaments) with **real arc-length × thickness planar UVs** (`(arc0 * s, v0)..(arc1 * s, v1)` spanning `v ∈ [0.24..0.76]`), inset front/back face UVs `3–5%` toward the UV centroid, and when simplifying miniature contours **NEVER drop reflex (concave) vertices** (dropping a reflex vertex cuts the chord outward across `#808080` studio backdrop — only decimate short convex vertices inside solid artwork!).
- **Regression Check:** Zoom 3/4 and 90° side-edge close-ups of `Chiwen` & `Crest` — clean textured metallic/carved rim, ZERO horizontal barcode stripes, ZERO grey edge patches.

## `L-MESH-09` — Complete Roof Hip/Verge Continuity & Motif-Driven Ornamentation
- **Symptom:** Diagonal hip ridges or gable verge ribs cut off abruptly one segment above an intersecting roof, leaving raw unfinished bare tiles; or signature classical details (`Zou Shou`, `Qiao Jiao`, `Xuan Yu`) are approximated with crude truncated pyramids/boxes.
- **Root Cause:** Truncating ridge loops early (`if (j < vSegs - 1)`) to avoid minor overlap, and modeling stylistic ornaments with quick geometric primitives instead of ref-extracted 2.5D motifs or smooth swept profiles.
- **Proven Fix:** Always run every roof's golden hip ridge and gable verge rib **100% down (`j = 0..vSegs - 1`)** into the intersecting roof/valley (clean mild tuck beats an unfinished severed rib!); consult the active **Tier-3 Architectural Style Compendium (`lessons/arch-styles/<style>.md`)** and build ornaments from ref-extracted 2.5D carved motifs (`chiwen`, `crest`, `queti`) and seamless swept curves — NEVER bare cones/pyramids!
- **Regression Check:** Zoom all roof valleys (`JunctionB`, `JunctionC`) and eave tips (`JunctionA`, `JunctionD`) — 100% continuous ridge lines from crest to valley and authentic carved stylistic motifs.

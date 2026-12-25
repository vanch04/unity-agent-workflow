---
name: u3d-mesh-architecture
description: "Specialized Stage 2/3 modeling & integration skill (Steps 5-7 of u3d-asset-generation): out-of-Assets C# builders, Mobile 50-85% LOD0 budgets, 10 compound-roof, world-parallel UV, 2.5D trim-rim & Pt(u,t) anti-artifact laws, Unity 6 GPU-safe Mesh baking, Tier A-D LODs, primitive Colliders, Nested Prefabs, CoordBridge, and FBX/glTF import."
---

# Architectural Mesh Craft, Compound Roofs, 2.5D Ornaments & LODs

Execute **Steps 5–7** of [u3d-asset-generation](../u3d-asset-generation/SKILL.md) (and external FBX/glTF/CoordBridge integration) with zero recurring roof, soffit, UV, or ornament artifacts under strict Android Mobile budgets.

Read [compound roof hygiene & LOD matrix](references/compound-roof-and-lod-rules.md), [mesh-and-roof-lessons](../../lessons/mesh-and-roof-lessons.md), and the active style file in `lessons/arch-styles/` before authoring any C# builder; read [external asset integration](references/external-asset-integration.md) for FBX/glTF imports.

## 1. Out-of-Assets Builder & Unity 6 Baking Contract

- Author generators **outside `Assets/`** in `<project>/AgentBuilders/` and run via `unity command script run --project-path <project> --caller plugin --skill u3d-mesh-architecture` (`--dry-run` first) — **0 domain reloads**.
- **GUID-Safe In-Place Mesh Update (`L-MESH-06`):** Never `DeleteAsset` + `CreateAsset` on existing meshes. Update in place via `existing.Clear()` + `SetVertices`/`SetNormals`/`SetUVs`/`SetTriangles` + `RecalculateTangents()` + `RecalculateBounds()` + `UploadMeshData(false)` + `EditorUtility.SetDirty`.
- **Mobile-Smart Budget (`50%–85%` LOD0 Ceiling):** Spend budget ([MOBILE_ASSET_STANDARDS.md](../../docs/MOBILE_ASSET_STANDARDS.md)) on genuine 3D silhouette craft (curved roofs, `dougong`, `chuan`, recessed portals, drum plinths, 2.5D Ear-Clipped ornaments); offload flat repeating grain to `image_to_pbr.py` Normal/Trim Maps.
- **Coordinate System & `CoordBridge`:** Unity is Left-Handed (`+Y` up, `1 unit = 1 m`, canonical front axis locked). Route Right-Handed ports through a tested `CoordBridge` utility with inverted winding.

## 2. Ten Mandatory Anti-Artifact Laws (`L-MESH-01..09`)

1. **Plinth-Locked Elevations & Zero Blind Spots:** Read exact `Y` sub-bands and `W × D × H` from `docs/studies/<slug>.md` (5-View `2A+2B`) — never eyeball heights or omit rear roof ranges/courtyards.
2. **100% Bilateral Gable Symmetry (`L-MESH-02`):** Left/right slopes of one ridge share identical span, pitch, and curvature; resolve intersections along valleys.
3. **Complete Hip/Verge Continuity vs. Interior Fascia (`L-MESH-01`, `L-MESH-09`):** Suppress buried interior fascia slabs so brown bars never slice neighbor tiles; omit corner finials on interior edges; **DO** run every golden hip ridge & gable verge **100% (`j = 0..vSegs - 1`)** into the valley.
4. **Exact Porch Typology & Attic Containment (`L-MESH-01`, `L-MESH-06`):** Match `90° Top-Down` typology; keep attic boxes strictly below valleys (`yTop < minValleyY - 0.15 m`) while seating side-eave walls `3–6 cm` inside roof slabs (zero sky slits!).
5. **Surface-Sampled Curve Attachments (`Pt(u, t)`, `L-MESH-03`):** Step underside `Soffit` across **ALL `vSegs`** (never 1 flat quad!), and anchor every `Chuan`, `Dougong`, fascia & verge to `Pt(u, t)`.
6. **World-Parallel Roof Tile UVs & Curve-Matched Pediments (`L-MESH-07`):** Map trapezoidal/hipped tile `U` directly from **real-world X or Z** (zero pinching/S-waviness!); keep straight gables level (`gableEndLift = 0`) with multi-segment curve-matched pediment infills (`y(t) - 0.05 m`).
7. **World-Meter Planar Masonry UVs (`L-MESH-05`):** Map plinths, stairs, and sloped kerbs uniformly in world meters `(X/Z * s, Y * s)` on a square stone texture.
8. **2.5D Trim-Rim Bevel UVs & Concave-Safe Simplify (`L-MESH-08`):** Route ALL extruded ornament perimeter rims to a tileable trim material (e.g. `_mGoldRidge`) using **cumulative arc-length × thickness UVs** (`v ∈ [0.24..0.76]`), inset face UVs `3–5%` toward centroid, and **NEVER drop reflex (concave) vertices** when simplifying contours.
9. **Style-Driven Carved Ornamentation (`L-MESH-09`):** Consult `lessons/arch-styles/<style>.md`; craft signature motifs from ref-extracted 2.5D contours & seamless flush sweeps — **NEVER** crude cones/pyramids!
10. **Modular Semantic Prefabs, LH Winding & Zero Coplanar Z-Fighting (`L-MESH-10`, `L-MESH-11`):** Decompose multi-part Hero assets into artist-editable single-material semantic child GameObjects (reuse symmetric meshes via `rot Y=180°`, NEVER negative scale!); enforce outward LH winding (`invertedTriangles == 0`, positive signed volume, Parallel-Transport Bishop frames on curved splines), run `CountCoplanarQuadOverlaps() == 0` (`>= 2 cm` stone-vs-wood deck clearance), keep `-0.35..-0.50 m` skirts below `Y=0`, and enforce `>= 0.10 m` structural thickness.

## 3. Complexity-Driven LODs, Colliders & Nested Prefabs

- Bind the shader locked in `<project>/docs/studies/art-direction.md` (`Universal Render Pipeline/Lit` or BIRP `Standard` for PBR/Hand-Painted, custom URP Toon/Cel for `anime_cel_toon`, `URP/SimpleLit` + Vertex Colors for `lowpoly_flat_minimal`, or URP Ink/Watercolor for `ink_wash_painterly`), always with `enableInstancing = true` and ASTC textures (`isReadable = false`, Mipmaps ON). Use explicit `SmoothStepEdge(e0, e1, x)`, never `Mathf.SmoothStep`.
- Generate complexity-driven LODs (**Tier A `< 150`:** 1 tier; **Tier B `150–1,200`:** 2 tiers; **Tier C `> 1,200`:** 3 tiers; **Tier D Foliage:** 3 tiers, LOD2 shadows off — see [compound-roof-and-lod-rules.md](references/compound-roof-and-lod-rules.md)).
- Use primitive `BoxCollider` / `CapsuleCollider` (zero `MeshCollider`), assemble Nested Prefabs with `StaticEditorFlags.BatchingStatic | StaticEditorFlags.ReflectionProbeStatic` & URP Rendering Layer Masks, and **never** bake Study ground slabs into Prefabs.

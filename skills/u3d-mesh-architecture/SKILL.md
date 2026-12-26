---
name: u3d-mesh-architecture
description: "Specialized Stage 2/3 modeling skill (Steps 5-7 of u3d-asset-generation): out-of-Assets C# builders, Mobile 50-85% LOD0 budgets, 10 compound-roof/UV/2.5D-trim/Pt(u,t) laws, Unity 6 GPU-safe Mesh baking, Tier A-D LODs, primitive Colliders, Nested Prefabs, CoordBridge, and FBX/glTF import."
---

# Architectural Mesh Craft, Compound Roofs, 2.5D Ornaments & LODs

Execute **Steps 5–7** of [u3d-asset-generation](../u3d-asset-generation/SKILL.md) (and external FBX/glTF/CoordBridge integration) with zero roof, soffit, UV, or ornament artifacts under Android Mobile budgets.

Read [compound roof hygiene & LOD matrix](references/compound-roof-and-lod-rules.md), [mesh-and-roof-lessons](../../lessons/mesh-and-roof-lessons.md), and the active `lessons/arch-styles/<style>.md` before authoring any C# builder; read [external asset integration](references/external-asset-integration.md) for FBX/glTF imports.

## 1. Out-of-Assets Builder & Unity 6 Baking Contract

- Author generators **outside `Assets/`** in `<project>/AgentBuilders/` and run via `unity command script run --project-path <project> --caller plugin --skill u3d-mesh-architecture` (`--dry-run` first) — **0 domain reloads**.
- **GUID-Safe In-Place Update (`L-MESH-06`):** Never `DeleteAsset` + `CreateAsset` on existing meshes. Update in place: `existing.Clear()` → `SetVertices/Normals/UVs/Triangles` → `RecalculateTangents/Bounds()` → `UploadMeshData(false)` → `EditorUtility.SetDirty`.
- **Mobile-Smart Budget (`50%–85%` LOD0 Ceiling):** Spend budget ([MOBILE_ASSET_STANDARDS.md](../../docs/MOBILE_ASSET_STANDARDS.md)) on real 3D silhouette craft (roofs, brackets/rafters, recessed portals, plinths, 2.5D Ear-Clipped ornaments); offload flat grain to `image_to_pbr.py` Normal/Trim maps.
- **Coordinate System & `CoordBridge`:** Unity is Left-Handed (`+Y` up, `1 unit = 1 m`, canonical front axis locked). Route Right-Handed ports through a tested `CoordBridge` with inverted winding.

## 2. Ten Mandatory Anti-Artifact Laws (`L-MESH-01..11`)

1. **Plinth-Locked Elevations & Zero Blind Spots:** Read exact `Y` sub-bands and `W×D×H` from `docs/studies/<slug>.md` (5-View `2A+2B`); never eyeball heights or omit rear masses/courtyards.
2. **100% Bilateral Gable Symmetry (`L-MESH-02`):** Paired ridge slopes share identical span, pitch, and curvature; resolve intersections along valleys.
3. **Hip/Verge Continuity vs. Interior Fascia (`L-MESH-01`, `L-MESH-09`):** Suppress buried interior fascia slabs and interior corner finials; run every hip ridge & gable verge **100% (`j = 0..vSegs - 1`)** into the valley.
4. **Porch Typology & Attic Containment (`L-MESH-01`, `L-MESH-06`):** Match `90° Top-Down` typology; keep attic boxes below valleys (`yTop < minValleyY - 0.15 m`) and seat side-eave walls `3–6 cm` inside roof slabs (zero sky slits).
5. **Surface-Sampled Attachments (`Pt(u, t)`, `L-MESH-03`):** Step underside `Soffit` across **ALL `vSegs`** (never 1 flat quad) and anchor rafters, brackets, fascia & verges to `Pt(u, t)`.
6. **World-Parallel Roof UVs & Curve-Matched Pediments (`L-MESH-07`):** Map trapezoidal/hipped roof `U` from world `X/Z` (zero S-waviness); keep straight gables level (`gableEndLift = 0`) with curve-matched pediment infills (`y(t) - 0.05 m`).
7. **World-Meter Planar Masonry UVs (`L-MESH-05`):** Map plinths, stairs, and sloped kerbs uniformly in world meters `(X/Z * s, Y * s)` on square stone/wall textures.
8. **2.5D Trim-Rim Bevels & Concave-Safe Simplify (`L-MESH-08`):** Route extruded ornament perimeter rims to a matching tileable trim/ridge material with **arc-length × thickness UVs** (`v ∈ [0.24..0.76]`), inset face UVs `3–5%`, and **never drop concave vertices**.
9. **Style-Driven Ornamentation (`L-MESH-09`):** Follow the active `lessons/arch-styles/<style>.md`; build motifs from ref-extracted 2.5D contours & flush sweeps — **never** bare cones/pyramids.
10. **Modular Prefabs, LH Winding & Zero Z-Fighting (`L-MESH-10`, `L-MESH-11`):** Split multi-part Hero assets into single-material semantic child GameObjects (reuse symmetric meshes via `rot Y=180°`, never negative scale); enforce outward LH winding (`invertedTriangles == 0`, positive volume, Bishop frames), `CountCoplanarQuadOverlaps() == 0` (`>= 2 cm` clearance), `-0.35..-0.50 m` skirts, and `>= 0.10 m` structural thickness.

## 3. Complexity-Driven LODs, Colliders & Nested Prefabs

- Bind the shader locked in `<project>/docs/art-direction.md` (`URP/Lit` or BIRP `Standard` for PBR/Hand-Painted, URP Toon/Cel for `anime_cel_toon`, `URP/SimpleLit` + Vertex Colors for `lowpoly_flat_minimal`, or URP Ink/Watercolor for `ink_wash_painterly`), with `enableInstancing = true` and ASTC textures (`isReadable = false`, Mipmaps ON). Use explicit `SmoothStepEdge(e0, e1, x)`, never `Mathf.SmoothStep`.
- Author complexity-driven LODs (**Tier A `< 150`:** 1 tier; **Tier B `150–1,200`:** 2 tiers; **Tier C `> 1,200`:** 3 tiers; **Tier D Foliage:** 3 tiers, LOD2 shadows off — [compound-roof-and-lod-rules.md](references/compound-roof-and-lod-rules.md)).
- Use primitive `BoxCollider` / `CapsuleCollider` (zero `MeshCollider`), assemble Nested Prefabs (`BatchingStatic | ReflectionProbeStatic`, URP Rendering Layer Masks), and **never** bake Study ground slabs into Prefabs.

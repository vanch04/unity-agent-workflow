---
name: u3d-mesh-architecture
description: "Specialized Stage 2/3 modeling skill (Steps 5-7 of u3d-asset-generation): out-of-Assets C# builders, Mobile 50-85% LOD0 budgets, 10 compound-roof/UV/2.5D-trim/Pt(u,t) laws, Unity 6 GPU-safe Mesh baking, Tier A-D LODs, primitive Colliders, Nested Prefabs, CoordBridge, and FBX/glTF import."
---

# Architectural Mesh Craft, Compound Roofs, 2.5D Ornaments & LODs (`Steps 5–7`)

Execute Steps 5–7 of [u3d-asset-generation](../u3d-asset-generation/SKILL.md) (and external FBX/glTF imports via [external asset integration](references/external-asset-integration.md)). Consult [mesh-and-roof-lessons](../../lessons/mesh-and-roof-lessons.md) (`L-MESH-01..11`) and the active `lessons/arch-styles/<style>.md` when solving geometry defects.

## 1. Builder, Baking & Budget Contract

- **Out-of-Assets C# Builders (`0` Domain Reloads):** Author builders in `<project>/AgentBuilders/` (template: [SampleStudyBuilder.cs](../../packages/com.vanch.u3d-workflow.core/Samples~/Builders/SampleStudyBuilder.cs)), test with `script run --dry-run`, and update meshes GUID-safely in place (`existing.Clear()` → buffers + per-submesh `SetTriangles` → `RecalculateTangents/Bounds` → `UploadMeshData(false)` → `SetDirty`).
- **Mobile-Smart Budget (`50%–85%` LOD0 Ceiling):** Spend triangles ([MOBILE_ASSET_STANDARDS.md](../../docs/MOBILE_ASSET_STANDARDS.md)) on real 3D silhouettes (roof curves, eaves, brackets/rafters, recessed portals, plinths, 2.5D ornaments); offload flat repeating grain/tiles/joints to `image_to_pbr.py` Normal & Trim maps.
- **Coordinate System:** Unity Left-Handed (`+Y` up, `1 unit = 1 m`); route Right-Handed ports through `WorkflowMath` / `CoordBridge` (`com.vanch.u3d-workflow.core`) with inverted winding. Use `WorkflowMath.SmoothStepEdge`, never `Mathf.SmoothStep`.

## 2. Structural & UV Hygiene Principles (`L-MESH-01..11`)

1. **Modular Semantic Prefabs & Clean Winding (`L-MESH-10`, `L-MESH-11`):** Split multi-part assets into single-material semantic child GameObjects (reuse symmetric parts via `rot Y=180°`, never negative scale). Enforce outward LH winding, Parallel-Transport Bishop frames on curved tubes, `>= 2 cm` seam clearance (no coplanar Z-fighting), `-0.35..-0.50 m` subterranean skirts, and `>= 0.10 m` structural thickness. Verify via `AssetStudyTools.AuditPrefabGeometryJson`.
2. **Compound Roof Topology (`L-MESH-01..04`, `L-MESH-09`):** Lock elevations and rear masses from the 5-View (`2A+2B`) blueprint; keep paired gable slopes bilaterally symmetric; suppress buried interior fascia; run every hip ridge & verge rib `100%` into intersecting valleys; keep attic boxes below valleys (`yTop < minValleyY - 0.15 m`); step soffits across all `vSegs` and sample rafters/brackets/fascia from `Pt(u, t)`.
3. **Artifact-Free UVs & 2.5D Ornaments (`L-MESH-05`, `L-MESH-07`, `L-MESH-08`):** Map trapezoidal/hipped roof tile `U` from world `X/Z` (zero S-waviness) and match pediments to roof curve (`gableEndLift = 0`). Project stone plinths/stairs/kerbs in uniform world meters on square masonry textures. Give 2.5D extruded ornament rims a matching tileable trim material with arc-length × thickness UVs, inset face UVs `3–5%`, and follow `lessons/arch-styles/<style>.md` motifs (no bare cones/pyramids).

## 3. Complexity-Driven LODs, Colliders & Prefab Packaging

| Tier | LOD0 Triangles | LOD Setup & Screen Thresholds |
| :--- | :---: | :--- |
| **A (Simple)** | `< 150` | 1 tier: `LOD0 >= 2–3%` → Culled |
| **B (Medium)** | `150 – 1,200` | 2 tiers: `LOD0 >= 22%`, `LOD1 (~45%) >= 3%` → Culled |
| **C (Hero)** | `> 1,200` | 3 tiers: `LOD0 >= 28%`, `LOD1 (~25–40%) >= 10%`, `LOD2 (~10–18%) >= 2%` → Culled |
| **D (Foliage)** | `200 – 2,800` | 3 tiers: `LOD0 >= 28%`, `LOD1 (~45%) >= 10%`, `LOD2 (cross-cards, shadows OFF) >= 2%` |

Build procedural LODs by **part-culling + coarse tessellation** (cull brackets/rafters and coarsen columns/roof curves in `LOD1`, silhouette shell with shadows OFF in `LOD2` — see `SampleStudyBuilder.AttachTieredLodGroup`). Bind the shader locked in `docs/art-direction.md` (`enableInstancing = true`), use primitive Colliders on root, set `BatchingStatic | ReflectionProbeStatic | ContributeGI` (omit deprecated `OccluderStatic`), and keep Study slabs outside Prefabs.

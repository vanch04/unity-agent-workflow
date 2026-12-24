---
name: u3d-world-expansion
description: "Extend a Unity 6 world across adjacent compounds or regions using Additive Scenes, Addressables, Terrain.SetNeighbors seam stitching, LODGroups, and occlusion culling. (For single-region terrain sculpting/painting/shaders, use u3d-terrain-craft.)"
---

# Unity World Expansion

Expand the world one coherent region at a time while preserving scale, reachability, culling efficiency, and clean resource unloading.

Read [project context](../../docs/templates/PROJECT_CONTEXT.template.md), [ref-to-level pipeline](../../docs/REF_TO_LEVEL_PIPELINE.md), [mobile asset standards](../../docs/MOBILE_ASSET_STANDARDS.md), and [region integration](references/region-integration.md). Inspect current camera limits, shadow coverage, NavMesh surfaces, and neighboring Additive Scenes before assuming a new area is reachable or properly lit.

## Multi-Region Terrain Seam Stitching

- Delegate single-region terrain sculpting, 4-layer ref-extracted PBR painting, cliff anti-stretching, and water carving to [u3d-terrain-craft](../u3d-terrain-craft/SKILL.md) (`L-TER-01..06`).
- Across adjacent Additive Regions, lock shared border heightmap & alphamap rows identically, bind `Terrain.SetNeighbors(...)` + `Flush()`, and ground prefabs via `Terrain.SampleHeight` (relying on `-0.35..-0.50 m` plinth skirts).

## Enforce the Region Contract from Region #1

- Author every region in its own **Additive Scene** (`Assets/Scenes/Regions/<Region>.unity` or `Assets/_AI_Generated/Scenes/Regions/<Region>.unity` in Type B repos) with a root `IRegionController` exposing `RegionId`, `WorldBounds`, `LocalOrigin`, `IndependentSeed`, `CameraPresets`, and explicit load/unload hooks.
- Author new regions in real world coordinates (metres, Y up, Left-Handed). Reserve pixel-to-world projection (`CoordBridge.At`) solely for matching historical reference images.
- Build one finished representative section (real materials, colliders, LODs, ground seams) before multiplying compounds across the region.
- Use **independent deterministic seeds per region and compound** so editing one neighborhood never shifts trees, rocks, or props in another.

## Scale culling, memory, and navigation

- Keep static architecture and grouped foliage spatially partitioned for **Occlusion Culling**, **SRP Batcher / GPU Resident Drawer**, and **`LODGroup`** transitions. Avoid giant world-wide static meshes that defeat frustum culling.
- Use **Addressables** when world size warrants async streaming; verify repeated load/unload cycles release region-owned textures/meshes without destroying shared kits.
- Update camera pan/zoom bounds, named landmark presets, directional shadow distance/cascades, wildlife exclusion zones, and `NavMeshSurface` bounds together whenever world extents expand.

Use [u3d-mesh-architecture](../u3d-mesh-architecture/SKILL.md) for new buildings and external imports, [u3d-environment-life](../u3d-environment-life/SKILL.md) for planting and inhabitants, and [u3d-qa-release](../u3d-qa-release/SKILL.md) for integration captures (including away-facing culling evidence).

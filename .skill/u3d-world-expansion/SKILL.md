---
name: u3d-world-expansion
description: "Extend a Unity 6 world with adjacent streets, terrain, compounds, or regions using Additive Scenes, Addressables, LODGroups, and occlusion culling. Use for layout, ground seams, spatial batching, and region lifecycle management."
---

# Unity World Expansion

Expand the world one coherent region at a time while preserving scale, reachability, culling efficiency, and clean resource unloading.

Read [project context](../../docs/PROJECT_CONTEXT.md) and [region integration](references/region-integration.md). Inspect current camera limits, shadow coverage, NavMesh surfaces, and neighboring Additive Scenes before assuming a new area is reachable or properly lit.

## Enforce the Region Contract from Region #1

- Author every region in its own **Additive Scene** (`Assets/_Project/Scenes/Regions/<Region>.unity`) with a root `IRegionController` exposing `RegionId`, `WorldBounds`, `LocalOrigin`, `IndependentSeed`, `CameraPresets`, and explicit load/unload hooks.
- Author new regions in real world coordinates (metres, Y up, Left-Handed). Reserve pixel-to-world projection (`CoordBridge.At`) solely for matching historical reference images.
- Build one finished representative section (real materials, colliders, LODs, ground seams) before multiplying compounds across the region.
- Use **independent deterministic seeds per region and compound** so editing one neighborhood never shifts trees, rocks, or props in another.

## Scale culling, memory, and navigation

- Keep static architecture and grouped foliage spatially partitioned for **Occlusion Culling**, **SRP Batcher / GPU Resident Drawer**, and **`LODGroup`** transitions. Avoid giant world-wide static meshes that defeat frustum culling.
- Use **Addressables** when world size warrants async streaming; verify repeated load/unload cycles release region-owned textures/meshes without destroying shared kits.
- Update camera pan/zoom bounds, named landmark presets, directional shadow distance/cascades, wildlife exclusion zones, and `NavMeshSurface` bounds together whenever world extents expand.

Use [reference-architecture](../u3d-reference-architecture/SKILL.md) for new buildings, [environment-life](../u3d-environment-life/SKILL.md) for planting and inhabitants, and [qa-release](../u3d-qa-release/SKILL.md) for integration captures (including away-facing culling evidence).

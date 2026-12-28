---
name: u3d-world-expansion
description: "Stage 3 incremental world assembly (Vertical Slice 3A-3D) and multi-region expansion: drives shared data-driven LevelAssemblyTools.cs + compact JSON specs (forbidding 2,000-line hardcoded per-map C#), enforces VerifySceneGeometry.cs Pre-HC Self-QA, Additive Scenes, Terrain.SetNeighbors, and occlusion culling."
---

# Unity World Assembly (`Stage 3A–3D`) & Multi-Region Expansion

Assemble maps incrementally in 4 focused vertical slices using `<kit>/scripts/unity/Tools/LevelAssemblyTools.cs` driven by compact JSON specs under `Assets/_AI_Generated/Maps/<sceneId>/Data/` (`terrain-spec.json`, `slots.json`, `walls-fences.json`, `dressing.json`) — avoid monolithic per-map C# scripts. See [region integration](references/region-integration.md) and [layout-spatial-lessons.md](../../lessons/layout-spatial-lessons.md) (`L-LAY-07..11`).

## 1. Four Vertical Slices (`3A → 3B → 3C → 3D`)

1. **`3A` — Terrain, Water & Organic Trails ([u3d-terrain-craft](../u3d-terrain-craft/SKILL.md)):** Run `SmoothCoastlineTerrainJson`, tune rippled/shore-tinted water, paint organic 4-layer splatmaps (no grass details yet), and verify `TopDown90` + `OverviewIso`.
2. **`3B` — 1 Hero Vertical Slice:** Assemble the core landmark quarter (`PlaceDirectSlotsJson` + `BuildWallAndFenceChainsJson` with Blender FBX prefabs and 4-angle locked yaws), bind world-space architectural weathering shader (moss/damp/hue breakup, `0` extra tris), tune lighting/shadow contrast & world-UV paving (`L-PBR-05`), and confirm close-ups match Ref quality before scaling out.
3. **`3C` — Remaining Quarters, Fences & Waterfronts:** Assemble outer quarters, closed `U`/`L` fence-and-gate circuits (`L-LAY-09`), and docks/boats (verify docks bridge land↔water and boats sit in water; flag poor matches as `GAP`).
4. **`3D` — Multi-Hue Forest, Atmosphere, Ground AO & Domain-Warped Grass ([u3d-foliage-craft](../u3d-foliage-craft/SKILL.md) + `u3d-terrain-craft`):** Plant Studio-approved multi-silhouette trees (`Mother -> Mid -> Sapling` 3-tier scale, organic lean `±4–5.5°`, trunk roots clearing walkways), shrubs, and story props → repaint live-scene Contact AO (`Layer 2` + `_Layer2Tint`) → bake `_TerrainColorMap` & paint Domain-Warped FBM Terrain Detail grass via `FloraAndTerrainTools.PaintDomainWarpedGrassJson` (`DetailRenderMode.Grass`, `useInstancing = false`, boardwalk exclusion `>= 0.55 m`, deck `>= 0.45 m`, `anchoredPct >= 85%`) → sync wind/mist globals with `ShadowCaster` & `unity_OrthoParams.w` Ortho-safety → pass `verify_terrain_grass_blend.py`.

## 2. Pre-`HC-3` Blind QA Gate (`qa-level`)

Before presenting `HC-3`, run `VerifySceneGeometry.cs` (`errorCount == 0`), confirm `0` new console/shader errors, pass `verify_terrain_grass_blend.py`, capture `OverviewIso`, **Eye-Level 1:1 zone close-ups**, and **Stress Cameras** (`(0,0,0)` origin, under-bridge, waterline), and pass isolated Blind QA (`qa-level`).

## 3. Multi-Region Contract

- Isolate each region in `Assets/_AI_Generated/Maps/<sceneId>/Scenes/<SceneName>.unity` (registered in `docs/SCENES_INDEX.json`) with an `IRegionController` (`com.vanch.u3d-workflow.core`); keep cross-region kits in `Assets/_AI_Generated/Shared/`.
- Across adjacent Additive Terrains, copy shared border heightmap/alphamap rows identically and call `Terrain.SetNeighbors(...)` + `Flush()`. Use Addressables, Occlusion Culling, and `NavMeshSurface` bounds updates as world extents grow; hand off Play Mode QA to [u3d-qa-release](../u3d-qa-release/SKILL.md).

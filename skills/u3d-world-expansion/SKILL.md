---
name: u3d-world-expansion
description: "Stage 3 incremental world assembly (Vertical Slice 3A-3D) and multi-region expansion: drives shared data-driven LevelAssemblyTools.cs + compact JSON specs (forbidding 2,000-line hardcoded per-map C#), enforces VerifySceneGeometry.cs Pre-HC Self-QA, Additive Scenes, Terrain.SetNeighbors, and occlusion culling."
---

# Unity World Assembly (Stage 3A–3D Vertical Slice) & Multi-Region Expansion

Assemble each map **incrementally in 4 focused slices** (never dump an entire island + 600 objects in one pass!) and scale seamlessly across adjacent regions while keeping every scene clean, data-driven, and self-verified.

Read [project structure rules](../../docs/PROJECT_STRUCTURE_RULES.md), [region integration](references/region-integration.md), and [layout-spatial-lessons.md](../../lessons/layout-spatial-lessons.md) (`L-LAY-07..09`).

## 1. Stage 3 Incremental Vertical Slice Workflow (`3A → 3B → 3C → 3D`)

**NEVER write a monolithic 2,000-line hardcoded C# builder per map!** Drive `<kit>/scripts/unity/Tools/LevelAssemblyTools.cs` with small declarative JSON specs in `Assets/_AI_Generated/Maps/<sceneId>/Data/` (`terrain-spec.json`, `slots.json`, `walls-fences.json`, `dressing.json`):

1. **Slice `3A` — Smooth-Coastline Terrain, Water & Organic Trails (`u3d-terrain-craft`):** Run `SmoothCoastlineTerrainJson` (multi-pass Gaussian shoreline smoothing — zero blocky coastlines!), tune realistic water ripples/shore tint, paint organic splatmaps (`L-TER-07`), and verify `TopDown90` + `OverviewIso` BEFORE placing buildings.
2. **Slice `3B` — 1 Hero Vertical Slice (Core Landmark Quarter, e.g. Hero Compound + Main Plaza):** Place direct read-only source prefabs (`PlaceDirectSlotsJson`), lock 4-angle turntable orientations (`L-LAY-07`), snap solid-core modular walls (`BuildWallAndFenceChainsJson`, `L-LAY-08`), tune lighting/shadow contrast & `_MainTex_ST` / world-UV slabs (`L-PBR-05`), and verify close-ups match Ref quality before multiplying across the rest of the map!
3. **Slice `3C` — Remaining Quarters, Fenced Yards & Waterfronts/Docks:** Assemble outer quarters, closed `U`/`L` fence-and-gate circuits (`L-LAY-09`), and docks/boats (verifying docks bridge land↔water cleanly and boats sit strictly in water — flag poor library matches as `GAP` instead of ugly kitbashing!).
4. **Slice `3D` — Natural Multi-Hue Forest, Ground Contact AO & Terrain-Blended Grass (`u3d-environment-life` + `u3d-terrain-craft`, `L-FOL-07..08`, `L-TER-07..08`):** Scatter multi-silhouette tilted trees, wall-hugging shrubs, and story props → repaint live-scene ground-contact moss AO under placed objects → bake `T_<Map>_TerrainColorMap.png` & paint anchor-driven GPU-instanced Terrain Detail grass (`anchoredPct >= 85%`, `URP/BIRP_MobileTerrainGrassBlended.shader`) → pass `verify_terrain_grass_blend.py` before `HC-3`.

## 2. Mandatory Pre-`HC-3` Self-QA Loop (`L-CLI-05`)

Before presenting `HC-3` to the user:
1. Run `<kit>/scripts/unity/Checks/VerifySceneGeometry.cs` (`VerifySceneGeometry.RunJson("<placement-catalog.json>")`) — MUST pass with **`errorCount == 0`** (`0` floating props, `0` boats on dry land / hovering, `0` broken docks, `0` trees on roads/buildings, `0` pink shaders) + **`0` new console errors/warnings** + `verify_terrain_grass_blend.py` (`passed: true` on `OFF vs ON` grass close-ups).
2. Capture `OverviewIso`, `TopDown90`, every zone `Ref ↔ 3D`, and zoomed seam/dock/shoreline close-ups via `LevelAssemblyTools.CaptureSelfQaViewsJson`. Inspect EVERY image via `read_file` and self-fix obvious flaws internally (up to 2–3 passes) BEFORE requesting user feedback!

## 3. Multi-Region Contract (`Additive Scenes` & `Terrain.SetNeighbors`)

- Author every region in its own isolated box (`Assets/_AI_Generated/Maps/<sceneId>/Scenes/<SceneName>.unity` registered in `docs/SCENES_INDEX.json`) with an `IRegionController` (`RegionId`, `WorldBounds`, `LocalOrigin`, `IndependentSeed`, `CameraPresets`, load/unload hooks).
- Across adjacent Additive Regions, lock shared border heightmap/alphamap rows identically, call `Terrain.SetNeighbors(...)` + `Flush()`, and keep shared kits under `Assets/_AI_Generated/Shared/` (never destroyed on single-region unload).
- Use `Addressables`, Occlusion Culling, and `NavMeshSurface` bounds updates as world extents expand; delegate runtime fauna/weather to [u3d-environment-life](../u3d-environment-life/SKILL.md) and Play Mode release checks to [u3d-qa-release](../u3d-qa-release/SKILL.md).

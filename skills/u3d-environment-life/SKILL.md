---
name: u3d-environment-life
description: "Scatter/plant existing foliage prefabs, author weather dynamics (wind, rain, snow), Jobs/Burst wildlife navigation, NPC footing/IK, and deterministic WorldClock daily schedules. (For modeling tree/shrub assets from scratch, use u3d-foliage-craft instead.)"
---

# Unity Environment and Life

Enrich scenes with deterministic, grounded foliage ecosystems, weather, wildlife, and NPCs. Read [inhabitants and weather](references/inhabitants-and-weather.md) and `<project>/docs/PROJECT_CONTEXT.md`. Drive ambient motion, weather, wildlife, and schedules from the shared deterministic `WorldClock` so captures stay reproducible.

## Foliage & Weather (`Slice 3D`)

- Place Studio-approved foliage prefabs (read-only source assets in Design-First Mode, or Blender-crafted via [u3d-foliage-craft](../u3d-foliage-craft/SKILL.md)) with **multi-hue canopy palettes, 3-tier scale hierarchy (`Mother -> Mid -> Sapling`), organic trunk lean (`±4–5.5°`), and Domain-Warped FBM Ecological Composition** (`L-FOL-07`, `L-FOL-08` in [foliage-and-organic-lessons.md](../../lessons/foliage-and-organic-lessons.md)): anchor `>= 85%` of ground flora to physical structures, roots, boulders, beds, or shorelines (zero circular tree-ring donuts), lock custom URP Terrain Detail grass to **`DetailRenderMode.Grass` + `useInstancing = false`** (boardwalk exclusion `>= 0.55 m`, deck `>= 0.45 m`), bind `URP/BIRP_MobileTerrainGrassBlended.shader`, and pass `VerifySceneGeometry.cs`, `verify_terrain_grass_blend.py`, and Blind QA (`qa-flora`). Partition vegetation by region for culling.
- Verify trunk roots, colliders, and shadows clear walkways and building footprints. Drive wind/rain/snow/mist from shared global shader properties synchronized with `ShadowCaster`, and ensure every depth-faded mist/fog/water shader branches on `unity_OrthoParams.w` for Orthographic camera safety.

## Wildlife & NPCs

- **Wildlife:** Run deterministic fixed-tick roaming with **C# Jobs + Burst** (zero per-frame GC allocations), respecting building/road/water/yard exclusions. Use shader dithering for camera sightlines rather than hiding whole canopies.
- **NPCs:** Store approved anchors in a `ScriptableObject` / JSON catalog, ground soles accurately onto terrain/flagstones/stairs (`FootingSolver` / IK), and verify contact error, hand sockets, and non-sliding gaits in PlayMode tests.
- Delegate NavMesh setup to `initialize-ai-navigation`, audio ambience to `optimize-audio` / `route-audio-to-mixer-groups`, shader bugs to `u3d-urp-rendering` / `u3d-birp-rendering`, and motion captures to [u3d-qa-release](../u3d-qa-release/SKILL.md).

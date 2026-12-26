---
name: u3d-environment-life
description: "Scatter/plant existing foliage prefabs, author weather dynamics (wind, rain, snow), Jobs/Burst wildlife navigation, NPC footing/IK, and deterministic WorldClock daily schedules. (For modeling tree/shrub assets from scratch, use u3d-foliage-craft instead.)"
---

# Unity Environment and Life

Make landscape, weather, wildlife, and inhabitants enrich the architecture while staying deterministic, grounded, and performant.

Read [inhabitants and weather](references/inhabitants-and-weather.md) and [project context](../../docs/templates/PROJECT_CONTEXT.template.md). All ambient motion, weather progression, wildlife navigation, and NPC schedules must read the shared deterministic `WorldClock` so paused/still states and regression runs remain reproducible.

## Foliage and weather

- Place pre-authored foliage prefabs (**directly read-only from the source library in Design-First Mode**, or crafted via [u3d-foliage-craft](../u3d-foliage-craft/SKILL.md)) with **multi-hue canopy palettes, 3-tier scale hierarchy (`Mother -> Mid -> Sapling`), organic trunk lean (`±4–5.5°`), and Anchor-Driven Intentional Ecological Composition** (`L-FOL-07`, `L-FOL-08` in [foliage-and-organic-lessons.md](../../lessons/foliage-and-organic-lessons.md)): give every grass/fern/sedge/wildflower species a clear physical anchor (walls, fences, trees, orchards, boulders, shoreline — `anchoredPct >= 85%`, zero random Perlin blobs), blend grass roots to the baked Terrain Color Map via `URP/BIRP_MobileTerrainGrassBlended.shader`, and pass `VerifySceneGeometry.cs` (`0` errors) + `verify_terrain_grass_blend.py` (`passed: true`) before `HC-3`. Partition vegetation by region for frustum/occlusion culling rather than building a single global foliage mesh.
- Check actual trunk roots, colliders, and shadows against building footprints and walkways.
- Drive wind sway, storm gusts, rain runoff, and snow coverage from shared global shader properties updated by the Weather controller (`QualityProfile`-aware). Keep vertex wind synchronized with the `ShadowCaster` pass.

## Wildlife and NPCs

- **Wildlife:** Simulate deterministic roaming (fixed tick, seeded RNG) using **C# Jobs + Burst** or zero-allocation fixed updates, enforcing clearance from buildings, roads, water, restricted yards, and neighboring animals. Implement camera follow sightline thinning via Shader Graph dither rather than disabling entire foliage meshes.
- **NPCs:** Preserve approved world anchors in a `ScriptableObject` / JSON catalog (`NpcPositions`). Ground soles precisely onto rendered terrain, flagstones, and stair treads (`FootingSolver` / raycast + IK via `Animation Rigging` or custom C# limb solver). Validate sole contact error, rigid prop hand-socket alignment, zone bounds, and non-sliding gaits in automated PlayMode tests.
- When advancing into full RPG gameplay, delegate pathfinding setup to Unity's `initialize-ai-navigation` (NavMesh) and audio ambience to `optimize-audio` / `route-audio-to-mixer-groups`.

Use [u3d-urp-rendering](../u3d-urp-rendering/SKILL.md) for shader/render-pass bugs and [u3d-qa-release](../u3d-qa-release/SKILL.md) for unpaused motion verification.

---
name: u3d-terrain-craft
description: "Specialized Stage 1/3 terrain skill (called by u3d-level-layout and u3d-world-expansion): style-aware terrain (art-direction.md), Gaussian-smoothed organic coastlines, biome/palette pure-image masks, unified organic splatting + canopy-gap road bridges, cliff anti-stretching, URP/BIRP_MobileTerrainAntiTile, and multi-region seam stitching."
---

# Unity 6 Terrain Craft, Smooth Coastlines & Anti-Tiling (Stage 1 / Stage 3A)

Build organic, ref-matched Unity 6 Terrains (URP or BIRP) with **zero legacy 2D Tilemaps**, **zero blocky pixel coastlines**, **zero bare vertical cliff UV stretching**, and **zero visible tiling grids**.

Read `<project>/docs/art-direction.md` (or `docs/studies/art-direction.md`), [terrain sculpting, painting & shader guide](references/terrain-sculpt-paint-and-shaders.md), and [terrain-lessons.md](../../lessons/terrain-lessons.md) (`L-TER-01..07`) before authoring terrain.

## 1. Style-Aware Terrain Mode (Driven by `art-direction.md`)

- **PBR / Wuxia / Hand-Painted / Ink-Wash:** Native Unity `Terrain` (`<= 4` `TerrainLayer`s, `drawInstanced = true`, `heightmapPixelError = 8..12`) rendered via [URP_MobileTerrainAntiTile.shader](../../scripts/unity/Templates/URP_MobileTerrainAntiTile.shader) (URP) or [BIRP_MobileTerrainAntiTile.shader](../../scripts/unity/Templates/BIRP_MobileTerrainAntiTile.shader) (BIRP). Visually inspect diffuse swatches before binding (dedicating all 4 slots to visible land, staggered `tileSize 4.7–13.1 m`, `basemapDistance > cameraDist`).
- **`anime_cel_toon`:** Clean painterly gradients (`--weathering 0.0`, subtle normals `0.0–0.8`), soft shadow tinting.
- **`lowpoly_flat_minimal`:** Faceted flat-shaded Mesh Terrain with Vertex Color elevation bands (`<= 12k–20k tris`).

## 2. Six Unified Terrain Craft Laws (`L-TER-01..07` — Zero Contradictions!)

1. **Smooth Organic Coastlines — Never Blocky `256×256` Stair-Steps (`LevelAssemblyTools.SmoothCoastlineTerrainJson`):**
   - Extract the land/water/dirt/moss mask via `rectified_to_terrain_mask.py` (`--biome` or `--palette`, never legacy 2D Tilemaps).
   - **MANDATORY Coastline Smoothing:** Before generating heightmaps from `terrain-mask.json`, convert `land/water` into a float field and run **4–8 passes of 3×3 Gaussian blur + subtle organic domain warp** (`LevelAssemblyTools.SmoothCoastlineTerrainJson`) so island shorelines and coves curve naturally with gentle slopes (`<= 35°`) instead of 2–3 m pixelated steps!
2. **Unified Organic Splatting + Soft Canopy-Gap Bridges (`L-TER-03`, `L-TER-07`):**
   - **Primary Shape (`~90%`):** Drive natural trails, clearings, and meadows directly from domain-warped 9-tap `SampleMaskClassSmooth` on `terrain-mask.json` + two-frequency interior breakup (`15–26%` grass/moss wisps inside wide dirt, never flat `100%` dirt slabs!).
   - **Role of Vector `roads[]`:** Use `roads[]` from `placement-catalog.json` **ONLY** as heavily noise-warped, soft canopy-gap connectors inside the village core where overhanging ref trees hid the trail — **NEVER** paint rigid constant-width geometric racetrack loops across outer meadows, and protect fenced cottage yards from false roof/dirt bleed!
3. **Final Surface Sourcing (`L-TER-01`):** C# Perlin textures are allowed ONLY in early Stage 1 Graybox. For Final terrain, either bind visually-audited source library `TerrainLayer`s directly read-only (Type B) or bake `<= 4` seamless `512²` Low-Anchor maps via [u3d-material-textures](../u3d-material-textures/SKILL.md) (`--make-seamless 0.14 --tile-preview`).
4. **Strict `Sculpt FIRST → Paint SECOND` + Pad Drop (`L-TER-04`):** Flatten building/plaza pads to `floorY - 0.03 m` (`padMargin = 1.5–2.5 m` using GLSL `SmoothStepEdge`, never `Mathf.SmoothStep`), keep walkable slopes `<= 28°`, and paint **ground-contact woodland-moss AO** under placed trees, bushes, walls, and plinths (`0` extra draw calls!).
5. **Prevent Vertical Cliff Stretching (`L-TER-02`):** Never expose bare Terrain slopes **`> 45°`**! Cover built terraces/quays with 3D Retaining Walls/Quays; soften natural cliffs (`30°–48°`) and dress with 3D Cliff Rocks.
6. **Water Basins, Realistic Water Surface & Multi-Region Seams (`L-TER-05`, `L-TER-06`):** Carve basins `-1.5..-2.5 m` below `waterY` inside true-3D quay bounds, never ship a flat featureless monochrome water plane (use ripple/normal scroll + shoreline shallow/foam transition), and lock shared border heightmap/alphamap rows with `Terrain.SetNeighbors(...)` across adjacent regions. Pass `VerifySceneGeometry.cs` (`0` `STEEP_BARE_TERRAIN` / `STEEP_OR_JAGGED_COASTLINE` errors) before `HC-1` & `HC-3`.

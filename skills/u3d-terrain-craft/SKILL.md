---
name: u3d-terrain-craft
description: "Specialized Stage 1/3 terrain skill (called by u3d-level-layout and u3d-world-expansion): style-aware terrain (art-direction.md), Gaussian-smoothed organic coastlines, biome/palette pure-image masks, unified organic splatting + canopy-gap road bridges, cliff anti-stretching, URP/BIRP_MobileTerrainAntiTile, and multi-region seam stitching."
---

# Unity 6 Terrain Craft, Smooth Coastlines & Anti-Tiling (`Stage 1` / `Slice 3A` / `Slice 3D`)

Build ref-matched Unity 6 Terrains (URP or BIRP) with smooth organic coastlines, crisp cliff dressing, and zero visible tiling grids.

Read `<project>/docs/art-direction.md`, [terrain guide](references/terrain-sculpt-paint-and-shaders.md), and consult [terrain-lessons.md](../../lessons/terrain-lessons.md) (`L-TER-01..08`) as needed.

## 1. Style-Aware Terrain Mode

- **PBR / Stylized / Hand-Painted / Ink-Wash:** Native Unity `Terrain` (`<= 4` `TerrainLayer`s, `drawInstanced = true`, `heightmapPixelError = 8..12`) using [URP_MobileTerrainAntiTile.shader](../../packages/com.vanch.u3d-workflow.urp/Shaders/URP_MobileTerrainAntiTile.shader) or [BIRP_MobileTerrainAntiTile.shader](../../packages/com.vanch.u3d-workflow.birp/Shaders/BIRP_MobileTerrainAntiTile.shader) (`packages/`). Visually audit diffuse swatches first, dedicate all 4 slots to visible land, stagger `tileSize`, and set `basemapDistance > cameraDist`.
- **`anime_cel_toon`:** Clean painterly gradients (`--weathering 0.0`, subtle normals), soft shadow tinting.
- **`lowpoly_flat_minimal`:** Faceted Mesh Terrain with Vertex Color elevation bands (`<= 12k–20k tris`).

## 2. Core Terrain Craft Rules

1. **Smooth Organic Coastlines (`LevelAssemblyTools.SmoothCoastlineTerrainJson`):** Extract pure-image masks via `rectified_to_terrain_mask.py` (`--biome` or `--palette`, zero legacy 2D Tilemaps), then Gaussian-smooth the land/water mask (4–8 passes + subtle warp) so shorelines curve naturally (`<= 35°`) without blocky `256×256` steps.
2. **Organic Mask Splatting + Soft Canopy-Gap Road Bridges (`L-TER-07`, `L-LAY-10`):** Drive `~95%` of natural trails and meadows from domain-warped 9-tap `terrain-mask.json` sampling plus two-frequency interior breakup (`15–26%` grass/moss wisps inside dirt). Use vector `roads[]` only as curl-warped, low-weight (`<= 0.35`) bridges where overhanging canopies broke a real street — never stamp rigid geometric strips across outer meadows.
3. **Final Surface Sourcing (`L-TER-01`):** Limit procedural C# Perlin textures to Stage 1 Graybox. For Final terrain, bind visually audited read-only library layers (Type B) or bake `<= 4` seamless `512²` Low-Anchor maps via [u3d-material-textures](../u3d-material-textures/SKILL.md) (`--make-seamless 0.14 --tile-preview`).
4. **Phase Boundary — `Stage 1 / Slice 3A` vs. `Slice 3D` (`L-TER-04`, `L-TER-08`):**
   - **`Stage 1 / Slice 3A` (No Grass Yet):** Sculpt first (flatten pads to `floorY - 0.03 m` using `WorkflowMath.SmoothStepEdge`, walkable trails `<= 28°`), then paint base 4-layer splatmaps.
   - **`Slice 3D` Only (After `3B–3C` Placement):** Repaint live-scene Contact AO (`Layer 2` + `_Layer2Tint`) under placed structures/trees → run `LevelAssemblyTools.BakeTerrainColorMapJson` / `BuildBlendedGrassPrefabsJson` (auto-selects [URP](../../packages/com.vanch.u3d-workflow.urp/Shaders/URP_MobileTerrainGrassBlended.shader) or [BIRP_MobileTerrainGrassBlended.shader](../../packages/com.vanch.u3d-workflow.birp/Shaders/BIRP_MobileTerrainGrassBlended.shader), bakes `T_<Map>_TerrainColorMap.png` & measures GPU `_BladeMeanColor`) → scatter anchor-driven grass (`u3d-environment-life`) → pass `<kit>/scripts/python/verify_terrain_grass_blend.py`.
5. **Cliff Anti-Stretching, Water & Multi-Region Seams (`L-TER-02`, `L-TER-05`, `L-TER-06`):** Never expose bare Terrain slopes `> 45°` (dress built drops with 3D Retaining Walls/Quays; dress natural cliffs with 3D Cliff Rocks). Carve basins `-1.5..-2.5 m` below `waterY` inside True-3D quay bounds, give water ripple/shoreline variation, and lock adjacent region borders via `Terrain.SetNeighbors(...)`.

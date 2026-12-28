# Tier 3 Lessons — Terrain Craft, Masks, Anti-Stretching & Grass Blending (`L-TER-01..08`)

> On-demand reference for `u3d-terrain-craft`, `u3d-level-layout`, and `u3d-world-expansion`.

## `L-TER-01` — Ref-Extracted Tileable PBR Over Perlin-Only C# Ground
- **Cause:** Shipping procedural C# `PerlinNoise` solid ground textures from Graybox into Final builds looks flat and synthetic.
- **Fix:** Restrict C# Perlin textures to Stage 1 Graybox. For Final terrain, bind visually audited read-only library layers (Type B) or bake `<= 4` low-anchor `512²` maps via `u3d-material-textures` (`--make-seamless 0.14 --delight 0.48..0.65 --tile-preview`, ASTC `6×6`/`5×5`).
- **Check:** 2×2 preview has 0 px seams; ground close-ups match reference brushwork and matte roughness.

## `L-TER-02` — Cliff UV Stretching on Slopes `> 40°`
- **Cause:** Unity Terrain projects splatmaps top-down (planar XZ), stretching 1 texel vertically across steep slopes.
- **Fix:** Avoid bare Terrain slopes `> 45°`. Cover built terraces/quays with 3D Retaining Wall/Quay meshes and dress natural ridges (`30°–48°`) with Modular Cliff Rock meshes (leaving clear openings at stairs and paths).
- **Check:** Oblique close-ups of elevation drops show crisp 3D masonry/rock with zero stretched vertical terrain stripes.

## `L-TER-03` — Biome-Agnostic Masks (`--biome` / `--palette`) & Smooth Coastlines
- **Cause:** Hardcoded green HSV thresholds misclassify snow/autumn/desert refs, and raw `256×256` masks create jagged pixelated shorelines.
- **Fix:** Pass `--biome` or custom `--palette <json>` into `rectified_to_terrain_mask.py`, and run Gaussian shoreline smoothing (`LevelAssemblyTools.SmoothCoastlineTerrainJson`, 4–8 passes + subtle warp) so banks slope smoothly (`<= 35°`).
- **Check:** Coastlines curve smoothly in `TopDown90` and oblique shots with zero stair-stepped blocks.

## `L-TER-04` — Pad Elevation Drop (`-0.03 m`), GLSL `SmoothStepEdge` & Walkable Slopes
- **Cause:** Flattening pads to exact `floorY` causes Z-fighting under paving slabs, and Unity's `Mathf.SmoothStep(from, to, t)` behaves differently from GLSL `smoothstep(e0, e1, x)`.
- **Fix:** Flatten building/plaza pads to `floorY - 0.03 m` (`padMargin = 1.5–2.5 m`) using `WorkflowMath.SmoothStepEdge(e0, e1, d)`, bury building skirts `-0.35..-0.50 m`, and keep walkable trails `<= 28°`.
- **Check:** Plinths, stairs, and plaza rims show zero Z-fighting or floating corners.

## `L-TER-05` — Water Basin Carving & True Anti-Tiling (`URP/BIRP_MobileTerrainAntiTile`)
- **Cause:** Carving basins in screen-projected coords leaks water past quay walls; Cartesian Terrain shaders telegraph tile grids on wide maps; and orthographic cameras farther than `basemapDistance` silently swap to low-res `BaseMap`.
- **Fix:** Carve basins `-1.5..-2.5 m` in True-3D world coords inside quay walls (`coastSmoothIterations = 12..16`, `+0.35 m` wet bank, baked `T_<Map>_ShoreMask` / depth map for rippled water foam transition); assign `Custom/URP_MobileTerrainAntiTile` or `Custom/BIRP_MobileTerrainAntiTile` (`packages/com.vanch.u3d-workflow.{urp,birp}`, Hex-Grid Stochastic UV + World Macro Warm/Cool Tint, 1-pass `<= 4` layers, `drawInstanced = true`) with staggered `tileSize` (`4.7–13.1 m`) and `terrain.basemapDistance > cameraDist` (`650–750 m`). Use `_Layer3Orthogonal = 1` (URP) or Layer 3 (BIRP) when painting crisp unrotated courtyard flagstones directly on Terrain.
- **Check:** `OverviewIso` and close-ups show zero water leaks, zero tile grids, smooth shore foam, and organic macro tonal variation.

## `L-TER-06` — `<= 4` Layer Cap, `drawInstanced` & Multi-Region Seam Stitching
- **Cause:** Exceeding 4 `TerrainLayer`s doubles mobile terrain fragment bandwidth; independent border heights open cracks between adjacent Additive Terrains.
- **Fix:** Stay at `<= 4` `TerrainLayer`s (`drawInstanced = true`, `heightmapPixelError = 8..12`); copy shared border heightmap/alphamap rows identically across adjacent regions and call `Terrain.SetNeighbors(...)` + `Flush()`.
- **Check:** `AuditMobileBudget` confirms `singleSplatPassOk: true`, `drawInstanced: true`, and zero border seams.

## `L-TER-07` — Visual Swatch Audit, Organic Mask Splatting & Live Scene-Object Contact AO
- **Cause:** Picking `TerrainLayer`s by filename binds mismatched textures (or wastes a slot on `< 1%` underwater mud); stamping geometric road strips erases green yards; and leaving `_Layer2Tint` neutral `(1,1,1,1)` makes structures and trees look pasted onto flat ground.
- **Fix:** (1) Inspect diffuse swatches before binding and dedicate all 4 slots to visible land; (2) Drive `~95%` of trails/meadows from two-frequency curl-warped 9-tap `terrain-mask.json` sampling + `15–26%` interior breakup, limiting vector `roads[]` to soft canopy-gap bridges (`<= 0.35` weight); (3) In `Slice 3D` AFTER placement, set active `_Layer2Tint` (e.g. `(0.76, 0.84, 0.68)` dark mossy AO) and repaint Layer 2 Contact AO by scanning **live scene objects** (building OBBs, wall segments, fence/story prop bounds, and tree trunks — `0` extra draw calls).
- **Check:** `TopDown90` matches organic ref trail shapes (no CAD racetrack rings), and buildings/walls/props/trees sit grounded in soft Contact AO pools.

## `L-TER-08` — World-Space `_TerrainColorMap` Root-Blended Grass & Quantitative Self-QA (`Slice 3D`)
- **Cause:** Standard grass cards shade independently of painted TerrainLayers, ignore world macro tinting, or omit `fullforwardshadows` so grass glows inside cast shadows.
- **Fix:** After `Slice 3D` Contact AO painting, run `LevelAssemblyTools.BakeTerrainColorMapJson` / `BuildBlendedGrassPrefabsJson` to bake `T_<Map>_TerrainColorMap.png` (`256²` sRGB), measure GPU `_BladeMeanColor`, and bind `URP_MobileTerrainGrassBlended.shader` (`com.vanch.u3d-workflow.urp`) or `BIRP_MobileTerrainGrassBlended.shader` (`com.vanch.u3d-workflow.birp`) — Photometric Ratio Chromatic Transfer (`bladeCol * groundCol / _BladeMeanColor`) + upward root normals + blossom preservation. Verify paired `OFF vs ON` close-ups via `verify_terrain_grass_blend.py` (`|meanLumaDelta| <= 18`, `meanHueDeltaDeg <= 18°`, `clashPixelPct <= 8%`).
- **Check:** `verify_terrain_grass_blend.py` returns `passed: true` and grass blends seamlessly into sunlit, dirt, and shaded zones.

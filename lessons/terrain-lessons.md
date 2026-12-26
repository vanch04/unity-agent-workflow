# Tier 3 Lessons — Terrain Craft, Masks, Anti-Stretching & Seam Hygiene

> Read before authoring or debugging any Unity 6 Terrain builder (`u3d-terrain-craft`, `u3d-level-layout`, `u3d-world-expansion`). Keep entries crisp (`<= 12 KB` total).

---

## `L-TER-01` — Ref-Extracted Tileable Terrain PBR Over Perlin-Only C# Ground
- **Symptom:** Terrain ground looks flat, smeared, and "plastic/digital" compared to rich hand-painted or weathered ground in the reference — even when colors roughly match.
- **Root Cause:** Shipping procedural C# `PerlinNoise` solid-color ground textures (like `SampleTerrainBuilder.cs`'s graybox fallback) into Final builds instead of extracting tileable ground textures matching `reference.png` and `art-direction.md`.
- **Proven Fix:** Restrict C# Perlin textures strictly to early Stage 1 Graybox! For Final builds, delegate to `u3d-material-textures` (`Template 4A` Low-Anchor + `image_to_pbr.py --wrap-x --wrap-y --make-seamless 0.14 --delight 0.48..0.65 --tile-preview`) using the project's locked `art-direction.md` knobs (matte smoothness `0.06–0.16`, Android ASTC `6×6` `_D`/`_M` & `5×5` `_N`, `isReadable = false`).
- **Regression Check:** 2×2 `--tile-preview` shows zero edge seams; close-up ground shots match reference brushwork, gravel/grass density, and fallen-petal/moss detail.

## `L-TER-02` — Cliff UV Stretching on Slopes `> 40°` (Never Expose Bare Vertical Terrain!)
- **Symptom:** Terraced hillsides, canal banks, and courtyard steps show ugly vertically stretched stripe textures along steep faces.
- **Root Cause:** Unity Terrain projects splatmap UVs strictly top-down (planar XZ), so any vertical or near-vertical drop stretches 1 texel across metres of height.
- **Proven Fix:** Never leave bare Terrain slopes `> 45°` visible! Cover artificial steps/harbors with **3D Retaining Wall / Stone Quay Meshes**, and soften natural terraced ridges (`30°–48°`) dressed continuously with **Modular Cliff Rock Meshes** (true 3D UVs, leaving `>= 5.0 m` clear openings at stairs & roads).
- **Regression Check:** Rotated oblique close-ups of every elevation transition show crisp 3D stone/rock masonry — zero stretched green/brown vertical terrain smears.

## `L-TER-03` — Biome-Agnostic Pure-Image Masks (`--biome` / `--palette`) + Vector Road Blending
- **Symptom:** Snowfields get misclassified as stone plazas, autumn red leaves as dirt roads, or dirt paths show blocky `1.4 m` stair-step edges.
- **Root Cause:** Relying on hardcoded temperate-green HSV thresholds in `rectified_to_terrain_mask.py` and painting splatmaps solely from a coarse `256×256` raster grid.
- **Proven Fix:** Pass `--biome {temperate,autumn,snow,desert,urban}` or custom `--palette <palette.json>` sampled from `rectified-ground.png` into `rectified_to_terrain_mask.py`; when painting Unity alphamaps, blend the image mask with crisp **vector road/plaza shapes** from `placement-catalog.json` plus organic edge noise (`sum == 1.0`).
- **Regression Check:** Terrain mask preview accurately separates land, water, roads, plazas, and canopy shadows across non-temperate biomes with smooth organic road borders in Unity.

## `L-TER-04` — Pad Elevation Drop (`-0.03 m`), GLSL `SmoothStepEdge` & Walkable Path Slopes
- **Symptom:** Stone plaza paving flickers with Z-fighting against terrain, building plinths float at sloped corners, or Unity `Mathf.SmoothStep` produces inverted/clipped pad edges.
- **Root Cause:** Flattening terrain pads to exact `floorY`, using Unity's `Mathf.SmoothStep(from, to, t)` instead of GLSL `smoothstep(e0, e1, x)`, or omitting `-0.35..-0.50 m` building skirts.
- **Proven Fix:** Always flatten pads to `floorY - 0.03 m` (`padMargin = 1.5–2.5 m`) using explicit `SmoothStepEdge(e0, e1, d)`, keep building skirts `-0.35..-0.50 m` below `Y = 0`, and keep player/NPC dirt trails **`<= 28°`**.
- **Regression Check:** Close-ups of plinths, stairs, and plaza rims show `0` Z-fighting, `0` floating gaps, and smooth grounded transitions.

## `L-TER-05` — Water Basin Carving, Wet Shoreline Band & True Anti-Tiling (`URP/BIRP_MobileTerrainAntiTile`)
- **Symptom:** Water planes leak outside stone quay walls, dry grass meets water with a sharp line, OR wide `OverviewIso` views reveal obvious repeating tile grids across open dirt/meadows (or Unity swaps to low-res `BaseMap` when orthographic camera sits `> basemapDistance` away!).
- **Root Cause:** Carving basins in screen-projected coordinates instead of True-3D world coords inside quay walls, painting flat `100%` single-layer dirt expanses, using stock Cartesian Terrain shaders, or leaving `terrain.basemapDistance` smaller than the orthographic camera distance.
- **Proven Fix:** Carve basins `-1.5..-2.5 m` strictly in True-3D world coords inside quay walls + paint `+0.35 m` wet bank; inject two-frequency organic grass/moss breakup (`15%–26%`) inside wide dirt areas; assign **`Custom/URP_MobileTerrainAntiTile`** (URP) or **`Custom/BIRP_MobileTerrainAntiTile`** (BIRP) from `packages/com.vanch.u3d-workflow.{urp,birp}/Shaders/` (Heitz-Neyret Hex-Grid Stochastic UV + World Macro Warm/Cool Painterly Tint, 1-pass `<= 4` layers, `drawInstanced = true`) with staggered `tileSize` (`4.7–13.1 m`) AND set `terrain.basemapDistance > cameraDist` (e.g., `650 m` for ortho overview)!
- **Regression Check:** `OverviewIso` and close-ups show zero water leaks outside quay walls, zero tile grid/diagonal repetition, and organic painterly light/color variation across wide expanses.

## `L-TER-06` — `<= 4` Layer Mobile Cap, `drawInstanced` & Multi-Region Seam Stitching
- **Symptom:** Mobile terrain frame time doubles, or thin cracks/lighting seams open between neighboring Additive Region terrains.
- **Root Cause:** Adding a 5th `TerrainLayer` (triggers a second full-terrain splat pass), leaving `drawInstanced = false`, or sculpting neighboring terrain borders independently.
- **Proven Fix:** Enforce `<= 4` `TerrainLayer`s per tile (`AuditMobileBudget` verifies `singleSplatPassOk: true`), `drawInstanced = true`, `heightmapPixelError = 8..12`; copy exact shared border heightmap/alphamap rows between adjacent regions and call `Terrain.SetNeighbors(...)`.
- **Regression Check:** `AuditMobileBudget` reports `layerCount <= 4`, `singleSplatPassOk: true`, `drawInstanced: true`, and zero cracks along region seams.

## `L-TER-07` — Visual Swatch Audit, Pure-Image Organic Splatting & Scene-Object Ground AO
- **Symptom:** Terrain looks bare/artificial/speckled (e.g., an orange-flower carpet chosen blindly as "forest moss", or wasted `< 1%` underwater mud slot), OR roads look like rigid CAD/racetrack ribbons flooding `35–45%` of land and erasing green cottage yards.
- **Root Cause:** Picking `TerrainLayer`s by filename without viewing diffuse swatches; replacing a rich pure-image ref mask (`terrain-mask.json`) with constant-width geometric vector ribbons across the whole map; forcing brown dirt aprons around every house; and skipping `URP/BIRP_MobileTerrainAntiTile` + scene-object ground AO.
- **Proven Fix:**
  1. **Visual Swatch Audit & All 4 Active Land Slots:** Inspect a swatch contact sheet of candidate `TerrainLayer` textures BEFORE binding; dedicate all 4 slots to visible land (e.g., Base Emerald Grass + Warm Packed Dirt + Sunlit Clover Highlight + Deep Woodland Moss/Shade) paired with `URP/BIRP_MobileTerrainAntiTile` (`Hex Stochastic + World Macro Warm/Cool Tint`).
  2. **Pure-Image Organic Mask Primary (`~90%`) + Ragged Canopy-Gap Bridges Only:** Drive primary trail, clearing, and meadow shapes directly from domain-warped 9-tap `SampleMaskClassSmooth(sx, sz, 'D'/'M')` on `terrain-mask.json` (preserving natural variable-width coves & forks!), protect fenced cottage yards & wall bases from false roof/dirt bleed, inject two-frequency painterly dirt interior breakup (`15–26%` grass/moss wisps), and use vector `roads[]` **ONLY** as heavily warped, ragged canopy-gap bridges inside the village core (never drawing geometric outer racetrack rings!).
  3. **Scene-Object Ground Contact AO:** Run Final terrain painting AFTER placing trees, bushes, walls, and buildings so exact coordinates paint dark woodland-moss AO pools under every tree canopy, shrub, wall footing, plinth, and shoreline bank (`0` extra draw calls!).
- **Regression Check:** `TopDown90` & `OverviewIso` match reference organic trail shapes (`~15–22%` land dirt, zero racetrack rings, zero tile grids), close-ups show lush green cottage yards and rich mossy contact AO under trees/walls.

## `L-TER-08` — World-Space `_TerrainColorMap` Root-Blended Grass & Quantitative Chromatic Self-QA
- **Symptom:** Grass tufts look detached/pasted on top of the terrain (harsher dark cut bases, mismatched cool sage hue, or bright tufts glowing inside wall/building cast shadows).
- **Root Cause:** Standard grass cards shade independently of the painted `TerrainLayer` underneath, ignore world-space macro warm/cool tinting, or omit `fullforwardshadows` so grass fails to darken inside cast shadows.
- **Proven Fix:**
  1. **Bake `T_<Map>_TerrainColorMap.png` (`256×256` sRGB):** After painting Final alphamaps (`L0..L3` + `_Layer2Tint` Contact AO + `URP/BIRP_MobileTerrainAntiTile` Macro Tint), bake the exact world-space ground color map and bind `_TerrainColorMap` + `_TerrainBounds` + sampled `_BladeMeanColor` directly onto `URP_MobileTerrainGrassBlended.shader` (`com.vanch.u3d-workflow.urp`, `UniversalFragmentPBR` + `DepthNormals` SSAO + Linear/Gamma calibration) or `BIRP_MobileTerrainGrassBlended.shader` (`com.vanch.u3d-workflow.birp`, `surf Standard fullforwardshadows`), mounted on GPU-instanced 3-cross 3D tufts.
  2. **Photometric Ratio Chromatic Transfer:** Compute `matchedBlade = bladeCol * (groundCol / _BladeMeanColor)` with upward-biased root normals and blossom-hue protection (`isBlossom`), melting roots 1:1 into `L0` sunlit olive, `L1` warm dirt edges, and `L2` dark moss AO while keeping crisp blade veins!
  3. **Automated Chromatic Blend Self-QA (`verify_terrain_grass_blend.py`):** Toggle ONLY Terrain Details OFF vs ON (`ter.drawTreesAndFoliage`), run `<kit>/scripts/python/verify_terrain_grass_blend.py`, and assert **`|meanLumaDelta| <= 18`**, **`meanHueDeltaDeg <= 18°`**, **`clashPixelPct <= 8%`**, and visually audit the 3-panel Blend Heatmap BEFORE `HC-3`!
- **Regression Check:** `verify_terrain_grass_blend.py` returns **`passed: true`** across close-ups (`|meanLumaDelta| <= 6`, `meanHueDeltaDeg <= 14°`) with seamless shadow reception along walls & buildings.

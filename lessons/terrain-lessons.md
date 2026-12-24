# Tier 3 Lessons — Terrain Craft, Masks, Anti-Stretching & Seam Hygiene

> Read before authoring or debugging any Unity 6 Terrain builder (`u3d-terrain-craft`, `u3d-level-layout`, `u3d-world-expansion`). Keep entries crisp (`<= 12 KB` total).

---

## `L-TER-01` — Ref-Extracted Tileable Terrain PBR Over Perlin-Only C# Ground
- **Symptom:** Terrain ground looks flat, smeared, and "plastic/digital" compared to rich hand-painted or weathered ground in the reference — even when colors roughly match.
- **Root Cause:** Shipping procedural C# `PerlinNoise` solid-color ground textures (like `SampleTerrainBuilder.cs`'s graybox fallback) into Final builds instead of extracting tileable ground textures matching `reference.png` and `art-direction.md`.
- **Proven Fix:** Restrict C# Perlin textures strictly to early Graybox! For Final builds, generate `<= 4` seamless `512²` (or `1024²`) `TerrainLayer` maps via `Template 4A` + `image_to_pbr.py --wrap-x --wrap-y --tile-preview` using the project's locked `art-direction.md` knobs (matte smoothness `0.06–0.16`, Android ASTC `6×6` `_D`/`_M` & `5×5` `_N`, `isReadable = false`).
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

## `L-TER-05` — Water Basin Carving, Wet Shoreline Band & Macro Anti-Tiling
- **Symptom:** Water planes clip awkwardly into shallow grass, dry grass meets water with a sharp unnatural line, or wide `OverviewIso` views reveal an obvious repeating grid pattern.
- **Root Cause:** Carving basins too shallow (`< 0.5 m`), skipping wet shoreline splat weighting, or assigning identical integer `tileSize` (`5.0 m`) to high-contrast textures.
- **Proven Fix:** Reserve `baseRefY = 8..12 m` datum headroom inside `TerrainData` so basins carve `-1.5..-2.5 m` below `waterY`; blend `Layer 3` damp mud/stone underwater and `+0.35 m` above shoreline; stagger non-integer `tileSize` ratios (`5.5 / 4.7 / 6.3 / 4.1 m`) + low-frequency world noise mottling (or `TerrainMacroNoise` on high-tier/BIRP).
- **Regression Check:** `OverviewIso` shows zero noticeable tiling grid; canal/pond banks transition naturally through damp stone/moss into deeper water.

## `L-TER-06` — `<= 4` Layer Mobile Cap, `drawInstanced` & Multi-Region Seam Stitching
- **Symptom:** Mobile terrain frame time doubles, or thin cracks/lighting seams open between neighboring Additive Region terrains.
- **Root Cause:** Adding a 5th `TerrainLayer` (triggers a second full-terrain splat pass), leaving `drawInstanced = false`, or sculpting neighboring terrain borders independently.
- **Proven Fix:** Enforce `<= 4` `TerrainLayer`s per tile (`AuditMobileBudget` verifies `singleSplatPassOk: true`), `drawInstanced = true`, `heightmapPixelError = 8..12`; copy exact shared border heightmap/alphamap rows between adjacent regions and call `Terrain.SetNeighbors(...)`.
- **Regression Check:** `AuditMobileBudget` reports `layerCount <= 4`, `singleSplatPassOk: true`, `drawInstanced: true`, and zero cracks along region seams.

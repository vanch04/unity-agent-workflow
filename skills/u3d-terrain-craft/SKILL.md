---
name: u3d-terrain-craft
description: "Specialized Stage 1/3 terrain skill (called by u3d-level-layout and u3d-world-expansion): style-aware terrain (art-direction.md), biome/palette pure-image terrain masks (rectified_to_terrain_mask.py), delegates Final 4-layer TerrainLayer baking to u3d-material-textures, enforces Sculpt->Paint order, cliff anti-stretching, URP_MobileTerrainAntiTile anti-tiling, water carving, and multi-region seam stitching."
---

# Unity 6 Terrain Craft, Pure-Image Masks & Anti-Stretching (Stage 1 / Stage 3)

Build crisp, ref-matched, Mobile-ready Unity 6 Terrains (URP or BIRP) with **zero legacy 2D Tilemaps**, **zero bare vertical cliff UV stretching**, **zero Perlin-only texture downgrades**, and **strict `<= 4` `TerrainLayer` 1-pass splatting**.

Read `<project>/docs/studies/art-direction.md`, [terrain sculpting, painting & shader guide](references/terrain-sculpt-paint-and-shaders.md), and [terrain-lessons.md](../../lessons/terrain-lessons.md) (`L-TER-01..06`) before authoring any terrain builder.

## 1. Style-Aware Terrain Mode (Driven by `art-direction.md`)

- **`semi_realistic_pbr` / `wuxia_jx3d_signature` / `stylized_wuxia_painterly` / `handpainted_stylized` / `ink_wash_painterly`:** Native Unity `Terrain` (`TerrainData` + `<= 4` `TerrainLayer`s, `drawInstanced = true`, `heightmapPixelError = 8..12`) with **ref-extracted Low-Anchor Tileable Terrain PBR** delegated to [u3d-material-textures](../u3d-material-textures/SKILL.md) and rendered via [URP_MobileTerrainAntiTile.shader](../../scripts/unity/Templates/URP_MobileTerrainAntiTile.shader) (zero visible grid!).
- **`anime_cel_toon`:** Native Unity `Terrain` with clean painterly/smooth albedo gradients (`--weathering 0.0`, subtle normals `0.0–0.8`), soft shadow tinting, and clean Stylized/Toon grass/dirt transitions.
- **`lowpoly_flat_minimal`:** Author a **faceted flat-shaded Mesh Terrain** (with Vertex Color biomes/elevation bands, `<= 12k–20k tris` per region) instead of smooth Unity Terrain splatmaps!

## 2. Six Mandatory Terrain Craft Laws (`L-TER-01..06`)

1. **Biome-Agnostic Pure-Image Mask + Vector Blend (`L-TER-03`):** Never read legacy 2D `*_Tilemap` prefabs. Run `<kit>/scripts/python/rectified_to_terrain_mask.py` with `--biome {temperate,autumn,snow,desert,urban}` or custom `--palette <palette.json>` sampled directly from `rectified-ground.png`. When painting splatmaps, blend raster mask classes with crisp **vector roads/plazas** from `placement-catalog.json` + organic edge noise so paths never show blocky raster stair-stepping!
2. **Delegate Final 4-Layer `TerrainLayer` Surfaces to `u3d-material-textures` (`L-TER-01`):** Procedural C# Perlin layers (`SampleTerrainBuilder.cs`) are allowed ONLY for early Stage 1 Graybox! For Final builds, invoke [u3d-material-textures](../u3d-material-textures/SKILL.md) to bake `<= 4` Low-Anchor seamless `512²` `TerrainLayer` maps (`--make-seamless 0.14 --delight 0.48..0.65 --tile-preview`).
3. **Strict `Sculpt FIRST → Paint SECOND` + Pad Elevation Lock (`L-TER-04`):**
   - Flatten every plaza and building pad from `placement-catalog.json` (`padMargin = 1.5–2.5 m` using GLSL `SmoothStepEdge`, never `Mathf.SmoothStep`).
   - Drop building/plaza pads by **`-0.02..-0.05 m`** below stone floor meshes (zero Z-fighting, relying on `-0.35..-0.50 m` skirts!), grade sloped stair ramps cleanly, keep walkable paths **`<= 28°`**, and sample the `Y = 0` mask via ray back-projection `(x0, z0) = (wx - Δy·sx, wz - Δy·sz)` on terraced maps.
4. **Prevent Vertical Cliff UV Stretching (`L-TER-02`):** Unity Terrain projects UVs strictly top-down — any slope **`> 40°`** stretches vertically into ugly stripes!
   - *Built terraces / canal quays:* Cover the terrain step completely with **3D Retaining Wall / Stone Quay Meshes**.
   - *Natural cliffs / terraced ridges:* Keep terrain slope softer (`30°–48°`) and dress the cliff face with **Modular Cliff Rock Meshes** (true 3D triplanar UVs) while painting `Layer 2/3` moss/rock underneath as seam fill.
5. **Water Basins, Wet Shorelines & True Anti-Tiling (`L-TER-05`):** Carve river/canal/pond basins **`-1.5..-2.5 m`** below `waterY` (in True-3D world coords inside quay walls!), paint damp cobble/mud (`Layer 3`) underwater + a `+0.35 m` wet bank rim above `waterY`, NEVER paint flat `100%` single-layer dirt expanses (mix `12%–25%` organic noise mottling!), bind **`Custom/URP_MobileTerrainAntiTile`** (Hex-Grid Stochastic UV + World Macro Painterly Tint, `basemapDistance > cameraDist` on ortho maps!), and stagger non-integer `tileSize` (`10–16 m`).
6. **Multi-Region Seam Stitching & Mobile QA Gate (`L-TER-06`):** Across adjacent Additive Regions, lock shared boundary heightmap & splatmap rows identically and call `Terrain.SetNeighbors(...)`. Before `HC-1` & `HC-3`, visually verify `0` bare stretched cliffs `> 50°`, `0` pad Z-fighting, `0` floating skirts, `<= 4` layers/tile, and `AuditMobileBudget` PASS.

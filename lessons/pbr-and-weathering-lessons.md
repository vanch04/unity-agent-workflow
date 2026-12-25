# Tier 3 Lessons — PBR Material Craft, Weathering & Texture Hygiene

> Read before running `image_to_pbr.py` (`u3d-material-textures`) or tuning URP/BIRP materials (`u3d-urp-rendering` / `u3d-birp-rendering`). Keep entries crisp (`<= 12 KB` total).

---

## `L-PBR-01` — Anti-Sterile Natural Weathering & Patina After `--delight`
- **Symptom:** Baked PBR assets look overly clean, uniform, and "plastic/digital" compared to the rich, hand-weathered original game reference — even when colors are technically accurate.
- **Root Cause:** Aggressive `--delight` flattens natural tonal drift across tiles/bricks, while uniform smoothness values leave crevices just as shiny as worn edges, erasing aged moss, water streaks, mortar grit, and lacquer patina.
- **Proven Fix:** Use `image_to_pbr.py` with `--weathering <0.0..1.0>` (typically `0.45–0.70` for historical/wuxia architecture) and `--weather-style {roof,stone,wood,gold}`:
  1. **Crevice AO & Patina Darkening:** Darken deep heightfield valleys (tile ribs, ashlar mortar joints, carved reliefs, gilt crevices) with warm earthy moss/soot tint instead of sterile black.
  2. **Natural Organic Mottling & Per-Unit Variation:** Blend low- and mid-frequency seamless value-noise variation (subtle sun-bleaching & mineral grain) + vertical rain-streak / damp-base gradient (`V = 0` darker near ground/eaves).
  3. **Roughness Contrast in MaskMap Alpha:** Keep raised glazed/worn crowns moderately glossy while dropping recessed crevices/moss to matte (`smoothness 0.04–0.12`), and wire `_OcclusionMap` (`_OcclusionStrength = 0.65–0.80`) on URP Lit!
- **Regression Check:** Side-by-side `Ref Plaza ↔ 3D` comparison shows matching aged visual density, readable mortar/tile crevices, and zero flat "freshly painted plastic" sheen.

## `L-PBR-02` — Trim Sheet Band Density & `Wa Dang` Drip-Tile Eave Lock
- **Symptom:** Roof eaves lack bright rhythmic circular `wa dang` drip-tile trim, or plinth ashlar bricks look blurry/stretched compared to colonnade doors.
- **Root Cause:** Mapping an overly narrow vertical strip (`10%` of a shared trim sheet) onto large stone walls, or mapping roof tiles with `V = 0..1` inverted so `wa dang` discs sit at the ridge instead of the eave.
- **Proven Fix:** Dedicate a clean tileable square PBR map (`512×512`) to ashlar stone plinths/stairs (never stretch a narrow `100 px` strip from a facade trim sheet across 15 m walls!). On glazed roof trim sheets, place `wa dang` eave discs along `V = 0..0.12` (`TextureWrapMode.Repeat` in U, `Clamp` in V) and lock roof meshes to map `t = 0 (ridge) → V = 0.96` down to `t = 1 (eave) → V = 0.02`.
- **Regression Check:** Close-ups (`DetailRoof`, `DetailPortal`) show crisp round `wa dang` drip-tiles along every outer eave and uniform `256–512 px/m` texel density across stone, wood, and tile.

## `L-PBR-03` — Mobile ASTC, GPU Instancing & Pipeline Shader Isolation
- **Symptom:** Pink shaders, slow mobile draw calls, bloated texture RAM, or normal maps looking inverted/flat.
- **Root Cause:** Leaving `Default-Diffuse`/Standard shaders in URP (or URP shaders in BIRP), forgetting `TextureImporterType.NormalMap`, leaving `isReadable = true`, or omitting `enableInstancing = true`.
- **Proven Fix:** Explicitly bind `Universal Render Pipeline/Lit` (Type A / Type B URP) or `Standard` (Type B BIRP); set `enableInstancing = true`; configure `TextureImporter` Android ASTC (`6×6` Albedo/Mask, `5×5` Normal), `mipmapEnabled = true`, `isReadable = false`; always run `AuditMobileBudget.RunJson` to confirm `instancingDisabledMaterialCount == 0` and max texture size `<= 2048`.
- **Regression Check:** `AuditMobileBudget` passes with `0` warnings and `0` instancing gaps on both Study and Region scenes.

## `L-PBR-04` — Low-Anchor Seamless Ground Tiles & `--make-seamless` Anti-Tiling
- **Symptom:** Wide isometric dirt trails or meadows show obvious repeating diagonal lines or grid dots even after switching from Perlin noise to AI-painted `Template 4A` textures.
- **Root Cause:** Mid-frequency high-contrast "anchor" features inside the tile (lone dark cracks, big pebbles, bright flower clusters, or slight corner brightness drift) plus minor AI wrap edge mismatches telegraph every tile boundary when repeated `5×5`.
- **Proven Fix:** Keep base Terrain tiles low-anchor and evenly balanced (move standout flowers/pebbles to sparse instanced details or secondary splat mottling), run `image_to_pbr.py` with `--wrap-x --wrap-y --make-seamless 0.14 --delight 0.48..0.65 --tile-preview`, inspect the 2×2 preview for `0` seams, and pair with `URP_MobileTerrainAntiTile.shader` (`L-TER-05`).
- **Regression Check:** Both 2×2 `--tile-preview` AND wide `OverviewIso` (`orthoSize ~ 100 m`) show zero grid lines or repeating diagonal waves across open ground.

## `L-PBR-05` — Material `_MainTex_ST` Audit, World-Space Planar UV Slabs & Uniform Scaling (Zero Stretch)
- **Symptom:** Plaza stones, herringbone curbs, stone walls, or dock piers look squished, stretched, or blurry (e.g. `6.6:1` elongated flagstones on a `19.8×3.0 m` forecourt, `8×` compressed herringbone trim, or flattened stone bricks on a shortened wall).
- **Root Cause:** (1) Reusing a material without inspecting its `_MainTex_ST` (e.g. a library strip material `vienda_8x` with `scale=(1,8)` applied to a `0.86 m` module) or counting real tiles inside the diffuse (`5×5` stones → `3.0 m` world repeat); (2) Sharing one fixed-tiling material across differently-sized `PrimitiveType.Cube` slabs (`19.8×3.0 m` vs `13.5×15.1 m`) or slapping a `1×1` baked UV atlas onto a large Cube; (3) Non-uniform scaling (`scaleY = 0.49`) on textured 3D walls/buildings.
- **Proven Fix:**
  1. **Inspect `_MainTex_ST` & Texture Grid First:** Read every cloned material's `_MainTex_ST` and preview its diffuse before binding; reset strip-multiplied `_MainTex_ST` back to `(1,1)` on single modules and never put a `1×1` baked UV atlas on a stretched primitive box.
  2. **World-Space Planar UV Box Meshes:** Build plazas, forecourts, courtyards, plinths, and stone cores with explicit world-meter UVs (`U = width/tileM`, `V = depth/tileM` on top; `U = length/tileM`, `V = height/tileM` on sides) and `_MainTex_ST = (1,1)` so every stone stays `1:1` square across all slabs.
  3. **Uniform Scaling & Sink-Don't-Squish:** Keep library buildings, stairs, walls, and trims near-uniform (`max/min <= 1.12`); to lower a tall `3.5 m` wall to `1.9 m`, **sink its base underground at `1:1:1` scale** instead of squishing `scaleY`.
- **Regression Check:** Close-ups across plazas, forecourts, borders, walls, and docks show identical `1:1` square stone/brick aspect ratios with zero stretched faces.

## `L-PBR-06` — Pre-Placement Curb/Decal Audit & Continuous 3D Beveled Strip Meshes
- **Symptom:** Plaza paving shows repeating black transparent borders, OR plaza curbs assembled from 20–30 tiny scaled library FBXs (`vienda`) show squished herringbone patterns, micro-gaps, and flickering Z-fighting at every 90° corner.
- **Root Cause:** Binding a transparent-framed alpha decal texture onto a `Repeat` slab without inspecting its diffuse PNG first, and stretching/overlapping dozens of tiny curb modules instead of using a continuous world-UV strip mesh.
- **Proven Fix:** Visually inspect every source stone/curb texture before placing (pick seamless full-frame masonry textures like `TEX_Tile1_low` for wide `Repeat` paving, never framed decals!). For long architectural curbs/trim borders, build **ONE lightweight continuous 3D beveled strip mesh** (`CreateContinuousPlazaCurbMesh`, 0.08 m side skirts, linear world-meter `V = len * vPerMeter`, flush butt-joint corners) reading the authentic read-only artist herringbone diffuse/normal directly → **0 corner Z-fighting, 0 UV squish, 1 draw call**!
- **Regression Check:** Close-ups of plaza edges and 90° curb corners show crisp continuous 1:1 herringbone stones with zero black seams, zero stretching, and zero corner flicker.

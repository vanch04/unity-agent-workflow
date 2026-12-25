---
name: u3d-material-textures
description: "Shared Stage 2 surface, texture & material skill (used by u3d-asset-generation Step 4 AND u3d-terrain-craft Final layers): drives Template 4A-4D + image_to_pbr.py from art-direction.md for PBR / Hand-Painted / Toon / Palette-LUT materials, seamless anti-tile TerrainLayer textures (--make-seamless), 2.5D contours, pure-white #FFFFFF de-matted botanical cutouts, and Android ASTC import."
---

# Style-Aware Textures, Materials, `TerrainLayer` Assets & Cutouts

Single source of truth for **every 2D surface asset** across both [u3d-asset-generation](../u3d-asset-generation/SKILL.md) (Step 4: architecture, props, foliage atlases, 2.5D ornament cutouts) AND [u3d-terrain-craft](../u3d-terrain-craft/SKILL.md) (Final 4-layer `TerrainLayer` assets & cliff rock textures) — keeping texture/material rules out of turnaround and sculpt skills to save context!

Read `<project>/docs/studies/art-direction.md`, [material & anti-tile texture contract](references/material-and-texture-contract.md), [AI ref prompt templates](../../docs/AI_REF_PROMPT_TEMPLATES.md) (Template 4 only via Quick Slice Index), and [pbr-and-weathering-lessons](../../lessons/pbr-and-weathering-lessons.md) (`L-PBR-01..04`).

## 1. Style-Driven Surface Branch (`art-direction.md -> pbrMode`)

**FORBID `Mathf.Sin/Cos` procedural carvings, dot-blob leaves, and C# Perlin-only Final ground textures!** Branch strictly by `art-direction.md`:
- **`full_pbr` / `painted_pbr`** (`semi_realistic_pbr`, `wuxia_jx3d_signature`, `stylized_wuxia_painterly`, `handpainted_stylized`, `ink_wash_painterly`): Generate flat orthographic art (`Template 4A–4D`) and bake `_D/_N/_M` via `<kit>/scripts/python/image_to_pbr.py` using the **blended numeric knobs** (`--delight`, `--weathering`, `--normal-strength`) locked in `art-direction.md`.
- **`clean_toon`** (`anime_cel_toon`): Bake crisp smooth color/gradient Albedo (`--weathering 0.0`, `--normal-strength 0.0–0.8`, zero gritty grime).
- **`palette_lut`** (`lowpoly_flat_minimal`): Skip `image_to_pbr.py`; author a shared `64²–256²` Palette Gradient LUT or Vertex Colors.

## 2. Four Surface Asset Workflows (One Tool: `image_to_pbr.py`)

1. **TerrainLayer & Wide Ground Tiles (Low-Anchor Anti-Tile Rule, `L-PBR-04` / `L-TER-01`):**
   - Author **4 `TerrainLayer` sets max** (`Template 4A`) with **zero high-contrast standout anchors** (no oversized dark cracks, giant lone stones, or bright dot-clusters that telegraph repeating grids from isometric distance!).
   - Run `image_to_pbr.py --size 512 --wrap-x --wrap-y --make-seamless 0.14 --delight 0.45..0.65 --tile-preview <preview.png>` and inspect the 2×2 preview for **0.0 px** edge seams & uniform corner luminance before binding into `.terrainlayer` assets with staggered non-integer `tileSize` (`9–16 m`).
2. **Architectural Trim Sheets & Square Masonry (`Template 4A/4B`, `L-PBR-02`):**
   - Dedicate square `512×512` tileable maps to ashlar stone/plinths/cliffs; lock glazed eave `wa dang` discs at `V = 0..0.12` (`Repeat` U, `Clamp` V).
3. **2.5D Carved Ornament Cutouts (`Template 4C` on `#808080`):**
   - Export `--contour-out <part>.json` (`20–28 pts`, Unity V-up) for Concave-Safe Ear-Clipping (`u3d-mesh-architecture`).
4. **Botanical Foliage & Grass Cutouts (`Template 4D` on Pure White `#FFFFFF` — Zero Colored Ambient Bounce!):**
   - **ALWAYS** attach 1–2 real project Style Anchor textures from `art-direction.md` (`Tier 2` existing asset + foliage bar) and generate cutouts on a **PURE SOLID FLAT WHITE `#FFFFFF`** background (NEVER cobalt-blue `#0848D8` for green/warm foliage, as blue screens cast cyan ambient bounce light onto leaves and bleed along fine tips! Reserve `blue` strictly for rare pure-white snow/cloud sprites).
   - Run `image_to_pbr.py --alpha-cutout --chroma-mode white --bg-tolerance 24 --alpha-feather 108 --dilate-px 18` (+ `--seat-bottom` for Terrain Detail grass cards so blades never float!) — applies exact White Un-Premultiply De-Matting + `alpha >= 248` core-only RGB dilation. Visually verify zero halo on dark green, warm brown, AND dark slate audit strips, then set `mipMapsPreserveCoverage = true` on import.

## 3. Android ASTC & Material Import Lock

- Import `_D` sRGB **ASTC `6×6`**, `_N` Linear NormalMap **ASTC `5×5`/`4×4`**, `_M` Linear **ASTC `6×6`** (`mipmapEnabled = true`, `isReadable = false`, `anisoLevel = 4`).
- Bind `_OcclusionMap = _M` (`_OcclusionStrength = 0.50–0.80`), enable `mat.enableInstancing = true`, and respect active pipeline (`URP` vs `BIRP`).

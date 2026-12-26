---
name: u3d-material-textures
description: "Shared Stage 2 surface, texture & material skill (used by u3d-asset-generation Step 4 AND u3d-terrain-craft Final layers): drives Template 4A-4D + image_to_pbr.py from art-direction.md for PBR / Hand-Painted / Toon / Palette-LUT materials, seamless anti-tile TerrainLayer textures (--make-seamless), 2.5D contours, pure-white #FFFFFF de-matted botanical cutouts, and Android ASTC import."
---

# Style-Aware Textures, Materials, `TerrainLayer`s & Cutouts (`Step 4`)

Single source of truth for 2D surface assets across [u3d-asset-generation](../u3d-asset-generation/SKILL.md) (Step 4) and [u3d-terrain-craft](../u3d-terrain-craft/SKILL.md) (Final `TerrainLayer`s).

Read `<project>/docs/art-direction.md`, [material & texture contract](references/material-and-texture-contract.md), [AI ref prompt templates](../../docs/AI_REF_PROMPT_TEMPLATES.md) (Template 4 via Quick Slice Index), and [pbr-and-weathering-lessons](../../lessons/pbr-and-weathering-lessons.md) (`L-PBR-01..06`).

## 1. Style-Driven Surface Branch (`art-direction.md -> pbrMode`)

Avoid `Mathf.Sin/Cos` fake carvings, dot-blob leaves, and Perlin-only Final ground textures. Branch by `art-direction.md`:
- **`full_pbr` / `painted_pbr`:** Generate flat orthographic art (`Template 4A–4D`) and bake `_D/_N/_M` via `<kit>/scripts/python/image_to_pbr.py` with the blended numeric knobs (`--delight`, `--weathering`, `--normal-strength`) from `art-direction.md`.
- **`clean_toon`:** Bake clean gradient Albedo (`--weathering 0.0`, `--normal-strength 0.0..0.8`).
- **`palette_lut`:** Skip `image_to_pbr.py`; author a shared `64²–256²` Palette LUT or Vertex Colors.

## 2. Four Surface Workflows (`image_to_pbr.py`)

1. **TerrainLayer & Wide Ground Tiles (`Template 4A`, `L-PBR-04`):** Keep tiles low-anchor (no lone high-contrast blotches that telegraph repeating grids), run `--size 512 --wrap-x --wrap-y --make-seamless 0.14 --delight 0.48..0.65 --tile-preview`, and inspect the 2×2 preview for zero seams before binding `<= 4` layers with staggered `tileSize`.
2. **Architectural Tileables & Trim Sheets (`Template 4A/4B`, `L-PBR-02`):** Give ashlar stone/plinths/cliffs dedicated square `512²` tileables; keep eave drip-tile bands along `V = 0..0.12` (`Repeat` U, `Clamp` V, no `--wrap-y` on horizontal trim sheets).
3. **2.5D Carved Ornament Cutouts (`Template 4C` on `#808080`):** Pass `--contour-out <part>.json --max-points 26` (automatically preserves largest connected silhouette + concave reflex vertices for `u3d-mesh-architecture`).
4. **Botanical Foliage & Grass Cutouts (`Template 4D` on Pure White `#FFFFFF`, `L-FOL-01`):** Attach 1–2 project Style Anchor textures from `art-direction.md` and generate on solid flat `#FFFFFF` (zero blue ambient bounce; reserve `blue` only for pure-white snow/cloud sprites). Run `--alpha-cutout --chroma-mode white --bg-tolerance 24 --dilate-px 18` (+ `--seat-bottom` for Terrain Detail grass — automatically shifts `_D`, `_N`, and `_M` together!). Verify zero halo against dark green, warm brown, and dark charcoal strips.

## 3. Automated Android ASTC Import & Material Lock

Run `<kit>/scripts/unity/Tools/AssetStudyTools.cs` (`ConfigurePbrTextureSetJson("<folder/stem>", isCutout, isHeroNormal)`) to lock `_D` sRGB ASTC `6×6`, `_N` Linear ASTC `5×5`/`4×4`, `_M` Linear ASTC `6×6`, `mipmapEnabled = true`, `isReadable = false`, and `mipMapsPreserveCoverage = true` for cutouts. Bind `_OcclusionMap = _M`, enable `mat.enableInstancing = true`, and match the active pipeline (URP or BIRP).

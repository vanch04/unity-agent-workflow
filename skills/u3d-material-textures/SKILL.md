---
name: u3d-material-textures
description: "Shared Stage 2 surface, texture & material skill (used by u3d-asset-generation Step 4 AND u3d-terrain-craft Final layers): drives Template 4A-4D + image_to_pbr.py from art-direction.md for PBR / Hand-Painted / Toon / Palette-LUT materials, seamless anti-tile TerrainLayer textures (--make-seamless), 2.5D contours, pure-white #FFFFFF de-matted botanical cutouts, and Android ASTC import."
---

# Style-Aware Textures, Materials, `TerrainLayer`s & Cutouts (`Step 4`)

Single source of truth for 2D surface assets across [u3d-asset-generation](../u3d-asset-generation/SKILL.md) (Step 4) and [u3d-terrain-craft](../u3d-terrain-craft/SKILL.md) (Final `TerrainLayer`s).

Read `<project>/docs/art-direction.md`, [material & texture contract](references/material-and-texture-contract.md), [AI ref prompt templates](../../docs/AI_REF_PROMPT_TEMPLATES.md) (Template 4 via Quick Slice Index), and [pbr-and-weathering-lessons](../../lessons/pbr-and-weathering-lessons.md) (`L-PBR-01..06`).

## 1. Style-Driven Surface Branch (`art-direction.md -> pbrMode`)

**Orchestrator-Supplied Image Handshake:** NEVER call external AI image generation inside Builder CLI and NEVER substitute procedural Cycles noise for missing raw texture plates. If any required plate (`Template 4A–4D`), trim sheet, or cutout is missing under `artifacts/references/<sceneId>/`, STOP with `status: "blocked"` and list `{targetPath, type, resolution, bgColor, promptSpec}` in `blockers`. Once delivered, run `<kit>/scripts/python/image_to_pbr.py` to produce `_D/_N/_M`.

Avoid `Mathf.Sin/Cos` fake carvings, dot-blob leaves, and Perlin-only Final ground textures:
- **`full_pbr` / `painted_pbr`:** Bake Orchestrator-supplied orthographic raw plates via `image_to_pbr.py` using `--delight`, `--weathering`, `--normal-strength` from `art-direction.md`.
- **`clean_toon`:** Clean gradient Albedo (`--weathering 0.0`, `--normal-strength 0.0..0.8`).
- **`palette_lut`:** Skip `image_to_pbr.py`; author a `64²–256²` Palette LUT or Vertex Colors.

## 2. Four Surface Workflows (`image_to_pbr.py`)

1. **TerrainLayer Tiles (`4A`, `L-PBR-04`):** Low-anchor tiles; `--size 512 --wrap-x --wrap-y --make-seamless 0.14 --delight 0.48..0.65 --tile-preview`; verify 2×2 preview seam-free before binding `<= 4` layers with staggered `tileSize`.
2. **Arch Tileables & Trim Sheets (`4A/4B`, `L-PBR-02`):** Square `512²` tileables for masonry/plinths/cliffs; eave drip-tile bands along `V = 0..0.12` (`Repeat` U, `Clamp` V, no `--wrap-y`).
3. **2.5D Carved Cutouts (`4C` on `#808080`):** Pass `--contour-out <part>.json --max-points 26` (preserves largest silhouette + concave reflex vertices).
4. **Foliage & Grass Cutouts (`4D` on `#FFFFFF`, `L-FOL-01`):** Attach 1–2 Style Anchors on flat `#FFFFFF` (`blue` only for pure-white snow/clouds). Run `--alpha-cutout --chroma-mode white --bg-tolerance 24 --dilate-px 18` (+ `--seat-bottom` for Terrain Detail grass, shifting `_D/_N/_M` together). Verify 0 halo on dark green, warm brown, and charcoal strips.

## 3. Automated Android ASTC Import & 1-Atlas Custom Shader (`L-MESH-18`)

- Run `<kit>/scripts/unity/Tools/AssetStudyTools.cs` (`ConfigurePbrTextureSetJson("<folder/stem>", isCutout, isHeroNormal)`) → `_D` sRGB ASTC `6×6`, `_N` Linear ASTC `5×5`/`4×4`, `_M` Linear ASTC `6×6`, `mipmapEnabled = true`, `isReadable = false`, `mipMapsPreserveCoverage = true` (cutouts), `_OcclusionMap = _M`, `enableInstancing = true`.
- **Preferred Hero/Prop Packaging (`1 Material = 1 Draw Call/LOD`, zero LOD slot-swap bugs):** Keep full Component/Material Decomposition (`L-MESH-17`), pack decomposed `_D/_N/_M` tiles into **1 power-of-2 grid Atlas** (`2×2` or `4×2` in `2048×1024`), pass `tile_col_row=(col, row)` to Blender `PartBuilder` (`UV0` tiling, `UV1` lightmap, `UV2`/`TEXCOORD2` tile coords), and bind **1 GPU-instanced multi-material atlas shader** (`frac(uv0)` + half-texel inset + `tex2Dgrad` for zero mip-bleed seams + per-tile `Metallic`/`Smoothness`/`BumpScale`).

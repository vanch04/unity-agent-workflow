# Style-Aware Material, Anti-Tile Texture & Cutout Contract

Reference for [u3d-material-textures](../SKILL.md) (shared by `u3d-asset-generation` Step 4 and `u3d-terrain-craft` Final `TerrainLayer` assets).

## 1. `image_to_pbr.py` Preset Profiles by Surface Type

| Surface Type | Template | Recommended `image_to_pbr.py` Flags | Unity Import & Material Contract |
| :--- | :---: | :--- | :--- |
| **TerrainLayer Ground (Base/Dirt/Moss/Cobble)** | `4A` (Low-Anchor!) | `--size 512 --wrap-x --wrap-y --make-seamless 0.14 --delight 0.48..0.65 --normal-strength <knob> --weathering <knob> --smoothness 0.08..0.16 --tile-preview` | `ASTC 6×6` `_D`/`_M`, `ASTC 5×5` `_N`, `Repeat`, `anisoLevel=4`, staggered `tileSize` (`9–16 m`), pair with `URP/BIRP_MobileTerrainAntiTile.shader` (`L-TER-05`) |
| **Architectural Tileable (Stone / Roof / Cliff / Wood)** | `4A` | `--size 512 --wrap-x --wrap-y --make-seamless 0.12 --delight <knob> --normal-strength <knob> --weathering <knob> --weather-style {roof,stone,wood,gold}` | Dedicated square `512²` for ashlar/cliff (`L-PBR-02`); `_OcclusionMap = _M`, `enableInstancing = true` |
| **Architectural Trim Sheet (Horizontal Bands)** | `4B` | `--size 1024 --wrap-x --delight <knob> --normal-strength <knob> --weathering <knob>` (no `--wrap-y` so bands don't bleed vertically!) | `Repeat` U, `Clamp` V; `wa dang` eave discs locked at `V = 0..0.12` |
| **2.5D Carved Ornament Cutout (`#808080`)** | `4C` | `--size 512 --delight <knob> --normal-strength <knob> --contour-out <part>.json --max-points 26` | `Clamp` UV; pair face with tileable trim material on extruded side bevels (`L-MESH-08`) |
| **Botanical Foliage / Grass 2×2 Atlas (Pure White `#FFFFFF`)** | `4D` | `--size 1024 --alpha-cutout --chroma-mode white --bg-tolerance 24 --alpha-feather 108 --dilate-px 18 [--seat-bottom] --delight <knob> --normal-strength <knob>` *(reserve `blue` only for pure-white snow/cloud sprites)* | Run `AssetStudyTools.ConfigurePbrTextureSetJson(..., isCutout: true)`: `alphaIsTransparency=true`, `mipMapsPreserveCoverage=true`, `alphaTestReferenceValue=0.42`, `ASTC 6×6`; bind `URP/BIRP_MobileFoliageCutout.shader` or `URP/BIRP_MobileTerrainGrassBlended.shader` |

## 2. Low-Anchor Anti-Tile Discipline (`L-PBR-04`)

1. **Eliminate Standout Mid-Frequency Anchors:** Before baking a Terrain tile, inspect the generated `Template 4A` image for any lone dark crack, giant rock, bright petal clump, or uneven brightness corner — these create instant diagonal grid stripes when tiled `5×5` across wide isometric maps!
2. **Enforce Mathematical Edge Continuity:** Always pass `--make-seamless 0.12..0.16` + `--wrap-x --wrap-y` + `--tile-preview` on AI-generated seamless tiles and visually inspect the 2×2 preview for `0` seam lines.
3. **Flatten Broad Luminance Drift:** Terrain tiles tolerate stronger `--delight` (`0.48–0.65`) than hero props so all 4 quadrants match brightness identically, letting the Terrain Shader's **World-Space Macro Color Modulation** provide organic large-scale tonal variation without ever repeating!

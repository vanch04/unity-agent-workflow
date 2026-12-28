# Visual Style Preset — Semi-Realistic Weathered PBR (`semi_realistic_pbr`)

> Tier-3 Art Style (`lessons/art-styles/`). Reference examples: *JX1 3D, Black Myth, realistic mobile ARPG / historical MMORPG*.

## Numeric Knob Signature (Weight `1.0`)
- `pbrMode`: `full_pbr` | `weathering`: `0.55` | `normalStrength`: `4.8` | `delight`: `0.45` | `bevelFactor`: `1.0` | `wrapLighting`: `0.25` | `polyBudgetFactor`: `1.0`

## Pipeline Contract
- **Shaders:** `Universal Render Pipeline/Lit` (or BIRP `Standard`) + `URP_MobileFoliageCutout` (`_WrapLighting 0.30–0.40`, `_Translucency 0.25–0.35`).
- **Textures (`image_to_pbr.py`):** Full `_D` (sRGB), `_N` (Multi-Scale Scharr Normal), `_M` (R=Metallic, G=Cavity AO, A=Smoothness). Enable `--weathering 0.45–0.70` with `--weather-style {roof,stone,wood,gold}` for aged mortar, moss, damp plinth bases, and roughness contrast (`L-PBR-01`).
- **Mesh & Silhouette:** Crisp realistic proportions (`1:1` structural thickness), authentic moldings, recessed portals, `256–512 px/m` texel density.
- **Foliage:** Detailed 2×2 botanical cutout branch/blossom sprays on pure-white `#FFFFFF` (`--alpha-cutout --chroma-mode white --dilate-px 14`; reserve `#0848D8` only for rare pure-white snow/cloud sprites), fissured bark PBR, multi-axis volumetric canopy clusters + spherical normals.

## Infusion Rules (When Used as a `10%–35%` Secondary Style)
- Adds realistic specular/roughness separation (glazed tiles, satin gilt bronze, damp stone vs. matte plaster) and fine carved Normal depth underneath a stylized or hand-painted Albedo.

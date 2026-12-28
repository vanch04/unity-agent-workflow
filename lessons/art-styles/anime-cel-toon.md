# Visual Style Preset — Anime / Cel-Shaded Toon (`anime_cel_toon`)

> Tier-3 Art Style (`lessons/art-styles/`). Reference examples: *Genshin Impact, Zelda: Breath of the Wild, Honkai: Star Rail, Ni no Kuni*.

## Numeric Knob Signature (Weight `1.0`)
- `pbrMode`: `clean_toon` | `weathering`: `0.00` | `normalStrength`: `0.6` | `delight`: `0.25` | `bevelFactor`: `1.15` | `wrapLighting`: `0.60` | `polyBudgetFactor`: `0.85`

## Pipeline Contract
- **Shaders:** Custom lightweight **URP Cel / Toon Shader** (`ForwardLit` + `ShadowCaster`, SRP Batcher + GPU Instancing): crisp 2-band or 3-band stepped diffuse ramp (`smoothstep(threshold - feather, threshold + feather, ndl)`), tinted shadow color (cool lavender/cerulean/warm rose, never dark grey), crisp Rim Light, and optional subtle inverted-hull or edge outline on hero silhouettes.
- **Textures:** Clean, smooth color blocks & gentle gradients in `_D`. **FORBID gritty `--weathering` dirt/moss noise and heavy Normal maps!** Use clean painted line accents or ultra-light normals (`0.0–0.8`) only on large architectural reliefs.
- **Mesh & Silhouette:** Razor-clean silhouettes, smooth bevels, bold color-blocked trim bands, clean flat/curved roof planes with graphic tile rhythm rather than bumpy micro-detail.
- **Foliage:** Ghibli / BotW cloud-puff clusters! Soft stylized leaf/petal clumps on pure-white `#FFFFFF` (`--chroma-mode white`; reserve `#0848D8` only for rare pure-white snow/cloud sprites) with **`92%–98%` Spherical Crown Normals** so the entire canopy shades in 2–3 clean cel bands with glowing sunlit rim caps.

## Infusion Rules (When Used as a `10%–35%` Secondary Style)
- Cleans up visual clutter, adds soft crisp rim highlights and vibrant chromatic shadow tints, and shifts foliage lighting toward unified cloud-like spherical shading.

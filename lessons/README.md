# Tier 3 — Cross-Project Engineering Lessons & Style Guides (`lessons/`)

On-demand Tier 3 knowledge mapped by [skill-router.json](../skills/skill-router.json):

| Tier | Location | Budget | When to Read |
| :--- | :--- | :---: | :--- |
| **Tier 1 (Core)** | `skills/u3d-*/SKILL.md` (`6`) | `<= 4.5 KB` | Stage kickoff |
| **Tier 2 (Specialized)** | `skills/u3d-*/SKILL.md` (`14`) | `<= 4.5 KB` | Active sub-step only |
| **Tier 3 (Lessons & Styles)** | `lessons/` (`7` domain + `1` biome + `6` arch + `5` art) | `<= 9 KB` | On-demand troubleshooting / risk checks; `art-styles/` & `biome-recipes.md` baked once at `HC-0` into `docs/art-direction.md` |

## Domain Lessons (`7` files — `58` lessons, biome & architecture agnostic)

| File | Scope | Mapped Skills |
| :--- | :--- | :--- |
| [mesh-and-roof-lessons.md](mesh-and-roof-lessons.md) | Compound roof valleys, `Pt(u,t)` soffits/rafters, world-parallel UVs, 2.5D bevel rims, modular semantic prefabs, LH winding & Z-fighting (`L-MESH-01..11`) | `u3d-mesh-architecture`, `u3d-asset-generation` |
| [proportion-and-ref-lessons.md](proportion-and-ref-lessons.md) | 5-View (`2A+2B`), Plinth-Anchored 50/50 overlays, `16:9 RenderTexture`, crop-locked sub-parts, turnaround-first & permanent archival (`L-REF-01..06`) | `u3d-ref-blueprint`, `u3d-study-verification`, `u3d-asset-generation` |
| [pbr-and-weathering-lessons.md](pbr-and-weathering-lessons.md) | Weathering patina, square masonry & eave trim-band lock, ASTC/instancing, `--make-seamless`, `_MainTex_ST` slabs, continuous curbs & world-space arch weathering (`L-PBR-01..07`) | `u3d-material-textures`, `u3d-urp-rendering`, `u3d-birp-rendering` |
| [layout-spatial-lessons.md](layout-spatial-lessons.md) | Homography, `elevationTiers` (`world3d`), plausibility & urban frontage, 4-angle turntable, modular wall/fence seams & prefab stairs (`L-LAY-01..11`) | `u3d-level-layout`, `u3d-camera-calib`, `u3d-spatial-architecture`, `u3d-asset-library-ops`, `u3d-world-expansion` |
| [unity-cli-and-ops-lessons.md](unity-cli-and-ops-lessons.md) | Unity 6 CLI/PowerShell, Design-First direct placement, `Hash128` indexing & offline query, multi-scene isolation, Pre-HC Self-QA & `ask_question` UI (`L-CLI-01..06`) | `u3d-scene-director`, `u3d-asset-library-ops`, `u3d-world-expansion`, `u3d-qa-release` |
| [foliage-and-organic-lessons.md](foliage-and-organic-lessons.md) | Pure-white `#FFFFFF` cutouts, leader trunks, volumetric clusters, spherical normals, Hero/Grove budgets, domain-warped FBM grass & pure-leaf silhouette integrity (`L-FOL-01..09`) | `u3d-foliage-craft`, `u3d-study-verification`, `u3d-environment-life` |
| [terrain-lessons.md](terrain-lessons.md) | Ref PBR terrain, cliff anti-stretching `> 40°`, biome masks & smooth coastlines, `-0.03 m` pad drop, `URP/BIRP_MobileTerrainAntiTile`, live Contact AO & `_TerrainColorMap` grass blend (`L-TER-01..08`) | `u3d-terrain-craft`, `u3d-level-layout`, `u3d-world-expansion` |

## Visual Art Styles (`lessons/art-styles/` — read only at `HC-0`)

- `semi_realistic_pbr` ([semi-realistic-pbr.md](art-styles/semi-realistic-pbr.md)) · `handpainted_stylized` ([handpainted-stylized.md](art-styles/handpainted-stylized.md)) · `anime_cel_toon` ([anime-cel-toon.md](art-styles/anime-cel-toon.md)) · `lowpoly_flat_minimal` ([lowpoly-flat-minimal.md](art-styles/lowpoly-flat-minimal.md)) · `ink_wash_painterly` ([ink-wash-painterly.md](art-styles/ink-wash-painterly.md)).

## Environment & Biome Recipes (`lessons/biome-recipes.md` — read only at `HC-0`)

- [biome-recipes.md](biome-recipes.md): 7 core biomes (`temperate_jiangnan`, `autumn_mountain`, `alpine_snow`, `arid_desert`, `steppe_grassland`, `highland_jungle`, `urban_ruins`) locking 4 `TerrainLayer` roles, `_Layer2Tint` Contact AO, macro warm/cool tints, foliage/3D grass density, cliff/water spec, lighting/fog mood & `--biome` mask flags.

## Architectural Styles (`lessons/arch-styles/` — load 1 active style only)

- `east_asian_classical` ([east-asian-classical.md](arch-styles/east-asian-classical.md)) · `wuxia_jiangnan_town` ([wuxia-jiangnan-town.md](arch-styles/wuxia-jiangnan-town.md)) · `wuxia_frontier_desert` ([wuxia-frontier-desert.md](arch-styles/wuxia-frontier-desert.md)) · `wuxia_nomad_tribal` ([wuxia-nomad-tribal.md](arch-styles/wuxia-nomad-tribal.md)) · `european_medieval` ([european-medieval-fantasy.md](arch-styles/european-medieval-fantasy.md)) · `modern_urban_scifi` ([modern-urban-scifi.md](arch-styles/modern-urban-scifi.md)).

## Maintenance Protocol

1. Add or refine an entry only when a real bug or review catch exposes a reusable root cause.
2. Keep each entry concise (`Cause / Fix / Check`, biome/project agnostic) and keep every lesson file `<= 9 KB` (enforced by `validate_pack.py --self-test`).

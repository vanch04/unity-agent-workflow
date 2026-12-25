# Tier 3 — Cross-Project Engineering Lessons & Architectural Styles (`lessons/`)

This directory is **Tier 3** of the portable 3-tier knowledge architecture:

| Tier | Location | Purpose & Size Discipline | When Agents Read It |
| :--- | :--- | :--- | :--- |
| **Tier 1 (Core Orchestrators)** | `skills/u3d-*/` (`6` core in `skill-router.json`) | Stage flow, `HC-0..HC-3` human gates, delegation (`<= 6 KB` / skill) | At stage kickoff |
| **Tier 2 (Specialized Skills)** | `skills/u3d-*/` (`14` specialized in `skill-router.json`) | Domain procedures, Art Direction, blueprint, textures/materials, terrain, foliage, Mobile platform (`<= 6 KB` / skill) | Only for active sub-step via `skills/skill-router.json` |
| **Tier 3 (Lessons & Styles)** | `lessons/` (`7` domain files + `3` arch-styles + `5` art-styles) | Cross-project bug fixes, visual pitfalls, style grammar, shading presets (`<= 12 KB` / file) | Mapped in `skills/skill-router.json`; `art-styles/` are blended ONCE at `HC-0` into `<project>/docs/art-direction.md`! |

> **Why Tier 3 Exists (Anti-Bloat + Cross-Project Memory):**
> Putting every bug fix inside `SKILL.md` bloats skills past `6 KB` and causes context decay. Putting fixes only in `<project>/artifacts/game-progress.md` traps lessons inside one project so future projects repeat the same mistakes. Tier 3 distills every verified fix into a compact, cross-project **Symptom → Root Cause → Proven Fix → Regression Check** catalog.

## Domain Lesson Files (`lessons/`)

| File | Scope | Mapped Skills (`skills/skill-router.json`) |
| :--- | :--- | :--- |
| [mesh-and-roof-lessons.md](mesh-and-roof-lessons.md) | Compound roof valleys, interior fascia suppression, `Pt(u,t)` soffits/rafters, world-parallel roof tile UVs, planar stone UVs, 2.5D trim-rim bevels, **Modular Semantic Component Prefabs, automated LH outward-winding & Coplanar Z-fighting audits** (`L-MESH-01..11`) | `u3d-mesh-architecture`, `u3d-asset-generation`, `u3d-asset-library-ops` |
| [proportion-and-ref-lessons.md](proportion-and-ref-lessons.md) | 5-View (`Rear` + `90° Top-Down`) blind-spot prevention, **Plinth-Anchored 50/50 Sub-Band Overlays**, `16:9 RenderTexture` anti-squish, crop-locked sub-refs, **Turnaround-First for ALL UniqueAssets (incl. trees) & permanent git-tracked `artifacts/references/` storage** (`L-REF-01..06`) | `u3d-ref-blueprint`, `u3d-study-verification`, `u3d-asset-generation` |
| [pbr-and-weathering-lessons.md](pbr-and-weathering-lessons.md) | Anti-sterile weathering/patina, `wa dang` eave UV lock, ASTC & shaders, Low-Anchor `--make-seamless` tiles, `_MainTex_ST` world-UV slabs, **Pre-Placement Curb/Decal Audit & Continuous 3D Beveled Strip Meshes** (`L-PBR-01..06`) | `u3d-material-textures`, `u3d-urp-rendering`, `u3d-birp-rendering` |
| [layout-spatial-lessons.md](layout-spatial-lessons.md) | Homography anchors, multi-tier `elevationTiers`, Gate 2.5 plausibility & urban frontage (`L-LAY-10`), 4-angle turntable & Z-up preservation, modular wall/fence seams, **Native Prefab Stairs, Equal Courtyard Elevations & Live Container Verification** (`L-LAY-01..11`) | `u3d-level-layout`, `u3d-camera-calib`, `u3d-spatial-architecture`, `u3d-asset-library-ops`, `u3d-world-expansion` |
| [unity-cli-and-ops-lessons.md](unity-cli-and-ops-lessons.md) | Unity `6000.x` CLI quoting, **Design-First Direct Source Placement**, `Hash128` incremental indexing & offline query, Multi-Scene isolation, **Mandatory Pre-HC Self-QA (`VerifySceneGeometry.cs`)**, & **Interactive `ask_question` Checkpoints + Permanent Ref Archival** (`L-CLI-01..06`) | `u3d-scene-director`, `u3d-asset-library-ops`, `u3d-world-expansion`, `u3d-qa-release` |
| [foliage-and-organic-lessons.md](foliage-and-organic-lessons.md) | **Pure-White `#FFFFFF` De-Matted Cutouts + Style Anchors + `--seat-bottom`**, continuous leader trunks, volumetric multi-axis crown cards, spherical normals, Dual-Tier Hero/Grove budgets, multi-hue forests, & **Anchor-Driven Intentional Grass Composition + Terrain-Blended 3D Tufts + `verify_terrain_grass_blend.py`** (`L-FOL-01..08`) | `u3d-foliage-craft`, `u3d-study-verification`, `u3d-environment-life` |
| [terrain-lessons.md](terrain-lessons.md) | Ref-extracted 4-layer Terrain PBR, cliff UV anti-stretching `> 40°`, biome masks, `-0.03 m` pad drop, water basins + `URP/BIRP_MobileTerrainAntiTile`, swatch-audited organic splatting + live Contact Moss AO, & **World-Space `_TerrainColorMap` Photometric Grass Blending + Blend Self-QA** (`L-TER-01..08`) | `u3d-terrain-craft`, `u3d-level-layout`, `u3d-world-expansion` |

## Visual Art Styles & Layered Style-Mix (`lessons/art-styles/`)

> Read **ONLY during `Phase 0 (HC-0)`** via `u3d-art-direction` to bake `1 Primary (50–80%) + 1–2 Secondary Infusions (10–35%)` into `<project>/docs/studies/art-direction.md` (`<= 2.5 KB`). Downstream Stages 1–4 read ONLY `art-direction.md`!

| Visual Style Key (`skill-router.json`) | File | Core Shader & Surface Identity |
| :--- | :--- | :--- |
| `semi_realistic_pbr` | [art-styles/semi-realistic-pbr.md](art-styles/semi-realistic-pbr.md) | Full `_D/_N/_M` weathered PBR (`URP/Lit`), realistic glaze/roughness contrast |
| `handpainted_stylized` | [art-styles/handpainted-stylized.md](art-styles/handpainted-stylized.md) | Brushwork-first Albedo, soft normals, warm/cool tinted shadows, chunky bevels |
| `anime_cel_toon` | [art-styles/anime-cel-toon.md](art-styles/anime-cel-toon.md) | Clean 2–3 band Cel/Toon shading, Rim Light, zero gritty weathering, cloud-puff foliage |
| `lowpoly_flat_minimal` | [art-styles/lowpoly-flat-minimal.md](art-styles/lowpoly-flat-minimal.md) | Faceted flat normals, Palette LUT / Vertex Color (skip PBR!), `25–45%` poly budget |
| `ink_wash_painterly` | [art-styles/ink-wash-painterly.md](art-styles/ink-wash-painterly.md) | Mineral pigment restraint, ink-edge Fresnel rim, misty depth separation, calligraphic silhouettes |

## Architectural Style Compendium (`lessons/arch-styles/`)

> Load **ONLY the 1 style file** matching the active project's genre during **Phase 0 (`HC-0`)** and **Stage 2 (`u3d-ref-blueprint` / `u3d-mesh-architecture`)** via `skills/skill-router.json -> architecturalStyles` so AI never replaces real architectural motifs with generic cones or boxes!

| Style Key (`skill-router.json`) | File | Target Genres & Structural Grammar |
| :--- | :--- | :--- |
| `east_asian_classical` | [arch-styles/east-asian-classical.md](arch-styles/east-asian-classical.md) | Chinese / Vietnamese Wuxia & Imperial Palaces (`Wu Dian`, `Xie Shan`, `Xuan Shan`, `Bao Sha`, `Thiên Tỉnh`, `Dougong`, `Chiwen`, `Qiao Jiao`, `Xuan Yu`, `Que Ti`, `Wa Dang`) |
| `european_medieval` | [arch-styles/european-medieval-fantasy.md](arch-styles/european-medieval-fantasy.md) | Tudor Half-Timbered Villages, Stone Keeps, Gothic Castles (jetties, steep `45°–60°` gables, quoins, corbels, dormers, wrought iron) |
| `modern_urban_scifi` | [arch-styles/modern-urban-scifi.md](arch-styles/modern-urban-scifi.md) | Contemporary Cityscapes, Industrial Warehouses, Cyberpunk & Stylized Sci-Fi (modular curtain walls, parapets, chamfered hulls, grounded conduits) |

## Maintenance Protocol (When & How to Add a Lesson)

1. **Trigger:** Add or refine an entry whenever **(a)** a human reviewer catches a defect at `HC-1`/`HC-2`/`HC-3`, **(b)** a self-audit Reject/Redo loop exposes a non-obvious root cause, or **(c)** a Unity 6 / CLI / script quirk breaks execution.
2. **Format:** Keep every entry under **8 lines** using `ID` + **Symptom / Root Cause / Proven Fix / Regression Check**. Never dump project-specific session logs here (those belong in `<project>/artifacts/game-progress.md`).
3. **Deduplicate & Cap:** Merge overlapping lessons into one stronger rule; keep every lesson file **`<= 12 KB`** (enforced by `python -B <kit>/scripts/python/validate_pack.py --self-test`).

# Tier 3 — Cross-Project Engineering Lessons & Architectural Styles (`lessons/`)

This directory is **Tier 3** of the portable 3-tier knowledge architecture:

| Tier | Location | Purpose & Size Discipline | When Agents Read It |
| :--- | :--- | :--- | :--- |
| **Tier 1 (Core Orchestrators)** | `skills/u3d-*/` (`6` core in `skill-router.json`) | Stage flow, `HC-0..HC-3` human gates, delegation (`<= 6 KB` / skill) | At stage kickoff |
| **Tier 2 (Specialized Skills)** | `skills/u3d-*/` (`9` specialized in `skill-router.json`) | Domain procedures, contracts, tool flags (`<= 6 KB` / skill) | Only for active sub-step via `skills/skill-router.json` |
| **Tier 3 (Lessons & Styles)** | `lessons/` (`4` domain files + `3` style playbooks) | Hard-won cross-project bug fixes, visual pitfalls, style grammar, engine/CLI gotchas (`<= 12 KB` / file) | Mapped per skill in `skills/skill-router.json` (`"lessons"` & `"architecturalStyles"`) — read ONLY the 1 domain file + 1 active style file! |

> **Why Tier 3 Exists (Anti-Bloat + Cross-Project Memory):**
> Putting every bug fix inside `SKILL.md` bloats skills past `6 KB` and causes context decay. Putting fixes only in `<project>/artifacts/game-progress.md` traps lessons inside one project so future projects repeat the same mistakes. Tier 3 distills every verified fix into a compact, cross-project **Symptom → Root Cause → Proven Fix → Regression Check** catalog.

## Domain Lesson Files (`lessons/`)

| File | Scope | Mapped Skills (`skills/skill-router.json`) |
| :--- | :--- | :--- |
| [mesh-and-roof-lessons.md](mesh-and-roof-lessons.md) | Compound roof valleys, interior fascia suppression, `Pt(u,t)` soffits/rafters, world-parallel roof tile UVs, world-planar stone UVs, 2.5D trim-rim bevel UVs & Concave-Safe Simplify, complete ridge continuity, Unity 6 Mesh baking (`L-MESH-01..09`) | `u3d-mesh-architecture`, `u3d-asset-generation`, `u3d-asset-library-ops` |
| [proportion-and-ref-lessons.md](proportion-and-ref-lessons.md) | 5-View (`Rear` + `90° Top-Down`) blind-spot prevention, **Plinth-Anchored 50/50 Sub-Band Overlays**, `16:9 RenderTexture` anti-squish, crop-locked sub-refs (`L-REF-01..05`) | `u3d-ref-pbr-extraction`, `u3d-study-verification`, `u3d-asset-generation` |
| [pbr-and-weathering-lessons.md](pbr-and-weathering-lessons.md) | Anti-sterile natural weathering/patina after `--delight`, crevice AO & roughness contrast, `wa dang` eave UV lock, ASTC & URP/BIRP shaders (`L-PBR-01..03`) | `u3d-ref-pbr-extraction`, `u3d-urp-rendering`, `u3d-birp-rendering` |
| [layout-and-unity-cli-lessons.md](layout-and-unity-cli-lessons.md) | Homography anchors, multi-tier `elevationTiers` parallax & ray ambiguity, Gate 2.5 architectural plausibility audits, Unity `6000.7` API deprecations, PowerShell 5.1 CLI quoting (`L-LAY-01..04`, `L-CLI-01..02`) | `u3d-level-layout`, `u3d-camera-terrain-calib`, `u3d-spatial-architecture`, `u3d-qa-release`, `u3d-scene-director` |

## Architectural Style Compendium (`lessons/styles/`)

> Load **ONLY the 1 style file** matching the active project's genre during **Phase 0 (`HC-0`)** and **Stage 2 (`u3d-ref-pbr-extraction` / `u3d-mesh-architecture`)** via `skills/skill-router.json -> architecturalStyles` so AI never replaces real architectural motifs with generic cones or boxes!

| Style Key (`skill-router.json`) | File | Target Genres & Structural Grammar |
| :--- | :--- | :--- |
| `east_asian_classical` | [styles/east-asian-classical.md](styles/east-asian-classical.md) | Chinese / Vietnamese Wuxia & Imperial Palaces (`Wu Dian`, `Xie Shan`, `Xuan Shan`, `Bao Sha`, `Thiên Tỉnh`, `Dougong`, `Chiwen`, `Qiao Jiao`, `Xuan Yu`, `Que Ti`, `Wa Dang`) |
| `european_medieval` | [styles/european-medieval-fantasy.md](styles/european-medieval-fantasy.md) | Tudor Half-Timbered Villages, Stone Keeps, Gothic Castles (jetties, steep `45°–60°` gables, quoins, corbels, dormers, wrought iron) |
| `modern_urban_scifi` | [styles/modern-urban-scifi.md](styles/modern-urban-scifi.md) | Contemporary Cityscapes, Industrial Warehouses, Cyberpunk & Stylized Sci-Fi (modular curtain walls, parapets, chamfered hulls, grounded conduits) |

## Maintenance Protocol (When & How to Add a Lesson)

1. **Trigger:** Add or refine an entry whenever **(a)** a human reviewer catches a defect at `HC-1`/`HC-2`/`HC-3`, **(b)** a self-audit Reject/Redo loop exposes a non-obvious root cause, or **(c)** a Unity 6 / CLI / script quirk breaks execution.
2. **Format:** Keep every entry under **8 lines** using `ID` + **Symptom / Root Cause / Proven Fix / Regression Check**. Never dump project-specific session logs here (those belong in `<project>/artifacts/game-progress.md`).
3. **Deduplicate & Cap:** Merge overlapping lessons into one stronger rule; keep every lesson file **`<= 12 KB`** (enforced by `python -B <kit>/scripts/python/validate_pack.py --self-test`).

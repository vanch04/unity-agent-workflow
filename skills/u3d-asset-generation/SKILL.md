---
name: u3d-asset-generation
description: "Stage 2 closed-loop scratch asset factory orchestrator for Unity 6 Mobile: enforces No Silent Downgrade, Max 1-2 Assets/Batch, art-direction.md style-mix lock, and HC-2 Study Approval while delegating Steps 1-3 to u3d-ref-blueprint, Step 4 to u3d-material-textures, Steps 5-7 to u3d-mesh-architecture or u3d-foliage-craft, and Step 8 to u3d-study-verification."
---

# Unity Asset Generation (Stage 2 Orchestrator)

Produce clean, stylistically authentic, Mobile-ready Unity 6 3D assets from visual references — never wasteful over-tessellated geometry, and never bare blocky placeholders.

Place ALL scratch AI outputs strictly inside **`Assets/_AI_Generated/`** (`Maps/<sceneId>/UniqueAssets/` or `Shared/Generated/` in Type B repos, or `Assets/_AI_Generated/<Map>/` in Type A greenfield), persistent turnarounds/raw plates in **`artifacts/references/<sceneId>/turnarounds/<assetId>/`** (tracked in Git, never left only in ephemeral cache!), contour JSONs in `Assets/Data/Contours/`, Study Scenes in `Assets/Scenes/Studies/`, and project builders in `<project>/AgentBuilders/`. **3-Tier Sourcing Priority:** ALWAYS check [u3d-asset-library-ops](../u3d-asset-library-ops/SKILL.md) first (`Tier 1` Direct Existing → `Tier 2` Reference-Guided Upgrade attaching the existing asset + project style anchors → `Tier 3` Full Scratch ONLY when zero library match exists).

## Non-Negotiable Guardrails (`NO SILENT DOWNGRADE` & `HC-2`)

1. **NO SILENT DOWNGRADE:** **NEVER** skip 5-View Turnaround/Pixel-Ruler Lock, `image_to_pbr.py --weathering` Carved PBR + 2.5D Contours, Compound Roof & Bevel-Rim Mesh Hygiene, or the isolated Study Scene Plinth-Anchored 50/50 Overlay + 4-Junction Zoom Audit just to rush a whole map in one prompt! **NEVER** substitute procedural `CreatePrimitive` boxes or `Mathf.Sin/Cos` fake carvings for Final Hero/Secondary assets.
2. **MAX 1–2 ASSETS PER BATCH:** Author **at most 1–2 Hero/Secondary assets per batch**. Update `<project>/docs/studies/<map>-production-plan.md` after each batch.
3. **ACTIVE ART DIRECTION & ARCHITECTURAL STYLE LOCK:** Read `<project>/docs/studies/art-direction.md` (locked at `HC-0` via [u3d-art-direction](../u3d-art-direction/SKILL.md)) AND the single matching `lessons/arch-styles/<style>.md` so every shader, texture/weathering knob, bevel, and foliage canopy obeys the locked `visualStyleMix` — never hardcode weathered PBR when the project is Anime/Cel, Hand-Painted, Low-Poly, or Ink-Wash!
4. **MANDATORY `HC-2` STOP & AI REPORT:** After EVERY batch passes Step 8 self-audit, run `<kit>/scripts/unity/Checks/ExportAiAssetReport.cs` to refresh `artifacts/ai-asset-report.md` & `.json`, present the Study `16:9` Lineup + 50/50 Overlay + 4-Junction Audit + Ref-vs-3D + `AuditMobileBudget` proofs, and **STOP at `HC-2` for explicit user approval** before starting the next batch!

## Delegated 8-Step Asset Pipeline (Load Only the Active Child Skill!)

Load each specialized child skill and its mapped Tier-3 lesson file only when entering its phase:

| Steps | Phase & Deliverables | Load Specialized Skill + Tier-3 Lessons | Gate Before Moving On |
| :--- | :--- | :--- | :--- |
| **Steps 1–3** | Crop/clarify ref → **3-View or 5-View Turnaround (`2A + 2B` with `Rear` & `90° Top-Down Roof Plan`)** → **Plinth-Anchored `0.5 m` Pixel-Ruler** → Crop-locked Sub-Parts & **Roof Topology Plan** (`docs/studies/<slug>.md`) | [u3d-ref-blueprint](../u3d-ref-blueprint/SKILL.md) + [proportion-and-ref-lessons](../../lessons/proportion-and-ref-lessons.md) + active `lessons/arch-styles/<style>.md` | Zero blind spots; locked sub-band elevations & motif counts |
| **Step 4** | Style-matched textures, materials, `TerrainLayer` surfaces (`art-direction.md` + attached Style Anchor textures: PBR / Hand-Painted / Toon / Palette LUT), seamless anti-tile maps (`--make-seamless`), 2.5D Contours & **Pure-White `#FFFFFF` De-Matted** Botanical Cutouts | [u3d-material-textures](../u3d-material-textures/SKILL.md) + [pbr-and-weathering-lessons](../../lessons/pbr-and-weathering-lessons.md) | 2×2 seamless previews & 3-BG zero-halo cutout audits clean; ASTC locked |
| **Steps 5–7 (Arch)** | Out-of-Assets `AgentBuilders/` C# architectural builder (`50%–85%` style-scaled LOD0 budget) obeying modular semantic child Prefabs, LH outward winding & `0` coplanar Z-fighting, compound roofs, world-parallel UVs, 2.5D trims & Tier A–C LODs | [u3d-mesh-architecture](../u3d-mesh-architecture/SKILL.md) + [mesh-and-roof-lessons](../../lessons/mesh-and-roof-lessons.md) + active `lessons/arch-styles/<style>.md` | `0` compiler warnings/errors; `0` inverted/coplanar faces; GUID-preserved Prefab |
| **Steps 5–7 (Foliage)** | Organic trees/shrubs: **Pure-White `#FFFFFF`** 2×2 botanical cutout atlas (`Template 4D`, `--alpha-cutout --chroma-mode white --dilate-px 18`), S-curve continuous-leader trunk, volumetric multi-axis cards, spherical crown normals, URP/BIRP foliage shader & **Dual-Tier `Hero` + `Grove`** Prefabs | [u3d-foliage-craft](../u3d-foliage-craft/SKILL.md) + [foliage-and-organic-lessons](../../lessons/foliage-and-organic-lessons.md) | Zero white/blue halo, zero TopDown slivers, Hero & Grove pass `AuditMobileBudget` |
| **Step 8** | Mount in isolated `Study Scene` beside `PF_Ref_Human170` → **`1280×720` (`16:9`) `RenderTexture`** captures → **Plinth-Anchored 50/50 Sub-Band Overlay (`Front/Side/Rear`, `<= 2–3%`)** + 4-View Lineup + **Zoomed 4-Junction Audit** + `AuditMobileBudget` → self-fix ANY defect before `HC-2`! | [u3d-study-verification](../u3d-study-verification/SKILL.md) + [proportion-and-ref-lessons](../../lessons/proportion-and-ref-lessons.md) | `AuditMobileBudget` PASS (`0` errors/warnings) + `0` junction/rim/proportion defects → **STOP at `HC-2`** |

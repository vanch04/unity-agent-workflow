---
name: u3d-asset-generation
description: "Stage 2 closed-loop scratch asset factory orchestrator for Unity 6 Mobile: enforces No Silent Downgrade, Max 1-2 Assets/Batch, art-direction.md style-mix lock, and HC-2 Study Approval while delegating Steps 1-3 to u3d-ref-blueprint, Step 4 to u3d-material-textures, Steps 5-7 to u3d-mesh-architecture or u3d-foliage-craft, and Step 8 to u3d-study-verification."
---

# Unity Asset Generation (Stage 2 Orchestrator)

Build clean, style-locked, Mobile-ready Unity 6 assets from references. Check [u3d-asset-library-ops](../u3d-asset-library-ops/SKILL.md) first under **3-Tier Sourcing Priority** (`Tier 1` Direct Existing → `Tier 2` Reference-Guided Upgrade → `Tier 3` Full Scratch only when zero usable match exists).

- **Output Paths:** Put scratch outputs inside `Assets/_AI_Generated/` (`Maps/<sceneId>/UniqueAssets/` or `Shared/Generated/` on Type B; `Assets/_AI_Generated/<Map>/` on Type A), contours & Study Scenes in `Assets/_AI_Generated/Maps/<sceneId>/{Data/Contours,Scenes}/` (Type B — do not write into `Assets/Scenes/`) or `Assets/{Data/Contours,Scenes/Studies}/` (Type A), persistent turnarounds/raw plates in `artifacts/references/<sceneId>/turnarounds/<assetId>/`, and builders in `<project>/AgentBuilders/`.

## Guardrails

1. **NO SILENT DOWNGRADE:** Do not skip turnarounds/pixel-ruler lock, `image_to_pbr.py` textures/contours, mesh hygiene, or Study verification to rush a map; do not ship primitive box placeholders or `Mathf.Sin/Cos` fake carvings for Final Hero/Secondary assets.
2. **Max 1–2 Assets per Batch:** Author at most 1–2 assets per batch, refresh `ExportAiAssetReport.cs` + `production-plan.md`, and **STOP at `HC-2`** with Study proofs for user approval.
3. **Style Lock:** Read `<project>/docs/art-direction.md` and the single active `lessons/arch-styles/<style>.md` so shaders, weathering, bevels, and foliage obey the locked `visualStyleMix`.

## Delegated 8-Step Pipeline (Load Only the Active Child Skill)

| Steps | Deliverable | Load Child Skill + On-Demand Lesson | Gate |
| :--- | :--- | :--- | :--- |
| **1–3** | Crop/clarify ref → 3-View or 5-View (`2A+2B`) turnaround → Plinth-anchored Pixel-Ruler → Crop-locked Sub-Parts & Roof Topology (`docs/studies/<slug>.md`) | [u3d-ref-blueprint](../u3d-ref-blueprint/SKILL.md) + [proportion-and-ref-lessons](../../lessons/proportion-and-ref-lessons.md) + active `arch-styles/<style>.md` | Zero blind spots; sub-bands & motif counts locked |
| **4** | Style-matched textures, `TerrainLayer`s, 2.5D contours & `#FFFFFF` de-matted foliage cutouts (`image_to_pbr.py` + `AssetStudyTools.ConfigurePbrTextureSetJson`) | [u3d-material-textures](../u3d-material-textures/SKILL.md) + [pbr-and-weathering-lessons](../../lessons/pbr-and-weathering-lessons.md) | 2×2 seamless & 3-BG cutout halo checks clean; ASTC locked |
| **5–7 (Arch)** | Out-of-Assets C# builder (`50%–85%` LOD0 budget): modular semantic children, outward LH winding, zero Z-fighting, compound roofs, world-parallel UVs, 2.5D trims, Tier A–C LODs | [u3d-mesh-architecture](../u3d-mesh-architecture/SKILL.md) + [mesh-and-roof-lessons](../../lessons/mesh-and-roof-lessons.md) + active `arch-styles/<style>.md` | `AssetStudyTools.AuditPrefabGeometryJson` `passed: true` |
| **5–7 (Foliage)** | `#FFFFFF` 2×2 cutout atlas, S-curve continuous-leader trunk, volumetric multi-axis cards, spherical crown normals, UPM foliage shader & Dual-Tier `Hero` + `Grove` Prefabs | [u3d-foliage-craft](../u3d-foliage-craft/SKILL.md) + [foliage-and-organic-lessons](../../lessons/foliage-and-organic-lessons.md) | Zero halo/slivers; Hero & Grove pass `AuditMobileBudget` |
| **8** | `AssetStudyTools.CaptureStudySheetJson` (`16:9` 6-view incl. `-low`) → `overlay_compare.py --mode plinth` (`<= 2–3%`) → Zoomed 4-Junction audit + `AuditMobileBudget` | [u3d-study-verification](../u3d-study-verification/SKILL.md) + [proportion-and-ref-lessons](../../lessons/proportion-and-ref-lessons.md) | All checks PASS (`0` errors) → **STOP at `HC-2`** |

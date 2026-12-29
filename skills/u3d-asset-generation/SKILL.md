---
name: u3d-asset-generation
description: "Stage 2 closed-loop scratch asset factory orchestrator for Unity 6 Mobile: enforces No Silent Downgrade, Max 1-2 Assets/Batch, art-direction.md style-mix lock, and HC-2 Study Approval while delegating Steps 1-3 to u3d-ref-blueprint, Step 4 to u3d-material-textures, Steps 5-7 to u3d-mesh-architecture or u3d-foliage-craft, and Step 8 to u3d-study-verification."
---

# Unity Asset Generation (Stage 2 Orchestrator)

Build clean, style-locked, Mobile-ready Unity 6 assets from references. Check [u3d-asset-library-ops](../u3d-asset-library-ops/SKILL.md) first under **3-Tier Sourcing Priority** (`Tier 1` Direct Existing → `Tier 2` Reference-Guided Upgrade → `Tier 3` Full Scratch only when zero match exists).

- **Output Paths:** Scratch outputs under `Assets/_AI_Generated/` (`Maps/<sceneId>/UniqueAssets/` or `Shared/Generated/` on Type B; `Assets/_AI_Generated/<Map>/` on Type A), contours & Study Scenes in `Assets/_AI_Generated/Maps/<sceneId>/{Data/Contours,Scenes}/` (Type B — never write into `Assets/Scenes/`) or `Assets/{Data/Contours,Scenes/Studies}/` (Type A), turnarounds/raw plates in `artifacts/references/<sceneId>/turnarounds/<assetId>/`, builders in `<project>/AgentBuilders/`.

## Guardrails

1. **100% BLENDER-ONLY MESHES, ORCHESTRATOR-SUPPLIED IMAGES & NO SILENT DOWNGRADE:** Generate **ALL** 3D meshes (architecture, bridges, props, statues, rocks, trees, grass tufts) via **Blender 5.2 headless Python → PBR maps (`_D/_N/_M/_E`) → 3-LOD FBX**. NEVER generate 3D meshes in Unity C#. NEVER call AI image generation inside Builder CLI or fall back to procedural noise when raw plates/turnarounds are missing — return `status: "blocked"` with image specs in `blockers`. Never skip turnarounds/pixel-ruler lock, Component/Material Decomposition, or Blind QA (`qa-blender-asset` / `qa-flora`).
2. **Max 1–2 Assets per Batch:** Author `<= 2` assets/batch, refresh `ExportAiAssetReport.cs` + `production-plan.md`, and **STOP at `HC-2`** with Study proofs + Blind QA `PASS`.
3. **Style & Weathering Lock:** Read `<project>/docs/art-direction.md` and the active `lessons/arch-styles/<style>.md` so shaders, world-space weathering, bevels, and foliage obey `visualStyleMix` from Stage 2 onward.

## Delegated 8-Step Pipeline (Load Only Active Child Skill)

| Steps | Deliverable | Child Skill + On-Demand Lesson | Gate |
| :--- | :--- | :--- | :--- |
| **1–3** | Crop/clarify → 3/5-View (`2A+2B`) turnaround → Plinth Pixel-Ruler → Sub-Parts, Roof Topology & **Component/Material Decomposition Table** (`docs/studies/<slug>.md`) | [u3d-ref-blueprint](../u3d-ref-blueprint/SKILL.md) + [proportion-and-ref-lessons](../../lessons/proportion-and-ref-lessons.md) + `arch-styles/<style>.md` | Zero blind spots; bands, motifs & materials locked |
| **4** | Per-component textures (1-Atlas + 1-Material `L-MESH-18` preferred), `TerrainLayer`s, WeatheredArch setup & `#FFFFFF` `0%`-twig cutouts (`image_to_pbr.py` + `ConfigurePbrTextureSetJson`) | [u3d-material-textures](../u3d-material-textures/SKILL.md) + [pbr-and-weathering-lessons](../../lessons/pbr-and-weathering-lessons.md) | 2×2 seamless, 3-copy weathering & 3-BG cutout clean |
| **5–7 (Arch)** | **Blender 5.2 headless Python** (`50%–85%` LOD0): continuous topology, clean UVs, Cycles PBR bake (`_D/_N/_M/_E`), 3-LOD FBX → Unity prefab/collider | [u3d-mesh-architecture](../u3d-mesh-architecture/SKILL.md) + [mesh-and-roof-lessons](../../lessons/mesh-and-roof-lessons.md) + `arch-styles/<style>.md` | `AuditPrefabGeometryJson` + `qa-blender-asset` PASS |
| **5–7 (Flora)** | `#FFFFFF` `0%`-twig 2×2 cutout atlas, **Blender** S-curve trunks + volumetric cards + spherical normals (3-LOD FBX), UPM foliage shader & Dual-Tier `Hero` + `Grove` | [u3d-foliage-craft](../u3d-foliage-craft/SKILL.md) + [foliage-and-organic-lessons](../../lessons/foliage-and-organic-lessons.md) | Studio 5-species lineup + `qa-flora` PASS |
| **8** | `CaptureStudySheetJson` (`16:9` 6-view incl. `-low`) → `overlay_compare.py --mode plinth` (`<= 2–3%`) → Isolated Blind QA | [u3d-study-verification](../u3d-study-verification/SKILL.md) + [proportion-and-ref-lessons](../../lessons/proportion-and-ref-lessons.md) | Blind QA `PASS` (`0` blockers/majors) → **STOP at `HC-2`** |

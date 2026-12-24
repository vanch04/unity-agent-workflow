---
name: u3d-asset-generation
description: "Stage 2 closed-loop scratch asset factory orchestrator for Unity 6 Mobile: enforces No Silent Downgrade, Max 1-2 Assets/Batch, and HC-2 Study Approval while delegating Steps 1-4 to u3d-ref-pbr-extraction, Steps 5-7 to u3d-mesh-architecture, and Step 8 to u3d-study-verification."
---

# Unity Asset Generation (Stage 2 Orchestrator)

Produce clean, stylistically authentic, Mobile-ready Unity 6 3D assets from visual references — never wasteful over-tessellated geometry, and never bare blocky placeholders.

Place ALL scratch AI outputs strictly inside **`Assets/_AI_Generated/`** (`Generated/` in Type B repos, or `Assets/_AI_Generated/<Map>/` in Type A greenfield), contour JSONs in `Assets/Data/Contours/`, Study Scenes in `Assets/Scenes/Studies/`, and project builders in `<project>/AgentBuilders/`. In projects with an existing artist library, check [u3d-asset-library-ops](../u3d-asset-library-ops/SKILL.md) first and generate only missing gap assets.

## Non-Negotiable Guardrails (`NO SILENT DOWNGRADE` & `HC-2`)

1. **NO SILENT DOWNGRADE:** **NEVER** skip 5-View Turnaround/Pixel-Ruler Lock, `image_to_pbr.py --weathering` Carved PBR + 2.5D Contours, Compound Roof & Bevel-Rim Mesh Hygiene, or the isolated Study Scene Plinth-Anchored 50/50 Overlay + 4-Junction Zoom Audit just to rush a whole map in one prompt! **NEVER** substitute procedural `CreatePrimitive` boxes or `Mathf.Sin/Cos` fake carvings for Final Hero/Secondary assets.
2. **MAX 1–2 ASSETS PER BATCH:** Author **at most 1–2 Hero/Secondary assets per batch**. Update `<project>/docs/studies/<map>-production-plan.md` after each batch.
3. **ACTIVE ARCHITECTURAL STYLE LOCK:** Load the single matching style playbook from [lessons/README.md](../../lessons/README.md) (`lessons/styles/<style>.md`, mapped in [skill-router.json](../skill-router.json)) so every roof, trim, and ornament uses authentic stylistic motifs — never generic cones or boxes.
4. **MANDATORY `HC-2` STOP & AI REPORT:** After EVERY batch passes Step 8 self-audit, run `<kit>/scripts/unity/Checks/ExportAiAssetReport.cs` to refresh `artifacts/ai-asset-report.md` & `.json`, present the Study `16:9` Lineup + 50/50 Overlay + 4-Junction Audit + Ref-vs-3D + `AuditMobileBudget` proofs, and **STOP at `HC-2` for explicit user approval** before starting the next batch!

## Delegated 8-Step Asset Pipeline (Load Only the Active Child Skill!)

Load each specialized child skill and its mapped Tier-3 lesson file only when entering its phase:

| Steps | Phase & Deliverables | Load Specialized Skill + Tier-3 Lessons | Gate Before Moving On |
| :--- | :--- | :--- | :--- |
| **Steps 1–4** | Crop/clarify ref → **3-View or 5-View Turnaround (`2A + 2B` with `Rear` & `90° Top-Down Roof Plan`)** → **Plinth-Anchored `0.5 m` Pixel-Ruler** → Crop-locked Sub-Parts & **Roof Topology Plan** (`docs/studies/<slug>.md`) → Ref-matched orthographic trim/cutout sheets → `image_to_pbr.py --weathering` (`_D/_N/_M` + 2.5D Contours) | [u3d-ref-pbr-extraction](../u3d-ref-pbr-extraction/SKILL.md) + [proportion-and-ref-lessons](../../lessons/proportion-and-ref-lessons.md) + [pbr-and-weathering-lessons](../../lessons/pbr-and-weathering-lessons.md) | Zero blind spots; natural weathering; contours visually verified; zero `Mathf.Sin` carvings |
| **Steps 5–7** | Out-of-Assets `AgentBuilders/` C# builder (`50%–85%` LOD0 Mobile budget) obeying all **10 Compound Roof, World-Parallel UV, 2.5D Trim-Rim & Concave-Safe Laws**, Unity 6 `existing.Clear() + UploadMeshData(false)`, ASTC PBR, Tier A–D LODs, primitive Colliders & Nested Prefab | [u3d-mesh-architecture](../u3d-mesh-architecture/SKILL.md) + [mesh-and-roof-lessons](../../lessons/mesh-and-roof-lessons.md) + active `lessons/styles/<style>.md` | `0` compiler warnings/errors; GUID-preserved Nested Prefab baked |
| **Step 8** | Mount in isolated `Study Scene` beside `PF_Ref_Human170` → **`1280×720` (`16:9`) `RenderTexture`** captures → **Plinth-Anchored 50/50 Sub-Band Overlay (`Front/Side/Rear`, `<= 2–3%`)** + 4-View Lineup + **Zoomed 4-Junction Audit** + `AuditMobileBudget` → self-fix ANY defect before `HC-2`! | [u3d-study-verification](../u3d-study-verification/SKILL.md) + [proportion-and-ref-lessons](../../lessons/proportion-and-ref-lessons.md) | `AuditMobileBudget` PASS (`0` errors/warnings) + `0` junction/rim/proportion defects → **STOP at `HC-2`** |

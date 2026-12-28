---
name: u3d-scene-director
description: "Master coordinator for Unity 6 multi-scene projects: enforces Design-First Direct Source Placement (optimization disabled by default), 3 orthogonal axes (Archetype x URP/BIRP x Platform), HC-0..HC-3 + Stage 3A-3D vertical slices, mandatory Pre-HC Self-QA (VerifySceneGeometry.cs), and skill-router.json."
---

# Unity Scene Director (Master Orchestrator)

Coordinate multi-system Unity 6 projects without context bloat by isolating per-scene state and loading only the active stage from [skill-router.json](../skill-router.json). Global red lines (Read-Only sources, Design-First policy, Pre-HC Self-QA, and Context Hygiene) live in [rules/AGENTS.md](../../rules/AGENTS.md).

## 1. Project & Scene Initialization

1. Inspect `<project>/docs/PROJECT_CONTEXT.md`, `PROJECT_WORKTREE.md`, and `SCENES_INDEX.json`. On multi-scene repos, open only the target `docs/scenes/<sceneId>/{SCENE_CONTEXT.md,production-plan.md}` (do not scan unrelated scenes). Bootstrap new repos/scenes via `<kit>/scripts/unity/Checks/BootstrapAiSandbox.cs` (`InitProjectJson` / `InitSceneJson`).
2. Detect the 3 orthogonal axes:
   - **Render Pipeline** (`GraphicsSettings.defaultRenderPipeline` / `QualitySettings.renderPipeline`): [u3d-urp-rendering](../u3d-urp-rendering/SKILL.md) (URP) or [u3d-birp-rendering](../u3d-birp-rendering/SKILL.md) (BIRP).
   - **Archetype:** Type A Greenfield Scratch (`u3d-asset-generation`) vs. Type B Existing Library (`u3d-asset-library-ops`, Design-First direct placement).
   - **Platform:** [u3d-mobile-optimization](../u3d-mobile-optimization/SKILL.md) (active on Type A scratch or explicit Optimization Pass; excluded on PC Desktop).
3. Check `unity status --project-path <project> --format json` and record the baseline `console status` cursor.

## 2. Stage-Gated Routing (`HC-0` → `HC-3`)

Drive work step-by-step, update `production-plan.md`, and present every `HC-0..HC-3` decision via `ask_question` UI (`L-CLI-06`):

| Stage | Core Skill | On-Demand Delegates | Exit Gate |
| --- | --- | --- | --- |
| **Phase 0 (`HC-0`)** | [u3d-scene-director](SKILL.md) | `u3d-art-direction` | `docs/art-direction.md` + `production-plan.md` → **STOP** |
| **Stage 1 (`HC-1`)** | [u3d-level-layout](../u3d-level-layout/SKILL.md) | `u3d-camera-calib`, `u3d-spatial-architecture`, `u3d-terrain-craft` | Spatial audit + Tri-View overlay + `VerifySceneGeometry` → **STOP** |
| **Stage 2 (`HC-2` Type B)** | [u3d-asset-library-ops](../u3d-asset-library-ops/SKILL.md) | `u3d-asset-generation` (approved gaps only) | Source mapping + 4-angle turntable + `ExportAiAssetReport` → **STOP** |
| **Stage 2 (`HC-2` Type A / Gaps)** | [u3d-asset-generation](../u3d-asset-generation/SKILL.md) | `u3d-ref-blueprint`, `u3d-material-textures`, `u3d-mesh-architecture`, `u3d-foliage-craft`, `u3d-study-verification` | Max 1–2 assets/batch; Study & `AssetStudyTools` PASS → **STOP** |
| **Stage 3 (`HC-3` `3A–3D`)** | [u3d-world-expansion](../u3d-world-expansion/SKILL.md) | `u3d-terrain-craft`, `u3d-urp-rendering` or `u3d-birp-rendering`, `u3d-environment-life`, `u3d-interaction` | `3A→3B→3C→3D` + Pre-HC Self-QA (`VerifySceneGeometry` `0` err) → **STOP** |
| **Stage 4 (QA / Opt-In Opt)** | [u3d-qa-release](../u3d-qa-release/SKILL.md) | `u3d-mobile-optimization` (opt-in only on Type B) | Play Mode probe + `ExportAiAssetReport` + `PROJECT_WORKTREE.md` |

## 3. Unified Dual-Mode Pipeline (`v4.2` — Shared `pipeline.json`)

- **One Spec for UI & CLI (`docs/templates/pipeline.template.json` → `artifacts/dispatch/pipeline.json`):** Both runners share `roles.json`, `qa-skills/qa-*.md`, JSON schemas, and auto-skip `"done"` steps for seamless cross-mode resume ([AGY_DISPATCH_BRIDGE.md](../../docs/AGY_DISPATCH_BRIDGE.md)).
  - **AGY UI (default):** `run_workflow` with [u3d_stage_qa_workflow.py](../../scripts/workflows/u3d_stage_qa_workflow.py) (`Args: {"pipelinePath": "..."}`); use `invoke_subagent` (`flash`) for quick read/parallel fan-outs.
  - **CLI (`%TEMP%` OS-isolated Blind QA):** `scripts/run_pipeline.ps1 -Mode cli|watch|status -ProjectPath <project>`.

## 4. Handoff

- Refresh `PROJECT_WORKTREE.md` (`export_context_worktree.py`), `artifacts/ai-asset-report.md` (`ExportAiAssetReport.cs`), `SCENE_CONTEXT.md`, and `SCENES_INDEX.json`.
- Suggest `/compact` after `HC-1` and every `1–2` `HC-2` batches so accumulated PNGs do not dilute reasoning.

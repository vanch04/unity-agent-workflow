---
name: u3d-scene-director
description: "Master coordinator for Unity 6 scenes, studies, regions, and handoffs. Detects 3 orthogonal axes — Archetype (Type A Scratch vs Type B Library) x Render Pipeline (URP vs BIRP) x Target Platform (Mobile via u3d-mobile-optimization vs PC) — enforces HC-0..HC-3, and routes cleanly via skill-router.json."
---

# Unity Scene Director (Master Orchestrator)

Coordinate broad multi-system Unity 6 requests without overloading context: inspect state, lock Phase 0 scope, then load **only** the stage-specific skill(s) listed in [skill-router.json](../skill-router.json).

## 1. Scope, Multi-Scene Isolation & 3-Axis Detection

- Read [rules/AGENTS.md](../../rules/AGENTS.md), [project structure rules](../../docs/PROJECT_STRUCTURE_RULES.md), `<project>/docs/PROJECT_CONTEXT.md`, and `<project>/docs/PROJECT_WORKTREE.md`.
- **Multi-Scene Isolation (`1 → 100+` Scenes):** If `<project>/docs/SCENES_INDEX.json` exists, open **ONLY** the target `<sceneId>`'s `docs/scenes/<sceneId>/{SCENE_CONTEXT.md,production-plan.md}` — NEVER scan other `docs/scenes/`, `Maps/`, or `AgentBuilders/scenes/` (except declared `neighbors` in `u3d-world-expansion`). Bootstrap new projects/scenes from outside `Assets/` via `<kit>/scripts/unity/Checks/BootstrapAiSandbox.cs` (`InitProjectJson` / `InitSceneJson`). Legacy single-map projects use `artifacts/game-progress.md` + `docs/studies/`.
- Check `git status`, `unity status --project-path <project> --format json` (rule out Safe Mode), and save a console cursor (`console status`) without clearing logs.
- **Detect 3 Orthogonal Axes FIRST (Archetype × Render Pipeline × Target Platform):**
  - **Render Pipeline:** Inspect `GraphicsSettings.defaultRenderPipeline` / `QualitySettings.renderPipeline` → load [u3d-urp-rendering](../u3d-urp-rendering/SKILL.md) (**URP**) OR [u3d-birp-rendering](../u3d-birp-rendering/SKILL.md) (**BIRP**).
  - **Target Platform:** Load [u3d-mobile-optimization](../u3d-mobile-optimization/SKILL.md) whenever targeting Android/iOS/Web Mobile (works on both URP & BIRP); skip on PC-only.
  - **Archetype:** **Type A (Scratch)** uses [u3d-asset-generation](../u3d-asset-generation/SKILL.md); **Type B (Existing Library, read-only originals)** uses [u3d-asset-library-ops](../u3d-asset-library-ops/SKILL.md) (Copy-Before-Optimize into `Assets/_AI_Generated/Shared/Optimized/`).
- Never copy `<kit>/scripts/` into target projects; place project builders in `<project>/AgentBuilders/`. After EVERY edit in `Assets/_AI_Generated/`, run `<kit>/scripts/unity/Checks/ExportAiAssetReport.cs`.

## 2. Mandatory Phase 0 & 4 Human Checkpoints (`HC-0` → `HC-3`)

Never build an entire map + 10+ assets in one prompt. Track progress in `production-plan.md` ([production-plan.template.md](../../docs/templates/production-plan.template.md)):

1. **`HC-0` (Art Direction & Plan):** Run [u3d-art-direction](../u3d-art-direction/SKILL.md) to lock 2-axis `visualStyleMix` × `architecturalStyle` into `docs/art-direction.md` (or `docs/studies/art-direction.md`), draft `production-plan.md`, and **STOP for user approval**.
2. **`HC-1` (Layout Graybox & Spatial Audit):** Route to [u3d-level-layout](../u3d-level-layout/SKILL.md); **STOP for layout approval**.
3. **`HC-2` (Max 1–2 Assets/Batch, `NO SILENT DOWNGRADE`):** Route to [u3d-asset-generation](../u3d-asset-generation/SKILL.md) (Type A / gap) or [u3d-asset-library-ops](../u3d-asset-library-ops/SKILL.md) (Type B); **STOP per batch** after Study Ref-vs-3D passes.
4. **`HC-3` (Final Assembly & QA):** Mount approved prefabs via [u3d-world-expansion](../u3d-world-expansion/SKILL.md), confirm visuals, then run [u3d-qa-release](../u3d-qa-release/SKILL.md).

## 3. Route Dynamically via `skill-router.json`

Read [skill-router.json](../skill-router.json) to load **only** the narrow skills for the active step (delegate core Unity APIs to `using-unity`):

| Stage / Need | Core Skill | Specialized Delegates (On-Demand Only) |
| --- | --- | --- |
| Phase 0 Art & Plan | [u3d-scene-director](SKILL.md) | `u3d-art-direction`, `u3d-mobile-optimization` (if Mobile) |
| Stage 1 Layout & Terrain | [u3d-level-layout](../u3d-level-layout/SKILL.md) | `u3d-camera-calib`, `u3d-spatial-architecture`, `u3d-terrain-craft` |
| Stage 2 Scratch Assets | [u3d-asset-generation](../u3d-asset-generation/SKILL.md) | `u3d-ref-blueprint`, `u3d-material-textures`, `u3d-mesh-architecture`, `u3d-foliage-craft`, `u3d-study-verification`, `u3d-mobile-optimization` |
| Stage 2 Existing Library | [u3d-asset-library-ops](../u3d-asset-library-ops/SKILL.md) | `u3d-material-textures`, `u3d-mesh-architecture`, `u3d-foliage-craft`, `u3d-mobile-optimization` |
| Stage 3 World / Visuals | [u3d-world-expansion](../u3d-world-expansion/SKILL.md) | `u3d-terrain-craft`, `u3d-material-textures`, `u3d-urp-rendering` *or* `u3d-birp-rendering`, `u3d-mobile-optimization`, `u3d-environment-life`, `u3d-interaction` |
| Stage 4 QA & Release | [u3d-qa-release](../u3d-qa-release/SKILL.md) | `u3d-mobile-optimization` (if Mobile) |

## 4. Handoff & Context-Flush Discipline

- One Editor per Git worktree (`--project-path`). Respect human gates (Editor install, license, push, publish).
- Before handoff, run `python -B <kit>/scripts/python/export_context_worktree.py --project <project>` and update `docs/scenes/<sceneId>/{SCENE_CONTEXT.md,production-plan.md}` + `docs/SCENES_INDEX.json` (or `artifacts/game-progress.md` on legacy single-map repos).
- **Flush Bloat:** After `HC-1` and every `1–2` `HC-2` batches, recommend `/compact` or a fresh session. Read overview/audit PNGs at `medium`, slice large `docs/` (`> 15 KB`), and never `read_file` full `asset-library-catalog.json` / `ai-asset-report.json`.

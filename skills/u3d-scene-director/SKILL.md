---
name: u3d-scene-director
description: "Master coordinator for Unity 6 scenes, studies, regions, and handoffs. Detects 3 orthogonal axes — Archetype (Type A Scratch vs Type B Library) x Render Pipeline (URP vs BIRP) x Target Platform (Mobile via u3d-mobile-optimization vs PC) — enforces HC-0..HC-3, and routes cleanly via skill-router.json."
---

# Unity Scene Director (Master Orchestrator)

Coordinate broad multi-system Unity 6 requests without overloading context: inspect state, lock Phase 0 scope, then load **only** the stage-specific skill(s) listed in [skill-router.json](../skill-router.json).

## 1. Establish Scope, Archetype & Editor State

- Read [rules/AGENTS.md](../../rules/AGENTS.md), [project structure rules](../../docs/PROJECT_STRUCTURE_RULES.md), and for the active target Unity project `<project>/docs/PROJECT_CONTEXT.md` + `<project>/docs/PROJECT_WORKTREE.md` + `<project>/artifacts/game-progress.md`.
- Check `git status`, `unity status --project-path <project> --format json` (rule out Safe Mode), and save a console cursor (`unity command console status`) without clearing the console.
- **Detect 3 Orthogonal Axes FIRST (Archetype × Render Pipeline × Target Platform):**
  - **Render Pipeline (independent of Mobile/PC!):** Inspect `GraphicsSettings.defaultRenderPipeline` & `QualitySettings.renderPipeline` → load [u3d-urp-rendering](../u3d-urp-rendering/SKILL.md) (**URP**) OR [u3d-birp-rendering](../u3d-birp-rendering/SKILL.md) (**BIRP**).
  - **Target Platform (independent of URP/BIRP!):** Load [u3d-mobile-optimization](../u3d-mobile-optimization/SKILL.md) whenever targeting Android/iOS/Web Mobile (works identically on Mobile URP AND Mobile BIRP!); skip on PC-only targets.
  - **Archetype:** **Type A (Scratch Assets)** uses [u3d-asset-generation](../u3d-asset-generation/SKILL.md); **Type B (Existing Library, e.g. `Assets/ArtResources/` strictly READ-ONLY)** uses [u3d-asset-library-ops](../u3d-asset-library-ops/SKILL.md) (Copy-Before-Optimize into `Assets/_AI_Generated/Optimized/`).
- Never copy shared `<kit>/scripts/` into target Unity projects; put project builders in `<project>/AgentBuilders/`. After EVERY edit inside `Assets/_AI_Generated/`, run `<kit>/scripts/unity/Checks/ExportAiAssetReport.cs`.

## 2. Mandatory Phase 0 & 4 Human Checkpoints (`HC-0` → `HC-3`)

Never build an entire map + 10+ assets in one uninterrupted prompt. Persist progress in `<project>/docs/studies/<map>-production-plan.md` ([production-plan.template.md](../../docs/templates/production-plan.template.md)):

1. **`HC-0` (Phase 0 — Art Direction, Plan & Confirm BEFORE Building):** Run [u3d-art-direction](../u3d-art-direction/SKILL.md) to lock the project's 2-axis `visualStyleMix` × `architecturalStyle` into `<project>/docs/studies/art-direction.md` (never hardcode pure PBR!), break down zones & asset kit into `<map>-production-plan.md`, propose stage order & decision branches, and **STOP for explicit user approval**.
2. **`HC-1` (After Stage 1 — Layout Graybox & Spatial Audit):** Route to [u3d-level-layout](../u3d-level-layout/SKILL.md); **STOP for layout approval** before producing final assets.
3. **`HC-2` (Stage 2 — Max 1–2 Assets/Batch, `NO SILENT DOWNGRADE`):** Route to [u3d-asset-generation](../u3d-asset-generation/SKILL.md) (Type A / gap) or [u3d-asset-library-ops](../u3d-asset-library-ops/SKILL.md) (Type B); **STOP per batch** after Study Ref-vs-3D passes.
4. **`HC-3` (After Stage 3 — Final World Assembly):** Mount approved prefabs via [u3d-world-expansion](../u3d-world-expansion/SKILL.md), confirm lighting/visuals, then run Stage 4 QA via [u3d-qa-release](../u3d-qa-release/SKILL.md).

## 3. Route Dynamically via `skill-router.json`

Read [skill-router.json](../skill-router.json) to pick **only** the narrow core + specialized skills needed for the current step (and delegate low-level engine mechanics to `using-unity`):

| Stage / Need | Core Skill | Specialized Delegates (Read On-Demand Only) |
| --- | --- | --- |
| Phase 0 Art Direction & Plan | [u3d-scene-director](SKILL.md) | `u3d-art-direction` (locks `art-direction.md`), `u3d-mobile-optimization` (if Mobile target) |
| Stage 1 Layout & Terrain | [u3d-level-layout](../u3d-level-layout/SKILL.md) | `u3d-camera-calib`, `u3d-spatial-architecture`, `u3d-terrain-craft` |
| Stage 2 Scratch Assets | [u3d-asset-generation](../u3d-asset-generation/SKILL.md) | `u3d-ref-blueprint`, `u3d-material-textures`, `u3d-mesh-architecture`, `u3d-foliage-craft`, `u3d-study-verification`, `u3d-mobile-optimization` |
| Stage 2 Existing Library | [u3d-asset-library-ops](../u3d-asset-library-ops/SKILL.md) | `u3d-material-textures`, `u3d-mesh-architecture`, `u3d-foliage-craft`, `u3d-mobile-optimization` |
| Stage 3 World / Visuals / UI | [u3d-world-expansion](../u3d-world-expansion/SKILL.md) | `u3d-terrain-craft`, `u3d-material-textures`, `u3d-urp-rendering` *or* `u3d-birp-rendering`, `u3d-mobile-optimization`, `u3d-environment-life`, `u3d-interaction` |
| Stage 4 Verification & Release | [u3d-qa-release](../u3d-qa-release/SKILL.md) | `u3d-mobile-optimization` (when Mobile target) |

## 4. Handoff & Context-Flush Discipline

- Assign clear scene/prefab ownership when delegating (one Editor per Git worktree, always `--project-path`). Respect human gates (Editor install, licensing, public push, publish).
- Before ending a session or after structural edits, run `python -B <kit>/scripts/python/export_context_worktree.py --project <project>` and update `<project>/artifacts/game-progress.md` + `<map>-production-plan.md`.
- **Prevent Image/Context Bloat Across Stages:** After `HC-1` (Layout approved) and every `1–2` `HC-2` Asset batches, proactively recommend `/compact` or starting a clean session (since all state is persisted in `production-plan.md`, `PROJECT_WORKTREE.md`, and `placement-catalog.json`). Read overview/audit images at `medium` resolution and slice large `docs/` (`> 15 KB`) by section index.

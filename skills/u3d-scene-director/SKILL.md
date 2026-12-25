---
name: u3d-scene-director
description: "Master coordinator for Unity 6 multi-scene projects: enforces Design-First Direct Source Placement (optimization disabled by default), 3 orthogonal axes (Archetype x URP/BIRP x Platform), HC-0..HC-3 + Stage 3A-3D vertical slices, mandatory Pre-HC Self-QA (VerifySceneGeometry.cs), and skill-router.json."
---

# Unity Scene Director (Master Orchestrator)

Coordinate multi-system Unity 6 requests cleanly without context bloat: isolate per-scene state, enforce **Design-First** & **Pre-HC Self-QA**, and load **only** the active stage skills from [skill-router.json](../skill-router.json).

## 1. Scope, Multi-Scene Isolation & Design-First Policy

- Read [rules/AGENTS.md](../../rules/AGENTS.md), [project structure rules](../../docs/PROJECT_STRUCTURE_RULES.md), `<project>/docs/PROJECT_CONTEXT.md`, and `<project>/docs/PROJECT_WORKTREE.md`.
- **Multi-Scene Isolation (`1 → 100+` Scenes):** If `<project>/docs/SCENES_INDEX.json` exists, open **ONLY** the target `<sceneId>`'s `docs/scenes/<sceneId>/{SCENE_CONTEXT.md,production-plan.md}` — NEVER scan other `docs/scenes/`, `Maps/`, or `AgentBuilders/scenes/` (except declared `neighbors`). Bootstrap new projects/scenes via `<kit>/scripts/unity/Checks/BootstrapAiSandbox.cs` (`InitProjectJson` / `InitSceneJson`).
- **Design-First Rule (Optimization Disabled by Default):** On Type B (Existing Library) projects, **place original artist FBX/Prefabs directly read-only** via `<kit>/scripts/unity/Tools/LevelAssemblyTools.cs` — **DO NOT** run Copy-Before-Optimize, LOD welding, material cloning, or `OPT_*` generation unless the user explicitly requests a later Optimization Pass! Only generate genuinely missing Gap Assets when approved. *(Never touch source folders; human manual edits like `Core.prefab` are ignored/preserved.)*
- **Detect 3 Axes:** Inspect `GraphicsSettings.defaultRenderPipeline` → [u3d-urp-rendering](../u3d-urp-rendering/SKILL.md) (**URP**) OR [u3d-birp-rendering](../u3d-birp-rendering/SKILL.md) (**BIRP**); **Archetype** Type A (`u3d-asset-generation`) vs Type B (`u3d-asset-library-ops`); **Platform** ([u3d-mobile-optimization](../u3d-mobile-optimization/SKILL.md) active on Type A scratch or Opt-In Optimization Pass). Check `unity status --project-path <project> --format json` & save console cursor (`console status`).

## 2. Stage-Gated Checkpoints (`HC-0` → `HC-3`), Vertical Slices & Pre-HC Self-QA

Never dump an entire map in one prompt or one 2,000-line C# file. Persist state in `production-plan.md`, and **present EVERY `HC-0..HC-3` approval / multi-option choice via `ask_question` UI (`L-CLI-06`)**:

1. **`HC-0` (Art Direction & Plan):** Run [u3d-art-direction](../u3d-art-direction/SKILL.md) (`docs/art-direction.md`), draft `production-plan.md`, and **STOP for user approval**.
2. **`HC-1` (Layout Graybox & Spatial Audit):** Route to [u3d-level-layout](../u3d-level-layout/SKILL.md); pass Self-QA → **STOP for layout approval**.
3. **`HC-2` (Asset Match Gate / Gap Assets):** Type B routes to [u3d-asset-library-ops](../u3d-asset-library-ops/SKILL.md) (Direct Source Mapping + flag `< 60%` gaps — **no optimization!**); Type A / approved gaps route to [u3d-asset-generation](../u3d-asset-generation/SKILL.md) (`max 1–2`/batch, `NO SILENT DOWNGRADE`) → **STOP per batch**.
4. **`HC-3` (Incremental Vertical Slice `3A → 3B → 3C → 3D`):** Route to [u3d-world-expansion](../u3d-world-expansion/SKILL.md) driving shared `LevelAssemblyTools.cs` + compact JSON specs: **`3A`** Smooth-Coastline Terrain + Water + Organic Trails → **`3B`** 1 Hero Vertical Slice (lock lighting/walls/contrast) → **`3C`** Remaining Quarters + Docks → **`3D`** Natural Forest + Ground Dressing.
5. **MANDATORY PRE-HC SELF-QA LOOP (Before EVERY User Review!):** Run `<kit>/scripts/unity/Checks/VerifySceneGeometry.cs` (`0` errors) + `console status` (`0` new errors/warnings), inspect ALL zone `Ref ↔ 3D` + seam/dock/shore close-ups via `read_file` against the 7-Point Defect Audit, and **self-fix up to 2–3 internal passes BEFORE asking the user for feedback**!

## 3. Route Dynamically via `skill-router.json`

| Stage / Need | Core Skill | Specialized Delegates (On-Demand Only) |
| --- | --- | --- |
| Phase 0 Art & Plan | [u3d-scene-director](SKILL.md) | `u3d-art-direction` |
| Stage 1 Layout & Terrain | [u3d-level-layout](../u3d-level-layout/SKILL.md) | `u3d-camera-calib`, `u3d-spatial-architecture`, `u3d-terrain-craft` |
| Stage 2 Scratch / Gaps | [u3d-asset-generation](../u3d-asset-generation/SKILL.md) | `u3d-ref-blueprint`, `u3d-material-textures`, `u3d-mesh-architecture`, `u3d-foliage-craft`, `u3d-study-verification` |
| Stage 2 Existing Library | [u3d-asset-library-ops](../u3d-asset-library-ops/SKILL.md) | Direct Source Read-Only (`LevelAssemblyTools.cs`), `u3d-asset-generation` (gaps only) |
| Stage 3 World `3A–3D` | [u3d-world-expansion](../u3d-world-expansion/SKILL.md) | `u3d-terrain-craft`, `u3d-urp-rendering` *or* `u3d-birp-rendering`, `u3d-environment-life`, `u3d-interaction` |
| Stage 4 QA / Opt-In Opt | [u3d-qa-release](../u3d-qa-release/SKILL.md) | `u3d-mobile-optimization` (only when Optimization Pass explicitly enabled) |

## 4. Handoff & Context-Flush Discipline

- One Editor per Git worktree (`--project-path`). Respect human gates (Editor install, license, push, publish).
- Before handoff, run `export_context_worktree.py --project <project>`, `ExportAiAssetReport.cs`, and update `docs/scenes/<sceneId>/{SCENE_CONTEXT.md,production-plan.md}` + `docs/SCENES_INDEX.json`.
- **Flush Bloat:** Recommend `/compact` after `HC-1` and every `1–2` slices/batches; read overview PNGs at `medium`; never `read_file` full `asset-library-catalog.json` / `ai-asset-report.json`.

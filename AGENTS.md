# Working on Unity 6 Scene / Game Project

Read [project context](docs/PROJECT_CONTEXT.md) and [workflow runbook](docs/WORKFLOW.md) before substantial changes. Keep [progress](artifacts/game-progress.md) current when work spans sessions. The user's current request sets the scope.

## Project intent

Build and expand a modular 3D environment (and optionally gameplay systems when requested) in **Unity 6 (URP, Render Graph API)** using a code-first Editor workflow and native runtime performance. Preserve the reference location, calibrated camera framing, and historical QA baselines unless the user explicitly authorizes a redesign.

## Architecture and implementation

- **Coordinate system:** Y is up, XZ is ground, 1 unit = 1 metre, **Left-Handed** (`+Z` forward). When porting coordinates or reference camera math from right-handed sources (such as Three.js / `jx3d`), route every transform through a single tested `CoordBridge` utility instead of ad-hoc sign flips.
- **Code-first at Editor time, native at Runtime:** Author procedural builders in `AgentScripts/` (outside `Assets/`) and invoke them with `unity command script run` to avoid unnecessary domain reloads. Bake generated geometry into Mesh `.asset` files, Prefabs, Colliders, and `LODGroup` hierarchies rather than rebuilding static world geometry on startup.
- **Explicit rendering contracts:** Never couple materials, reflections, weather, or culling to `GameObject.name` regexes or scene-wide traversals. Use URP Rendering Layer Masks, Shader Graph keywords, `ScriptableObject` registries, and Render Graph `ScriptableRendererFeature` passes.
- **Modular regions from Region #1:** Organize every world area as an Additive Scene (or Addressable group when world size demands it) implementing an explicit `IRegionController` contract (local origin, world bounds, independent deterministic seed, camera presets, update/cleanup).
- **Deterministic simulation:** Drive ambient motion, weather, wildlife, and NPC schedules from a single controllable `WorldClock` with per-region seeds, supporting pause and reproducible still captures.
- **Quality tiers:** Centralize all quality scaling (shadow resolution, MSAA, SSAO, render scale, reflection cadence, particle density) in Unity Quality Levels + URP Pipeline Assets so switching tiers updates every subsystem atomically.

## Unity CLI and Editor discipline

- Always pass `--project-path <path>` when driving an Editor via `unity command` (one Editor per Git worktree). Check `unity status --format json` first and rule out **Safe Mode** before troubleshooting connection failures.
- Never hand-edit `Packages/manifest.json` or `ProjectSettings/ProjectSettings.asset`. Use package management / Editor APIs via `unity-cli` and verify saved changes from disk.
- Never run `console clear`. Record the console cursor with `unity command console status` before edits and inspect only new errors via `console get -- --since <cursor> --level error`.
- Create a clean restore point (Git commit or UVCS checkin) before major edits. Commit `.meta` files together with every asset; never commit `Library/`, `Temp/`, `obj/`, `Build/`, or generated captures in `artifacts/qa-runs/`.

## Validation

1. Confirm zero compile and console errors (`script recompile_status` + `console status`).
2. Run relevant EditMode and PlayMode unit tests (`unity command test run`).
3. For scene, shader, camera, or animation changes, execute the Play-mode verification loop (`editor set_auto_tick` -> `set_run_in_background` -> `editor.playmode start` -> `job wait` on `Time.frameCount` -> `capture game_view` into `artifacts/qa-runs/<run>/` -> revert flags), compare against baselines/references (`python scripts/compare_captures.py`), and inspect the rendered image visually.
4. Keep `artifacts/qa-baseline/` intact unless intentionally updating baselines. Check for unused assets and doc drift before handoff.

## Git, release, and human gates

- Use feature branches (`codex/` or project convention). Default PRs to draft.
- Ask for explicit user approval before: installing/uninstalling Unity Editors, signing in or activating licenses, accepting Unity Editor Terms, installing global agent skills, pushing public branches, or publishing builds (Unity Play / stores / hosting).
- Never commit secrets, API tokens, license files, `.env`, or generated build binaries.

## Skills routing

- Use the project-local pack in [.skill/README.md](.skill/README.md). Start broad scene tasks with [.skill/u3d-scene-director/SKILL.md](.skill/u3d-scene-director/SKILL.md). For narrow tasks, read only the matching specialist.
- Validate any edit to `.skill/` with `python .skill/scripts/validate_pack.py --self-test`.
- For Unity engine mechanics (CLI commands, Pipeline package, URP Render Graph validation, Post-processing, UI Toolkit, NavMesh, Craft Game Floors, Web build optimization), delegate to the installed Unity skills (`using-unity`).

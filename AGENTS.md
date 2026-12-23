# Working on Unity 6 Scene / Game Project

Read [workspace worktree snapshot](docs/WORKSPACE_WORKTREE.md), [project structure rules](docs/PROJECT_STRUCTURE_RULES.md), [decomposition playbook](docs/DECOMPOSITION_PLAYBOOK.md), [mobile asset standards](docs/MOBILE_ASSET_STANDARDS.md), [AI ref prompt templates](docs/AI_REF_PROMPT_TEMPLATES.md), [ref-to-level pipeline](docs/REF_TO_LEVEL_PIPELINE.md), and [workflow runbook](docs/WORKFLOW.md) before substantial changes. For any active project under `projects/<name>/`, also read `projects/<name>/docs/PROJECT_CONTEXT.md`, `projects/<name>/docs/PROJECT_WORKTREE.md`, and keep `projects/<name>/artifacts/game-progress.md` current when work spans sessions. The user's current request sets the scope.

## Workspace & Folder Discipline (Mandatory)

Strictly follow [docs/PROJECT_STRUCTURE_RULES.md](docs/PROJECT_STRUCTURE_RULES.md) on every project — **never scatter stray folders or duplicate shared scripts**:

- **Shared Root Hub (`unity-agent-workflow/`):**
  - `docs/` — ALL shared specifications, guides, and `docs/templates/` (single documentation hub for both humans and agents).
  - `agent/skills/` — Shared project skill pack (9 `u3d-*` skills, auto-discovered across all sub-projects via `.agents/skills.json`).
  - `agent/scripts/python/` — Shared Python tools (`validate_pack.py`, `export_context_worktree.py`, `rectify_ground_plane.py`, `overlay_compare.py`, `grid_topdown_plan.py`, `crop_ref.py`, `image_to_pbr.py`, `compare_captures.py`, `build_contact_sheet.py`).
  - `agent/scripts/unity/` — Shared out-of-Assets C# `Checks/` (`AuditMobileBudget.cs`, `SampleSceneProbe.cs`) and `Templates/` (`SampleStudyBuilder.cs`, `SampleTerrainBuilder.cs`).
  - `references/` — External reference projects (e.g. `references/jx3d_webgl/`).
  - `projects/<name>/` — Actual Unity 6 application projects ONLY.
- **Per-Project Structure (`projects/<name>/`):**
  - **Outside `Assets/`:** Keep ONLY project-specific `AgentBuilders/` (0 domain reload), `docs/` (`PROJECT_CONTEXT.md`, `studies/`), and `artifacts/` (`references/`, `qa-baseline/`, `qa-runs/`, `game-progress.md`, `compare.html`). **NEVER copy shared `agent/scripts/python/` or `agent/scripts/unity/Checks/` into sub-projects** — invoke them directly from the root `agent/scripts/` directory.
  - **Inside `Assets/` (Standard Unity + Isolated AI Zone):**
    - Core Unity folders: `Assets/Art/{Materials,Models,Shaders,Textures}`, `Assets/Audio`, `Assets/Data/{Layout,Contours}`, `Assets/Prefabs`, `Assets/Scenes/{Regions,Studies,Legacy}`, `Assets/Scripts/{Runtime,Editor}`, `Assets/Settings/{Volumes}`.
    - **Dedicated AI-generated zone:** Place ALL AI-generated meshes, textures, materials, prefabs, terrain data, and graybox materials strictly under **`Assets/_AI_Generated/{Meshes,Textures,Materials,Prefabs,Terrain}/`** (with graybox mats isolated in `Assets/_AI_Generated/Materials/Graybox/`). **NEVER** create ad-hoc `_Project/`, `MobilePilot/`, or temp folders inside `Assets/`, and **NEVER** overwrite hand-authored files in `Assets/Art/` or `Assets/Prefabs/`.

## Architecture and implementation

- **Decompose first (Vertical-Slice & Part-by-Part Discipline):** Break every substantial request into small, independently verifiable slices following [DECOMPOSITION_PLAYBOOK.md](docs/DECOMPOSITION_PLAYBOOK.md) and the 7-stage [REF_TO_LEVEL_PIPELINE.md](docs/REF_TO_LEVEL_PIPELINE.md). Separate **Data Catalogs** (`Assets/Data/Layout/`), **Project Builders** (`AgentBuilders/`), **Shared Checks** (`agent/scripts/unity/Checks/`), and **World Scenes** (`Assets/Scenes/Regions/`).
- **Mid-Range Android Mobile Budget & Unified Scale Contract:** Lock real-world proportions (`1.70 m` human reference, `1.0 m` / `0.5 m` snap grid, `-0.35 m` plinth skirts, `256–512 px/m` texel density) and fixed per-asset triangle budgets (`LOD0/LOD1/LOD2`) using [MOBILE_ASSET_STANDARDS.md](docs/MOBILE_ASSET_STANDARDS.md) BEFORE modeling. Spend `50%–85%` of Hero/Secondary LOD0 budgets on genuine 3D silhouette craft, offload flat repeating micro-grain to ref-extracted PBR Trim Sheets / Normal Maps, and generate LODs according to actual asset complexity (`u3d-asset-generation`).
- **Unity Terrain for Ground:** Author region ground using **Unity Terrain** (`<= 4` `TerrainLayer` assets per tile for 1-pass mobile splatting, `drawInstanced = true`, seamless delighted tileable PBR). Always **Sculpt Heightmap first** (flatten building/plaza plateaus) and **Paint Splatmap layers second**.
- **Coordinate system:** Y is up, XZ is ground, 1 unit = 1 metre, **Left-Handed** (`+Z` forward). When porting coordinates or reference camera math from right-handed sources, route every transform through a single tested `CoordBridge` utility.
- **Code-first at Editor time, native at Runtime:** Author project procedural builders in `projects/<name>/AgentBuilders/` (outside `Assets/`) and invoke them with `unity command script run` to avoid unnecessary domain reloads. Bake generated geometry into GUID-stable Mesh `.asset` files (`existing.Clear()` + direct vertex/normal/tangent/UV/triangle assignment + `UploadMeshData(false)`) inside `Assets/_AI_Generated/`, URP Lit / Shader Graph Materials (never Built-in `Default-Diffuse`), Prefabs, primitive Colliders, and complexity-appropriate `LODGroup` hierarchies.
- **Explicit rendering contracts:** Never couple materials, reflections, weather, or culling to `GameObject.name` regexes or scene-wide traversals. Use URP Rendering Layer Masks, Shader Graph keywords, `ScriptableObject` registries, and Render Graph `ScriptableRendererFeature` passes.
- **Modular regions from Region #1:** Organize every world area as an Additive Scene (or Addressable group when world size demands it) implementing an explicit `IRegionController` contract.
- **Deterministic simulation & quality tiers:** Drive ambient motion, weather, wildlife, and NPC schedules from a single controllable `WorldClock` with per-region seeds; centralize quality scaling in Unity Quality Levels + URP Pipeline Assets.

## Unity CLI and Editor discipline

- Always pass `--project-path <path>` and `--caller plugin --skill <skill-name>` when driving an Editor via `unity command` (one Editor per Git worktree). Check `unity status --format json` first and rule out **Safe Mode** before troubleshooting connection failures.
- Never hand-edit `Packages/manifest.json` or `ProjectSettings/ProjectSettings.asset`. Never move `Assets/` files outside Unity without `.meta` preservation — use `AssetDatabase.MoveAsset` inside Unity Editor.
- Never run `console clear`. Record the console cursor with `unity command console status` before edits and inspect only new errors via `console get -- --since <cursor> --level error`.
- Create a clean restore point before major edits. Commit `.meta` files together with every asset; never commit `Library/`, `Temp/`, `obj/`, `Build/`, or generated captures in `artifacts/qa-runs/`.

## Validation

1. Confirm zero compile and console errors (`script recompile_status` + `console status`).
2. Run relevant **EditMode** and **PlayMode** unit tests (`unity command test run`), following thresholds in [VERIFICATION_CONTRACTS.md](docs/VERIFICATION_CONTRACTS.md).
3. For scene, shader, camera, or animation changes, run shared `agent/scripts/unity/Checks/AuditMobileBudget.cs` and execute the Play-mode verification loop (`editor set_auto_tick` -> `set_run_in_background` -> `editor.playmode start` -> `job wait` on `Time.frameCount` -> `capture game_view` into `artifacts/qa-runs/<run>/` -> probe via `agent/scripts/unity/Checks/SampleSceneProbe.cs` -> revert flags). Verify both **reversible** (`--max-mean-delta`) and **stateful delta** (`--min-changed`) invariants via `python -B agent/scripts/python/compare_captures.py`, overlay checks via `overlay_compare.py`, and contact sheets via `build_contact_sheet.py`.
4. Keep `artifacts/qa-baseline/` intact unless intentionally updating baselines. Check for unused assets and doc drift before handoff.
5. **Context & Worktree Export Protocol (Mandatory):** At session start, read `docs/WORKSPACE_WORKTREE.md` + `projects/<name>/docs/PROJECT_WORKTREE.md` instead of rescanning the entire tree. After structural changes (new folders, skills, scripts, scenes, catalogs, builders) and before every session handoff, ALWAYS run `python -B agent/scripts/python/export_context_worktree.py --all-projects` to regenerate `docs/WORKSPACE_WORKTREE.md` and `projects/<name>/docs/PROJECT_WORKTREE.md`, and keep `projects/<name>/docs/PROJECT_CONTEXT.md` + `artifacts/game-progress.md` up to date.

## Git, release, and human gates

- Use feature branches (`codex/` or project convention). Default PRs to draft.
- Ask for explicit user approval before: installing/uninstalling Unity Editors, signing in or activating licenses, accepting Unity Editor Terms, installing global agent skills, pushing public branches, or publishing builds.
- Never commit secrets, API tokens, license files, `.env`, or generated build binaries.

## Skills routing

- Use the shared project pack in [agent/skills/README.md](agent/skills/README.md) (auto-discovered via `.agents/skills.json` for every Unity project under `projects/`). Start broad scene tasks with [agent/skills/u3d-scene-director/SKILL.md](agent/skills/u3d-scene-director/SKILL.md), use [agent/skills/u3d-level-layout/SKILL.md](agent/skills/u3d-level-layout/SKILL.md) for mathematical ground-plane rectification (`rectify_ground_plane.py`), `Y=0` ground-contact anchors, Manhattan `0°/90°` `placement-catalog.json`, 4-layer Terrain Sculpt/Paint, and Direct-Overlay 50/50 Graybox verification (`overlay_compare.py`), and use [agent/skills/u3d-asset-generation/SKILL.md](agent/skills/u3d-asset-generation/SKILL.md) for closed-loop 3D asset production from references. For narrow tasks, read only the matching specialist.
- Validate any edit to `agent/skills/` with `python -B agent/scripts/python/validate_pack.py --self-test`.
- For Unity engine mechanics (CLI commands, Pipeline package, URP Render Graph validation, Post-processing, UI Toolkit, NavMesh, Craft Game Floors, Web build optimization), delegate to the installed Unity skills (`using-unity`).

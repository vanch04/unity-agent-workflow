# Tier 3 Lessons — Unity 6 CLI, Official Plugin & Context Safety (`L-CLI-01..07`)

> On-demand reference for `u3d-scene-director`, `u3d-asset-library-ops`, and `u3d-qa-release`. Global policies live in `rules/AGENTS.md`.

## `L-CLI-01` — Unity 6 CLI (`unity-pipeline`), Background Tick, Dialog Guard & PowerShell 5.1
- **Cause:** Deprecated Unity `6000.7` APIs (`GetInstanceID()`, `FindObjectsByType(sortMode)`, `OccluderStatic`), background/minimized Windows Editor throttling compiles, modal dialogs stalling CLI calls, guessing outdated flags, or PowerShell 5.1 stripping quotes in JSON `--args`.
- **Fix:**
  - Use current `unity-cli` / `unity-pipeline` syntax (`unity command <group> <cmd> --project-path "<project>" ...`; never guess command names — query live Editor commands via `unity command --query <term> --project-path "<project>"` or `unity commands --grep <term>`).
  - Before automated runs, check `unity command editor status --project-path "<project>" --format json` (if `status: "blocked_by_dialog"`, STOP immediately and ask user to dismiss the dialog) and enable `unity command editor set_auto_tick --project-path "<project>" --enabled true` so minimized Windows Editors stay responsive.
  - Prefer 1-line native `unity-pipeline` tools over throwaway C# scripts: `unity command capture game_view|scene_view|editor_window` (quick visuals/HUD/Inspector), `unity command script eval "<expr>" --auto-import` (Play Mode inspection), `unity command scene|gameobject|component|prefab` (undoable single-object edits), and `script.methodreload` (`[MethodReload]`) for live Play Mode hot-reload.
  - On PowerShell 5.1: escape JSON `--args` (or pass a JSON file path), pipe multi-line Python via `@'...'@ | python -B -`, use `;` + `$LASTEXITCODE`, guard `FindObjectsByType<T>()` with `#if UNITY_6000_7_OR_NEWER`, and pass `RenderTextureReadWrite.sRGB` to `RenderTexture` constructors.
- **Check:** Zero compile/console errors (`console status` + `console get --since <cursor> --level error`); Editor idle (`sceneDirty: false`).

## `L-CLI-02` — Design-First Direct Source Placement Over Premature `OPT_*` Cloning
- **Cause:** Cloning/optimizing 70+ library prefabs via 2,000-line `Optimize*Library.cs` scripts before the Level Design looks good wastes quota and slows visual iteration.
- **Fix:** Follow `rules/AGENTS.md` Design-First policy: place read-only source assets directly via `LevelAssemblyTools.cs` + compact JSON specs (`slots.json`, `walls-fences.json`, `terrain-spec.json`); keep per-map C# tiny (`< 200` lines); defer Copy-Before-Optimize (`Shared/Optimized/`) until explicitly requested. Promote proven reusable helpers to `<kit>/scripts/` (CLI) or `<kit>/packages/` (Runtime/Shaders).
- **Check:** Zero source folder edits, zero premature `OPT_*` clutter, fresh `ExportAiAssetReport.cs`.

## `L-CLI-03` — Anti-Context-Overflow Asset Indexing (`Hash128` + Offline Query)
- **Cause:** Reading full `asset-library-catalog.json` or `ai-asset-report.json` floods context (`100K–1M+` tokens), and full re-indexing takes minutes.
- **Fix:** Run `IndexAssetLibrary.IndexToJson` (`GUID` + `Hash128` incremental cache, unloads unused assets every 100 items), read only `asset-library-summary.json` (`< 6 KB`), filter Top-K offline via `query_asset_catalog.py`, and render 1 contact sheet (`RenderSpecificPathsJson`).
- **Check:** Re-index hits `100%` cache (`< 1 s`); queries stay `< 800` tokens.

## `L-CLI-04` — Multi-Scene Production Isolation (`SCENES_INDEX.json`)
- **Cause:** Flat `game-progress.md` and `docs/studies/` mix unrelated maps on multi-scene repos.
- **Fix:** Bootstrap via `BootstrapAiSandbox.cs` (`InitProjectJson` + `InitSceneJson`) splitting `Assets/_AI_Generated/Shared/` from `Maps/<sceneId>/` and routing via `docs/SCENES_INDEX.json` to `docs/scenes/<sceneId>/{SCENE_CONTEXT.md,production-plan.md}`.
- **Check:** Opening 1 scene out of 50+ loads only global context + `SCENES_INDEX.json` + that scene's box (`~2.5–3.5K` tokens).

## `L-CLI-05` — Pre-HC Self-QA Loop Eliminates Obvious Defect Rounds
- **Cause:** Presenting whole-map passes without automated geometry checks or close-up inspection forces humans to flag obvious floating props, hilltop boats, disconnected docks, or jagged shorelines.
- **Fix:** Before every `HC-1`/`HC-2`/`HC-3`, run `VerifySceneGeometry.cs` (`errorCount == 0`) + `console status` (`0` new errors/warnings), capture `OverviewIso` + `TopDown90` + zone `Ref ↔ 3D` + seam/dock/shore close-ups via `LevelAssemblyTools.CaptureSelfQaViewsJson`, inspect every PNG with `read_file`, and auto-fix visible defects internally (2–3 passes) before user review.
- **Check:** User receives clean checkpoints with `VerifySceneGeometry.passed == true` and concise Self-QA notes.

## `L-CLI-06` — Interactive `ask_question` Checkpoints & Permanent Ref Archival
- **Cause:** Asking multi-option checkpoints in plain text forces manual typing, and leaving generated turnarounds in temporary caches breaks team provenance.
- **Fix:** Present every `HC-0..HC-3` approval and multi-choice branch via `ask_question` (recommended option first) alongside clickable `file:///` links; immediately copy generated turnarounds/raw plates into git-tracked `<project>/artifacts/references/<sceneId>/` (outside `Assets/`).
- **Check:** All checkpoints use `ask_question` UI and approved turnarounds live in `artifacts/references/<sceneId>/`.

## `L-CLI-07` — Leveraging Official Antigravity Unity Plugin (`using-unity` & `unity-pipeline`)
- **Cause:** Writing URP Render Graph passes, Volume post-processing, BIRP→URP migrations, NavMesh, UI Toolkit, or Physics fixes from outdated training memory when Antigravity's official `unity` plugin (`using-unity`, 33 skills) is installed locally.
- **Fix:** Follow `externalUnityPlugin.delegatesBySkill` in `skills/skill-router.json` and `unityPluginSkills` in `scripts/orchestrator/config/roles.json` — keep `unity-agent-workflow` owning the Art Direction / Spatial / Blender-only / Blind QA pipeline while delegating core Unity 6 subsystems to `using-unity`:
  - Rendering/Migration: `urp-postprocessing`, `validate-urp-render-graph-renderer-feature`, `shader-graph-create-custom-node`, `migrate-birp-to-urp`
  - World/Gameplay/UI: `initialize-ai-navigation`, `create-ui`, `fix-3d-physics-collisions`, `craft-game-floors`, `optimize-audio`, `optimize-text-mesh-pro`
  - Editor/Packages/CLI: `unity-cli`, `unity-pipeline`, `unity-package-management`, `generate-editor-search-query`
- **Check:** Zero outdated Unity 2022/URP 14 APIs; Builder subagents receive role-scoped `unityPluginSkills` while Blind QA critics remain 100% isolated.

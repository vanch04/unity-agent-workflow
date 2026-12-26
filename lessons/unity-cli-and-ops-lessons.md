# Tier 3 Lessons — Unity 6 CLI, Ops & Context Safety (`L-CLI-01..06`)

> On-demand reference for `u3d-scene-director`, `u3d-asset-library-ops`, and `u3d-qa-release`. Global policies live in `rules/AGENTS.md`.

## `L-CLI-01` — Unity 6 CLI & Windows PowerShell 5.1 Gotchas
- **Cause:** Deprecated Unity `6000.7` APIs (`GetInstanceID()`, `FindObjectsByType(sortMode)`, `OccluderStatic`), PowerShell 5.1 stripping quotes/splitting spaces in JSON `--args`, or bash `&&` chaining.
- **Fix:** Pass `--project-path <path> --caller plugin --skill <skill>`. On PowerShell 5.1, escape JSON `--args` (use `\u0020` for spaces inside JSON strings or read from a file), pipe multi-line Python via `@'...'@ | python -B -`, use `;` + `$LASTEXITCODE`, guard `FindObjectsByType<T>()` with `#if UNITY_6000_7_OR_NEWER`, and pass `RenderTextureReadWrite.sRGB` to `RenderTexture` constructors.
- **Check:** Zero compile/console errors; Editor left idle (`sceneDirty: false`).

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

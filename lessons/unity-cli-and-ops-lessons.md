# Tier 3 Lessons — Unity 6 CLI, Design-First Ops, Anti-Overflow & Pre-HC Self-QA (`L-CLI-01..06`)

> Read by `u3d-scene-director`, `u3d-asset-library-ops`, and `u3d-qa-release`. Keep entries crisp (`<= 12 KB` total).

---

## `L-CLI-01` — Unity 6 CLI & PowerShell 5.1 Gotchas
- **Symptom:** Compile warnings/errors or exit code `2` when invoking `unity command` / Python helpers on Windows PowerShell 5.1.
- **Root Cause:** Deprecated Unity `6000.7` APIs, PowerShell 5.1 stripping inner double quotes or splitting spaces in JSON `--args`, or bash-style chaining (`&&`).
- **Proven Fix:** Always pass `--project-path <path> --caller plugin --skill <skill>`. On PowerShell 5.1, escape JSON `--args` (use `\u0020` for spaces inside JSON strings or write a file) and pipe multi-line Python via `@'...'@ | python -B -`. Use `#if UNITY_6000_7_OR_NEWER` for `FindObjectsByType<T>()`, `RenderTextureReadWrite.sRGB`, and `;` with `$LASTEXITCODE`.
- **Regression Check:** `0` console/compile errors; Editor left stopped/clean (`sceneDirty: false`).

## `L-CLI-02` — Design-First Direct Source Placement (Optimization Deferred) & Agent Read-Only Rule
- **Symptom:** Writing 2,000-line `Optimize*Library.cs` scripts and cloning 70+ `OPT_*` prefabs/materials/LODs BEFORE the level design looks good wastes massive context/quota, introduces mesh-name warnings, and slows every visual iteration.
- **Root Cause:** Running optimization/decimation/cloning prematurely during Level Design prototyping instead of placing existing artist assets directly read-only.
- **Proven Fix:**
  1. **Agent Read-Only on Source Folders:** The AI agent NEVER edits, renames, moves, or mutates original team folders (`Assets/ArtResources/`, `Assets/Art/`, `Assets/Prefabs/`). *(Note: User/human manual edits to source assets such as `Core.prefab` are intentional and never reverted by the agent.)*
  2. **Design-First Policy (Optimization Disabled by Default):** During Level Design (`Stage 1–3`), **DO NOT copy, clone, decimate, or optimize source library assets**! Place original source FBX/Prefabs **directly read-only** using `<kit>/scripts/unity/Tools/LevelAssemblyTools.cs` (grounded `Slot_<Id>` wrappers preserving native Z-up `localRotation` and offsetting `-pivotMinY`). Only generate **new missing Gap Assets** (`Assets/_AI_Generated/Maps/<sceneId>/UniqueAssets/` or `Shared/Generated/`) when the user approves. Run Copy-Before-Optimize (`Shared/Optimized/`) **ONLY** in a dedicated later Optimization Pass when the user explicitly requests it!
  3. **Promote Proven Helpers:** Keep per-map builders tiny (`< 200` lines) by driving shared `<kit>/scripts/unity/Tools/LevelAssemblyTools.cs` with compact JSON specs (`slots.json`, `walls-fences.json`, `terrain-spec.json`); promote reusable helpers to `<kit>/scripts/` after user confirmation.
- **Regression Check:** `0` agent modifications to source folders, `0` premature `OPT_*` bloat during Design-First prototyping, and fresh `ExportAiAssetReport` + `PROJECT_WORKTREE.md`.

## `L-CLI-03` — Anti-Context-Overflow Asset Indexing (2-Tier Summary + Offline Query + `Hash128` Cache)
- **Symptom:** Reading `asset-library-catalog.json` or `ai-asset-report.json` directly floods context (`100K–1M+` tokens) or re-indexing thousands of FBXs takes minutes.
- **Root Cause:** Treating full asset DB JSONs as Markdown notes instead of offline databases.
- **Proven Fix:** Run `IndexAssetLibrary.IndexToJson` (`GUID` + `Hash128` incremental cache, unloads unused assets every 100 items) to emit `asset-library-summary.json` (`< 6 KB`) + `asset-library-catalog.json`. **NEVER `read_file` full catalog/report JSONs** — query Top-K offline via `query_asset_catalog.py` (`--target-size`, `--category`, `--region`, `--format paths`), then visually verify 1 contact sheet (`RenderSpecificPathsJson`).
- **Regression Check:** Second consecutive index run hits `100%` cache (`< 1 s`), summary `< 6 KB`, queries `< 800` tokens.

## `L-CLI-04` — Multi-Scene Production Isolation (`SCENES_INDEX.json` + Per-Scene Box)
- **Symptom:** On `10–100+` scene projects, flat `game-progress.md` / `docs/studies/` bloat and mix up unrelated maps.
- **Root Cause:** Storing per-scene logs, calibrations, and builders in project-wide flat folders.
- **Proven Fix:** Bootstrap via `<kit>/scripts/unity/Checks/BootstrapAiSandbox.cs` (`InitProjectJson` + `InitSceneJson`), splitting `Assets/_AI_Generated/Shared/` from `Assets/_AI_Generated/Maps/<sceneId>/`, routing via `docs/SCENES_INDEX.json` (`< 3 KB`) to `docs/scenes/<sceneId>/{SCENE_CONTEXT.md,production-plan.md}` and `AgentBuilders/scenes/<sceneId>/`.
- **Regression Check:** Opening 1 scene out of 50+ loads only `PROJECT_CONTEXT.md` + `SCENES_INDEX.json` + that scene's `SCENE_CONTEXT.md` (`~2.5–3.5K` tokens).

## `L-CLI-05` — Mandatory Pre-HC Self-QA Loop (`VerifySceneGeometry.cs` + Visual Self-Audit)
- **Symptom:** Users have to spend 5–6 feedback passes spotting obvious micro-defects (boats stuck in hills or floating above water, hollow/disconnected docks, blocky coastlines, floating props, trees on roads, wall gaps, wrong silhouette kitbashes, console warnings).
- **Root Cause:** Dumping the entire map at once without an automated geometric gate or a critical visual self-audit before calling the user.
- **Proven Fix:** Before presenting ANY `HC-1`, `HC-2`, or `HC-3` checkpoint (and after each Stage `3A/3B/3C/3D` vertical slice):
  1. **Automated Geometric QA:** Run `<kit>/scripts/unity/Checks/VerifySceneGeometry.cs` (`VerifySceneGeometry.RunJson("<placement-catalog.json>")`) + `console status` — MUST achieve **`errorCount == 0`** (`0` `BOAT_ON_DRY_LAND`, `0` `BOAT_FLOATING_ABOVE_WATER`, `0` `DOCK_DISCONNECTED_FROM_SHORE`, `0` `FLOATING_OBJECT`, `0` `FOLIAGE_ON_ROAD`, `0` `MISSING_OR_PINK_SHADER`) and **`0` new console errors/warnings**.
  2. **Visual Self-Audit & Internal Auto-Fix Loop (up to 2–3 passes BEFORE user review):** Capture `OverviewIso`, `TopDown90`, every zone's `Ref ↔ 3D` pair, AND zoomed seam/dock/shoreline close-ups via `LevelAssemblyTools.CaptureSelfQaViewsJson`. Inspect EVERY image via `read_file` against the **7-Point Defect Audit** (smooth coastline, water realism, silhouette match vs ref, wall/fence seams, dock/boat contact, natural foliage/ground dressing, lighting/shadow contrast). If ANY clear defect exists, **REJECT internally and fix it FIRST** — never hand obvious flaws to the user!
- **Regression Check:** User receives clean checkpoints with `VerifySceneGeometry.passed == true`, `0` console errors/warnings, and a short Self-QA report naming any genuine missing-asset/art decisions.

## `L-CLI-06` — Interactive Select-Submit Checkpoints (`ask_question`) & Permanent Ref Archival
- **Symptom:** Users have to manually type long replies (`"1. A, 2. A"`) at every checkpoint, or generated turnarounds/raw AI texture plates disappear into temporary brain directories where the team cannot review them later.
- **Root Cause:** Asking multi-option checkpoint decisions in plain prose instead of using the interactive select-submit UI, and leaving `image-generator` outputs only in ephemeral session paths.
- **Proven Fix:** (1) Present **ALL `HC-0..HC-3` approvals and multi-choice workflow branches via `ask_question`** (putting the recommended choice first with `(Recommended)`) alongside concise clickable `file:///` links to QA sheets; (2) Immediately copy every generated turnaround, source crop, and raw AI texture plate into git-tracked `<project>/artifacts/references/<sceneId>/{turnarounds/<assetId>/,terrain-details/}` (`!artifacts/references/` whitelisted in `.gitignore`, outside `Assets/`).
- **Regression Check:** Every checkpoint uses `ask_question` UI cleanly, and `git status` shows all approved turnarounds & source refs tracked permanently under `artifacts/references/<sceneId>/`.

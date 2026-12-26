# Unity 6 Workflow Rules (`unity-agent-workflow`)

Portable kit for any external Unity 6 project (no project nesting). Resolve kit paths relative to `<kit>/`; target projects via `--project-path <project>`.

Before major work, read `<project>/docs/PROJECT_CONTEXT.md`, `<project>/docs/SCENES_INDEX.json` (on multi-scene repos — then open only the active `docs/scenes/<sceneId>/{SCENE_CONTEXT.md,production-plan.md}`), `docs/PROJECT_WORKTREE.md`, and `docs/art-direction.md`. Use `<kit>/skills/skill-router.json` to load only the active stage's skills, lessons, and 1 architectural style guide.

## 1. Non-Destructive Sandbox & Single Source of Truth

Follow [PROJECT_STRUCTURE_RULES.md](../docs/PROJECT_STRUCTURE_RULES.md):

- **Hard Red Line — Agent Read-Only on Source Folders:** NEVER edit, rename, move, or mutate original artist folders (`Assets/ArtResources/`, `Assets/Art/`, `Assets/Prefabs/`, `Assets/Scenes/`, `Assets/Terrain_Data/`, `Assets/Editor/`). Human edits to source assets (e.g., `Core.prefab`) are intentional and preserved.
- **Design-First Policy (Optimization Deferred by Default):** During Level Design (`Stage 1–3`) on existing-library repos (Type B), place original source FBX/Prefabs directly read-only via `<kit>/scripts/unity/Tools/LevelAssemblyTools.cs` (grounded `Slot_*` wrappers). Do not clone, decimate, weld LODs, or generate `OPT_*` copies until the user approves the finished look and explicitly requests an Optimization Pass. Only create missing Gap Assets inside `Assets/_AI_Generated/` when approved.
- **Outside `Assets/` & Single Source:** Keep project builders in `<project>/AgentBuilders/` (0 domain reloads) and docs/QA in `docs/` & `artifacts/`. Invoke CLI tools directly from `<kit>/scripts/{python,unity/Checks,unity/Tools}/` (never copy into target projects). Install shared Runtime C# (`WorkflowMath`, `IRegionController`), URP/BIRP shaders, and Sample Builders from `<kit>/packages/com.vanch.u3d-workflow.{core,birp,urp}` via Unity Package Manager UI or `unity command package add --confirm true --wait true` (never hand-edit `Packages/manifest.json`; see [packages/README.md](../packages/README.md)). Promote proven reusable helpers to `<kit>/scripts/` or `<kit>/packages/` after user confirmation.
- **Multi-Scene Isolation:** Bootstrap `Assets/_AI_Generated/{Data/Catalogs,Shared,Maps/<sceneId>}/` and `docs/SCENES_INDEX.json` via `BootstrapAiSandbox.cs`. Refresh `artifacts/ai-asset-report.{md,json}` via `ExportAiAssetReport.cs` after changes in `Assets/_AI_Generated/`.

## 2. Step-by-Step Checkpoints (`HC-0` → `HC-3`) & Pre-HC Self-QA

Do not execute an entire map in one uninterrupted prompt. Present checkpoint approvals and multi-option branches via `ask_question` UI:

1. **`HC-0` (Plan & Art Direction):** Detect **Archetype** (Scratch vs Library) × **Pipeline** (`URP` vs `BIRP`) × **Platform** (`Mobile` vs `PC`), bake `<project>/docs/art-direction.md` (`u3d-art-direction`), draft `production-plan.md`, and **STOP for user confirmation**.
2. **`HC-1` (Layout & Terrain Graybox):** Clarify blurry refs → mathematical camera/multi-tier calibration (`world3d`) → Gate 2.5 spatial plausibility solve (`spatial_layout_solver.py`) → 4-layer Terrain + Graybox + Tri-View `overlay_compare.py` → **STOP for approval**.
3. **`HC-2` (3-Tier Asset Sourcing & Gaps, max 1–2 new assets/batch):** Priority: **(1) Tier 1** direct read-only library match (`>= 60%`) → **(2) Tier 2** reference-guided upgrade in `Assets/_AI_Generated/` attaching the existing asset + project style anchors → **(3) Tier 3** full scratch (NO SILENT DOWNGRADE; persist turnarounds under `artifacts/references/<sceneId>/turnarounds/<assetId>/`) → Study proofs + `ExportAiAssetReport.cs` → **STOP per batch**.
4. **`HC-3` (Vertical Slices `3A → 3B → 3C → 3D`):** Drive shared `LevelAssemblyTools.cs` with compact JSON specs (avoid monolithic 2,000-line per-map C#): `3A` terrain/water/trails → `3B` 1 hero slice → `3C` remaining quarters/fences/docks → `3D` multi-hue forest, Contact AO & terrain-blended grass.
5. **Pre-HC Self-QA Gate (Before Every User Review):** Run `VerifySceneGeometry.cs` (`passed: true`, `0` errors) + `console status` (`0` new errors/warnings), inspect all zone `Ref ↔ 3D` and close-up captures, and self-fix obvious flaws internally (2–3 passes) before asking for user feedback.

## 3. Unity 6 Engineering, Context Hygiene & Handoff

- **Core Contract:** `1 unit = 1 m`, `+Y` up, Left-Handed, `1.70 m` human ref, `-0.35..-0.50 m` terrain skirts, primitive Colliders, `<= 4` `TerrainLayer`s (`drawInstanced = true`), GUID-safe in-place Mesh baking (`existing.Clear()` + buffers + `UploadMeshData(false)`), and explicit Rendering Layer Masks / `WorldClock` / `IRegionController` (no `GameObject.name` regex coupling).
- **Editor Safety & Human Gates:** Check `unity status --format json` first; never hand-edit `Packages/manifest.json` or `ProjectSettings/ProjectSettings.asset`, never move `Assets/` files outside `AssetDatabase.MoveAsset`, and never call `console clear` (track `console status` cursor). Ask explicit approval before Editor installs, login/licenses, Unity Terms, pushing branches, or publishing builds.
- **Context Economy:** Never `read_file` full `asset-library-catalog.json` or `artifacts/ai-asset-report.json` — read `asset-library-summary.json` / `ai-asset-report.md` and query offline via `query_asset_catalog.py`. Read overview PNGs at `medium` (`high` only for zoomed junction/pixel-ruler audits), slice `> 15 KB` reference docs by line range, and recommend `/compact` after `HC-1` and every `1–2` `HC-2` batches.
- **Before Handoff:** Run Pre-HC Self-QA (`VerifySceneGeometry.cs` + `ExportAiAssetReport.cs` + Play Mode `SampleSceneProbe.cs`/`compare_captures.py` when runtime/scene behavior changed), refresh `docs/PROJECT_WORKTREE.md` (`export_context_worktree.py`), and update `SCENE_CONTEXT.md` / `production-plan.md`. Validate kit edits with `python -B scripts/python/validate_pack.py --self-test`. Delegate core Unity APIs to `using-unity`.

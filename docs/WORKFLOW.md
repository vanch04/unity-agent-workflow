# Development, Decomposition, QA, and Release Workflow (Unity 6)

> Runbook vận hành chuẩn cho mọi dự án Unity 6 dùng bộ Portable Kit `<kit>/` (`unity-agent-workflow`). Mọi lệnh gọi script dùng đường dẫn `<kit>/scripts/...` và trỏ vào dự án Unity đích bằng `--project-path <project>`.

## 1. Environment Bootstrap (New Machine or Target Project)

1. Install **Unity CLI** (`unity --version`) and **Unity 6** (avoid `6000.5.0`–`6000.5.2`).
2. Confirm sign-in, license, and Editor Terms with explicit user approval (`unity auth status --format json`, `unity license status --format json`).
3. Install `com.unity.pipeline` into `<project>` before opening the Editor:
   ```bash
   unity pipeline install --project-path "<project>"
   unity open "<project>"
   unity status --until-ready --project-path "<project>" --format json
   ```
4. Bootstrap the project's Multi-Scene AI sandbox (`Shared/` + `Maps/<sceneId>/` + `docs/SCENES_INDEX.json`) directly from `<kit>/scripts/unity/Checks/BootstrapAiSandbox.cs` (`InitProjectJson` + `InitSceneJson`), then read `<kit>/rules/AGENTS.md`, `<kit>/docs/PROJECT_STRUCTURE_RULES.md`, `<project>/docs/PROJECT_CONTEXT.md`, `<project>/docs/SCENES_INDEX.json`, and **ONLY** the target scene's `docs/scenes/<sceneId>/{SCENE_CONTEXT.md,production-plan.md}` (or `artifacts/game-progress.md` on legacy single-map projects). Check `git status` and create a feature branch before editing.
5. Whenever modifying `<kit>/`, validate the portable pack:
   ```bash
   python -B "<kit>/scripts/python/validate_pack.py" --self-test
   ```

## 2. Decomposition & Interactive Step-by-Step Loop (`HC-0` → `HC-3`)

Never build an entire map, region, or multi-asset set in one uninterrupted prompt. Persist progress in `<project>/docs/scenes/<sceneId>/production-plan.md` (or legacy `docs/studies/<map>-production-plan.md`; template: [production-plan.template.md](templates/production-plan.template.md)) and **STOP at all 4 Human Checkpoints**:

| Stage | Smallest Verifiable Slice | Hard Exit Gate |
| --- | --- | --- |
| **Phase 0 (`HC-0`)** | Analyze refs, detect 3 axes (**Archetype × URP/BIRP × Mobile/PC** via `u3d-mobile-optimization`), lock 2-axis Art Direction (`u3d-art-direction` → `art-direction.md`), init scene box (`BootstrapAiSandbox.InitSceneJson`), list asset kit & decision branches | Write `production-plan.md` + `art-direction.md` (`STYLE_ANCHOR`) → **⏸ STOP for user confirmation** |
| **Stage 1 (`HC-1`)** | Ref Clarification (Template 1) → Math Calib (`u3d-camera-calib`, `rectify_ground_plane.py` + `elevationTiers` `world3d`) → Spatial Solve (`u3d-spatial-architecture`, Gate 2.5) → 4-Layer Terrain (`u3d-terrain-craft`, `rectified_to_terrain_mask.py --biome/--palette`) + Graybox | `0` Spatial Audit errors + Tri-View (`OverviewIso` + `TopDown90` + Junction) `overlay_compare.py` locked → **⏸ STOP for layout approval** |
| **Stage 2 (`HC-2`, Design-First Direct Source / Gap Gen)** | **Type B (Optimization DISABLED by Default!):** `IndexAssetLibrary.cs` `Hash128` → `asset-library-summary.json` → `query_asset_catalog.py` → 1 contact sheet + Asset Match Gate (`>= 60%`) → map **direct read-only source paths** in `slots.json` (flag `< 60%` as `GAP` — **NO `OPT_*` copying/optimizing!**). **Type A / Approved Gaps:** full 8-step `u3d-asset-generation` (`max 1–2`/batch, `NO SILENT DOWNGRADE`) | Source mapping & 4-angle orientations locked (or Gap Study PASS) + `ExportAiAssetReport` → **⏸ STOP at `HC-2`** |
| **Stage 3 (`HC-3`, Vertical Slices `3A→3B→3C→3D`)** | Drive shared `<kit>/scripts/unity/Tools/LevelAssemblyTools.cs` + compact JSON specs (forbid 2,000-line hardcoded C#): **`3A`** Smooth-Coastline Terrain + Water + Organic Trails → **`3B`** 1 Hero Vertical Slice → **`3C`** Quarters + Fences + Docks → **`3D`** Multi-Hue Forest + Ecological Ground Dressing | **Mandatory Pre-HC Self-QA Loop:** `VerifySceneGeometry.cs` **`passed: true` (`0` errors)** + `0` console warnings + 7-Point Visual Self-Audit & internal auto-fix (`2–3` passes) → **⏸ STOP at `HC-3`** |
| **Stage 4 (Play Mode QA & Opt-In Optimization)** | Play Mode loop (`SampleSceneProbe` + `compare_captures.py`) + `ExportAiAssetReport` + `PROJECT_WORKTREE.md`. *(Run `u3d-mobile-optimization` + `AuditMobileBudget` Copy-Before-Optimize ONLY when explicitly requested!)* | `0` console errors, `VerifySceneGeometry` PASS, Editor clean |

### Four-Layer Architectural Separation (Data ≠ Builder ≠ Region ≠ Probe)

| Layer | Location | Owns Strictly | Must NEVER Contain |
| --- | --- | --- | --- |
| **1. Data Catalog** | `Assets/Data/` *(or `Assets/_AI_Generated/Data/` in Type B)* | Calibration, anchors, placement catalog, spatial constraints, 2.5D contours, presets | Mesh generation or rendering logic |
| **2. Editor Builder** | `<project>/AgentBuilders/*.cs` *(outside `Assets/`)* | GUID-safe Mesh `.asset` baking (`existing.Clear() + UploadMeshData(false)`), PBR materials, Colliders, `LODGroup`, Nested Prefabs | World placement transforms, gameplay logic, Study slabs baked into Prefabs |
| **3. Placement & Region** | `Assets/Scenes/Regions/*.unity` + `IRegionController` | World transforms, 4-layer Terrain, lighting/Volumes, NavMesh, Occlusion Culling | Runtime static geometry construction |
| **4. Verification Probe** | `<kit>/scripts/unity/Checks/*.cs`, `Assets/Tests/{EditMode,PlayMode}/` | `AuditMobileBudget`, `ExportAiAssetReport`, `SampleSceneProbe`, NUnit invariants | Temporary debug logs left in runtime scripts |

### A. Procedural / Bulk Construction (0 Domain Reload)
```bash
unity command script run --project-path "<project>" --caller plugin --skill u3d-mesh-architecture -- \
  --file AgentBuilders/BuildAsset.cs --dry-run
unity command script run --project-path "<project>" --caller plugin --skill u3d-mesh-architecture -- \
  --file AgentBuilders/BuildAsset.cs --entry BuildAsset.Run
```

### B. Runtime C# / Shader Changes (Inside `Assets/`)
1. Record console cursor first: `unity command console status --project-path "<project>" --caller plugin --skill u3d-scene-director --format json`
2. Edit files, then run `script recompile` and poll `script recompile_status` until completed.
3. For rapid Play Mode iteration, tag methods `[MethodReload]` before Play Mode and patch with `script.methodreload reload`.
4. Never hand-edit `Packages/manifest.json` or `ProjectSettings/ProjectSettings.asset`.

### C. One-Variable Isolation (Debugging Render & Performance)
Change **only one variable** per capture on a fixed camera preset, `WorldClock`, Quality Tier, and resolution:
1. Clear compile/console/shader errors first (`console status`).
2. Isolate Render Passes/Volumes (`ScriptableRendererFeature` / post-processing toggle).
3. Isolate fill-rate/overdraw (temporarily test 50% render scale — sharp GPU drop points to alpha overdraw).
4. Isolate culling (capture away-facing angles to verify Frustum/Occlusion Culling & `LODGroup`).
5. Isolate CPU allocations (`GC.Alloc ≈ 0 B/frame` in simulation loops).

## 3. Multi-Tier Validation Before Handoff

See [VERIFICATION_CONTRACTS.md](VERIFICATION_CONTRACTS.md) for `RuntimeMetrics`, `ScenarioRunner`, and quantitative tolerances.

### Tier 1 — Mandatory Pre-HC Self-QA (`VerifySceneGeometry.cs`), Console & Unit Tests (Always)
```bash
unity command console get --project-path "<project>" --caller plugin --skill u3d-qa-release -- --since <cursor> --level error
unity command script run --project-path "<project>" --caller plugin --skill u3d-qa-release -- \
  --file "<kit>/scripts/unity/Checks/VerifySceneGeometry.cs" --entry VerifySceneGeometry.RunJson \
  --args '["Assets/_AI_Generated/Maps/<sceneId>/Data/placement-catalog.json"]'
unity command script run --project-path "<project>" --caller plugin --skill u3d-asset-library-ops -- \
  --file "<kit>/scripts/unity/Checks/ExportAiAssetReport.cs" --entry ExportAiAssetReport.RunJson
# Run AuditMobileBudget ONLY on Type A scratch or when user explicitly enables an Optimization Pass:
# unity command script run --project-path "<project>" --caller plugin --skill u3d-qa-release -- \
#   --file "<kit>/scripts/unity/Checks/AuditMobileBudget.cs" --entry AuditMobileBudget.RunJson
unity command test run --project-path "<project>" --caller plugin --skill u3d-qa-release --mode editor
unity command test run --project-path "<project>" --caller plugin --skill u3d-qa-release --mode playmode --async-tests true
```

### Tier 2 — Play-Mode Verification & Visual Evidence
1. Check `unity command editor status --project-path "<project>" --format json` (never hijack an active Play session).
2. Enable background ticking: `editor set_auto_tick` and `editor.playmode set_run_in_background`.
3. Enter Play Mode (`editor.playmode start`), wait until ready (`unity status --until-ready`), and prove frames advance (`job wait` on `UnityEngine.Time.frameCount`).
4. Capture into gitignored `artifacts/qa-runs/<run>/` (`--source camera` when desktop may be locked; `--source screen` for Overlay UI), run `<kit>/scripts/unity/Checks/SampleSceneProbe.cs` (`SampleSceneProbe.SnapshotJson`), and check `console get -- --since <cursor> --level error`.
5. Stop Play Mode and revert both `set_run_in_background --enabled false` and `set_auto_tick --enabled false`.
6. Verify reversible & stateful delta assertions + contact sheets:
   ```bash
   python -B "<kit>/scripts/python/compare_captures.py" "<project>/artifacts/qa-runs/<run>/hero.png" "<project>/artifacts/qa-baseline/hero.png" \
     --max-mean-delta 2.0 --diff-out "<project>/artifacts/qa-runs/<run>/hero-diff.png"
   python -B "<kit>/scripts/python/build_contact_sheet.py" "<project>/artifacts/qa-runs/<run>/front.png" "<project>/artifacts/qa-runs/<run>/side.png" \
     --out "<project>/artifacts/qa-runs/<run>/sheet.png" --cols 2 --tile 640x360
   ```

### Tier 3 — Platform Build & Web Optimization (Milestones / Releases)
- Build target player and audit **Build Report**.
- For WebGL/WebGPU: apply `optimize-web` (Brotli/Gzip matching `Content-Encoding`, Managed Stripping High, KTX2/Basis Universal, Addressables), serve over HTTP/HTTPS, verify in Chrome + Safari.
- For playable games: complete the `craft-game-floors` 6-axis Visual Scorecard (all axes `>= 3/5`).

## 4. Handoff & Git Discipline

1. Refresh `<project>/docs/PROJECT_WORKTREE.md` via `python -B "<kit>/scripts/python/export_context_worktree.py" --project "<project>"`.
2. Update `<project>/docs/scenes/<sceneId>/{SCENE_CONTEXT.md,production-plan.md}` + `docs/SCENES_INDEX.json` (`BootstrapAiSandbox.UpdateSceneStageJson`), plus `PROJECT_CONTEXT.md` (if global contracts changed) or `artifacts/game-progress.md` on legacy single-map projects.
3. Verify `git status`: every added/moved Unity asset includes its `.meta`; `Library/`, `Temp/`, `obj/`, `Build/`, and `artifacts/qa-runs/` are excluded.
4. Keep build verification, Git push, and live deployment as separate explicit statements; ask user approval before pushing or publishing.

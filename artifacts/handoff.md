# Session Context & Handoff — `unity-agent-workflow` (`v4.7` Autonomous Map Factory)

- **Updated:** 2026-12-29 (+07:00)
- **Repo:** Portable Unity 6 Agent Workflow Kit (`main`, `v4.7` clean kit — zero nested sample Unity projects, zero hardcoded machine paths)
- **Python Auto-Detection:** `run_pipeline.ps1` (`Find-RealPython`) and `watch_dispatch.ps1` (`Resolve-PythonExecutable`) probe `$env:PYTHON_BIN`, `python`/`python3`/`py`, and installed Blender Python automatically.

## Standing Rules (User-Locked)
1. **100% `gemini-4-neon` (ZERO `carbon`):** Effort tiering: `high` for fresh builds, `medium` for retries (`attempt >= 2` / `qaFailCount >= 1`) and Blind QA; minimize token burn with 0-token `qa_precheck.py` and shared asset libraries.
2. **100% Blender-Only 3D Meshes:** Zero C# procedural meshes; Unity C# strictly for JSON scene assembly, terrain/grass painting, shader/material wiring, lighting, cameras, and QA audits.
3. **1-Atlas + 1-Material Preferred Hero Packaging (`L-MESH-18`):** Prefer 1 packed power-of-2 atlas + 1 GPU-instanced multi-material atlas shader (1 Draw Call/LOD, works on both BIRP and URP) so multi-LOD material slots never swap.
4. **Root-Cause-First Retry:** `autoRetryOnQaFail: false` by default in `pipeline.template.json` — read `qa-report.json` and patch the exact root cause before re-dispatching (honored by both CLI and AGY UI).
5. **Private Orchestrator Notes:** Keep machine-specific project state, local paths, and Drive folder IDs strictly inside gitignored `.orchestrator-brain/` — never commit private IDs or host paths into the portable kit.
6. **Git Safety Gate:** Never `git commit` or `git push` without explicit user confirmation.

## 1. Completed & Verified Kit Upgrades (`v4.4 → v4.7`)

### A. Full Lifecycle QA Coverage & Antigravity Plugin Guard
- **Antigravity Plugin Completion:** `hooks.json` + `scripts/python/u3d_pretool_guard.py` (33/33 tests), `plugin.json` (`4.7.0`, `logo`, `author`), `assets/logo.svg`, and `optionalExternalPlugins.chrome-devtools-plugin` for WebGL/WebGPU.
- **7-Stage Blind QA + 0-Token Pre-QA:** Added `scripts/orchestrator/qa-skills/{qa-setup.md,qa-layout.md,qa-asset-library.md}`, expanded `qa-report-schema.json` (7 stages), added `_check_scene_setup`, `_check_level_layout`, `_check_asset_library` + stale-overlay guard in `qa_precheck.py`, updated `rules/AGENTS.md` §2.5.
- **Blender Primitives & `L-MESH-13..18`:** `u3d_blender_lib.arch_primitives` (`PartBuilder`, `local_uv=True`, `tile_col_row` UVTile layer, parametric slope roofs, Bishop tubes), `studio_render.py` `Y=0` skirt mask, and `overlay_compare.py` border flood-fill + pure-stdlib PNG alpha + adaptive `5×5` `bg_tol`.
- **Tool Registry & Docs Sync:** Exact C# method names & CLI flags preserved in `scripts/tool-registry.json` (`<= 7,168 B`), all skills `<= 4,500 B`, all lessons `<= 9,000 B`.

### B. `v4.5` Hybrid Parallel DAG Scheduler
- **NEW `scripts/orchestrator/dag_scheduler.py`:** 0-token cycle/dependency validator, `maxParallel`, `maxBlenderParallel`, single-process `unity_lock`, `failPolicy: "cancel-dependents"|"halt-all"`, 100% backward-compatible with v4.4 sequential pipelines (4-scenario async `--self-test` PASS).
- **UPDATED `scripts/orchestrator/runners/u3d_stage_qa_workflow.py` & `watch_dispatch.ps1`:**
  - UI runner locks `unity_lock` across both `_unity_editor_preflight` and Unity Builder execution, releases before Blind QA, honors `autoRetryOnQaFail`, and reports skipped `"done"` steps on resume.
  - CLI runner validates DAG via `dag_scheduler.py`, schedules steps in topological dependency order (order-independent `dependsOn`), supports `-PipelinePath`, and uses `$attemptInfo.number` cleanly under StrictMode.
- **UPDATED `scripts/orchestrator/config/roles.json` (`4.7`) & `docs/templates/pipeline.template.json`:** 10 roles (incl. `map-director`, `scene-setup`, `level-layout`, `asset-library`, `shader-lookdev-birp`, `mobile-optimization`), 7 QA critics, `resourceLock`, `pool`.

### C. `v4.6` Auto-Intake & `map-director`
- **NEW `scripts/python/intake_map_folder.py`:** Pure-stdlib PNG/JPEG/WebP dimension reader; scans `<project>/inbox/<mapId>/` (`brief.md` or `brief.txt` + images), mirrors refs to `artifacts/references/<mapId>/`, emits `intake-bundle.json` + `plan-<mapId>.md`, and optionally registers into `batch-queue.json`.

### D. `v4.7` Multi-Map Batch Queue & Shared Asset Library
- **NEW `scripts/orchestrator/batch_runner.py`:** Auto-Intake, live `agy usage --json` Quota Circuit Breaker (`command.data.groups[].buckets[].remaining_fraction`, auto-locating `AGY_BIN` / `%LOCALAPPDATA%\agy\bin\agy.exe`), 0-token DAG validation on generated `map-director` pipelines, `supervised` vs `unattended-batch` modes, and per-map fault isolation emitting `artifacts/qa-runs/<mapId>/review-summary.html`.
- **NEW `scripts/python/register_shared_asset.py`:** Copies `reusable: true` QA-passed assets into `Assets/_AI_Generated/Shared/Generated/<assetId>/` (**excluding `.meta` files** to prevent Unity duplicate GUID conflicts) and indexes them in `shared-assets-index.json`.
- **NEW `docs/templates/batch-queue.template.json`** & **UPDATED `scripts/orchestrator/run_pipeline.ps1`:** Unified `-Mode status|cli|watch|intake|batch`.

## 2. Ready-to-Run Multi-Map Factory Commands (Host PowerShell)
Drop map folders (`brief.md` or `brief.txt` + reference images) into `<project>/inbox/<mapId>/`, then run:
```powershell
# 1) Scan inbox & generate intake bundles + batch-queue.json
powershell -ExecutionPolicy Bypass -File "<kit>/scripts/orchestrator/run_pipeline.ps1" -Mode intake -ProjectPath "<project>"

# 2) Run multi-map autonomous batch (quota breaker + fault isolation)
powershell -ExecutionPolicy Bypass -File "<kit>/scripts/orchestrator/run_pipeline.ps1" -Mode batch -ProjectPath "<project>" -AllowAllTools

# 3) Check single pipeline status + 0-token DAG validation
powershell -ExecutionPolicy Bypass -File "<kit>/scripts/orchestrator/run_pipeline.ps1" -Mode status -ProjectPath "<project>"
```

## 3. Open / Next Actions
1. **Commit & Push Kit `v4.7`:** Stage & commit verified kit updates after user confirmation.
2. **Optional Future Upgrades:**
   - Upgrade CLI `watch_dispatch.ps1` to true non-blocking parallel worker pools (`maxParallel` / `maxBlenderParallel`) matching AGY UI `u3d_stage_qa_workflow.py`.
   - Optionally package a reusable `MultiMatAtlas` shader into `packages/com.vanch.u3d-workflow.{birp,urp}/Shaders/` and/or install the kit as a Global Antigravity Plugin (`~/.gemini/config/plugins/unity-agent-workflow/`).

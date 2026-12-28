# Efficiency Audit & v4.4 Execution Handoff — `unity-agent-workflow`

- **Updated:** 2026-12-28 12:06 (+07:00) | **Target Repo:** `unity-agent-workflow` (`v4.3` -> `v4.4`)
- **Hard Constraints (User-Locked):**
  1. **Model Policy:** **100% `gemini-4-neon`** (NO `carbon` anywhere). Tune cost via `effort` tiering (`xhigh` / `high` / `medium`), 0-token deterministic gates, and shared reusable libraries — never downgrade model family.
  2. **QA Sandbox Policy:** Keep Blind QA Sandbox **inside the project** at `<project>/artifacts/dispatch/runs/<stepId>/attempt-XX/qa-sandbox/` (persisted by default so every QA attempt is auditable) with all **6 isolation layers** intact.
  3. **Mesh Policy:** **100% Blender-Only** for all 3D meshes; Unity C# strictly for JSON scene assembly, terrain/grass painting, shader/material wiring, lighting, cameras, and QA audits.

---

## 1. Completed in v4.3 (Verified on Disk)

1. **Consolidated Orchestrator (`scripts/orchestrator/`):**
   - Moved and cleaned up legacy `scripts/run_pipeline.ps1`, `scripts/dispatch/`, `scripts/workflows/`, and `artifacts/dispatch/result-schema.json` into:
     - `scripts/orchestrator/run_pipeline.ps1` + `start_watcher.bat`
     - `scripts/orchestrator/runners/{watch_dispatch.ps1, u3d_stage_qa_workflow.py}`
     - `scripts/orchestrator/config/{roles.json, builder-settings.json, qa-settings.json}`
     - `scripts/orchestrator/schemas/{result-schema.json, qa-report-schema.json}`
     - `scripts/orchestrator/qa-skills/qa-{blender-asset,shader,flora,level}.md`
2. **In-Project Persistent 6-Layer Blind QA Sandbox (`watch_dispatch.ps1` + `u3d_stage_qa_workflow.py`):**
   - Both CLI and AGY UI stage into `artifacts/dispatch/runs/<stepId>/attempt-XX/qa-sandbox/` with: (1) CLI CWD pinned + `--mode plan --sandbox`, 0 `--add-dir`; (2) `qa-settings.json` (`allow: []`); (3) Boundary Stopper (`AGENTS.md` + `.qa-sandbox-boundary`); (4) Whitelist-only staging into `ref/` & `evidence/`; (5) Zero Builder `b_res`/log leakage into UI or CLI QA prompt; (6) Read-Only file lock before grading.
3. **Bug Fixes & Sync Completed:**
   - Added `qa.staticOnlyNote` and `step.taskPrompt` support to `watch_dispatch.ps1` (100% CLI↔UI parity) and `taskFile` existence check to `u3d_stage_qa_workflow.py`.
   - Set `qaChecks.additionalProperties: true` and added `lintShaders`, `blenderLodCheck`, `grassBlendCheck` in `scripts/orchestrator/schemas/result-schema.json`.
   - Synced `validate_pack.py`, `.gitignore`, `plugin.json` (`4.3.0`), `skills/skill-router.json`, `README.md`, `rules/AGENTS.md`, `scripts/README.md`, `docs/AGY_DISPATCH_BRIDGE.md`, `docs/WORKFLOW_V4_UPGRADE_PLAN.md`, `u3d-scene-director`, `u3d-qa-release`, and `blender_asset_template.py`.
   - Verified PowerShell parser syntax (0 errors, pure ASCII in `.ps1`), all 7 JSON configs/schemas valid, `run_pipeline.ps1 -Mode status` exit `0`, and `0` remaining `carbon` or `scripts/dispatch` refs.

---

## 2. Cost & Efficiency Audit (Real Telemetry from `artifacts/dispatch/`)

### Measured Baseline (`ngudoc-fix-grass-instancing-and-mist-v1` — 1 Builder, `gemini-4-neon`, `xhigh`, no Blind QA)
- **Duration:** `471.2s` (~7.85 min)
- **Tokens:** `210,317` new (`171,090` input + `39,227` output, of which **`19,027` = 48.5% are `thinking_tokens`**) + **`2,827,555` `cache_read_tokens`**
- **Quota Delta (`quota-before.json` -> `quota.json`):**
  - 5-Hour Limit: `93.13%` -> `87.79%` (**`-5.35%`** for 1 Builder)
  - Weekly Limit: `98.28%` -> `96.95%` (**`-1.34%`** for 1 Builder)
- **Projected 4-Step Pipeline Cost (current config):** ~25–35% of 5h limit on 0-retry pass; ~40–55% of 5h limit with 2 QA retries.

### Root Causes of Cost & Time Waste
1. **Massive Boilerplate Rewrites (`samples/jx3d-urp-sample/AgentBuilders/`):** `43` C# files (many `94–161 KB`, e.g., `BuildNguDocMainHallTongDan.cs` 161 KB, `UpgradeNguDocFoliageVariety.cs` 95 KB) + throwaway scripts like `HotfixCheck.cs`. Meanwhile `scripts/blender/` has only 1 file (`blender_asset_template.py`), risking the exact same Python bloat.
2. **Paying LLM Tokens for Deterministic Checks:** ~40–50% of `qa-*.md` failure conditions are hard JSON metrics (`consoleErrors`, `orthoViolations`, `lod0Tris`, `useInstancing: false`, `DetailRenderMode.Grass`, `anchoredPct >= 85%`, missing files) that Python can grade in `< 0.5s` for **0 tokens**.
3. **Flat `xhigh` Effort Everywhere:** Heavy `thinking_tokens` (48.5% of output) spent even on JSON-driven assembly (`level-assembly`) and visual checklist grading (`qa-*`).
4. **AGY UI `with_budget` Too Low:** `u3d_stage_qa_workflow.py` defaults to `maxTokens = 300_000`, `maxSeconds = 600` — guaranteed `BudgetExceeded` on any 2+ step `gemini-4-neon` pipeline (since 1 step already used `210k` tokens / `471s`).

---

## 3. v4.4 Implementation Plan (Actionable Tasks for AGY)

Execute in order; keep all existing tests and contracts green.

### Task 1 — Deterministic 0-Token Pre-QA Gate (`scripts/orchestrator/qa_precheck.py`)
- Create pure-stdlib Python CLI `scripts/orchestrator/qa_precheck.py` with `--self-test`.
- **Inputs:** `--stage <blender-asset|shader-lookdev|flora-terrain|level-assembly> --step-id <id> --qa-role <qa-*> --sandbox-dir <path> [--static-only] --out-report <path>`
- **Hard Deterministic Checks (0 LLM tokens):**
  - Common: `evidence/` non-empty; if `not static_only`, require `>= 1` image (`.png/.jpg/.webp`).
  - `blender-asset`: require `lod-stats.json` -> verify `LOD0/LOD1/LOD2` ratios, `0` non-manifold/degenerate warnings, tier tri budget.
  - `shader-lookdev`: require `shader-audit.json` -> verify `0` compile errors, `0` warnings, `0` Ortho-safety (`unity_OrthoParams.w`) violations.
  - `flora-terrain`: require `grass-report.json` -> verify `useInstancing == false`, `renderMode == "Grass"` (never `VertexLit`), `anchoredPct >= 85`, bridge/deck exclusion `>= 0.55m / 0.45m`, blend metrics (`|meanLumaDelta| <= 18`, `meanHueDeltaDeg <= 18`, `clashPixelPct <= 8`).
  - `level-assembly`: require `budget.json` & `playmode-snapshot.json` -> verify `consoleErrors == 0`, `shaderErrors == 0`, mobile tri budget `<= 150000`, and `allOriginalsIntact == true` if `ai-asset-report.md` present.
- **Behavior:**
  - If ANY hard check fails -> write schema-valid `qa-report.json` (`verdict: "FAIL"`) and exit `2` (**skip AI Blind QA completely, 0 tokens spent**).
  - If ALL checks pass AND `--static-only` is set -> write schema-valid `qa-report.json` (`verdict: "PASS"`) and exit `0` (**skip AI Blind QA, 0 tokens spent**).
  - Otherwise exit `10` ("PRECHECK_PASS_NEED_VISUAL_QA") -> runner proceeds to Blind QA AI.
- Wire `qa_precheck.py` into **both** `scripts/orchestrator/runners/watch_dispatch.ps1` and `scripts/orchestrator/runners/u3d_stage_qa_workflow.py` right after staging `qa-sandbox/`.

### Task 2 — Verified Tool Registry (`scripts/tool-registry.json`, `<= 4 KB`) + Auto-Injection
- Create `scripts/tool-registry.json` indexing all verified reusable tools by `role`:
  - `blender-asset`: `scripts/blender/u3d_blender_lib/` + `blender_asset_template.py`, `AssetStudyTools.cs`, `overlay_compare.py`, `build_contact_sheet.py`, `image_to_pbr.py`.
  - `shader-lookdev`: `lint_shaders.py`, `image_to_pbr.py`, `QaCaptureAndInspectTools.cs`, `packages/com.vanch.u3d-workflow.{urp,birp}`.
  - `flora-terrain`: `FloraAndTerrainTools.cs`, `verify_terrain_grass_blend.py`, `image_to_pbr.py`, `build_contact_sheet.py`.
  - `level-assembly`: `LevelAssemblyTools.cs`, `QaCaptureAndInspectTools.cs`, `VerifySceneGeometry.cs`, `AuditMobileBudget.cs`, `ExportAiAssetReport.cs`, `SampleSceneProbe.cs`.
- Each entry stores: `id`, `roles`, `path`, `entry`, `verifiedOn`, `argsSummary`, `outputs`, `forbidsRewriting: true`.
- Update `watch_dispatch.ps1` and `u3d_stage_qa_workflow.py` to read `scripts/tool-registry.json` and **auto-inject only the active role's verified tools** into the Builder prompt with explicit directive: *"Call these verified tools via JSON/CLI; do NOT rewrite equivalent boilerplate scripts."*

### Task 3 — Modular Shared Libraries (Eliminate Boilerplate Rewrites)
1. **Blender Shared Library (`scripts/blender/u3d_blender_lib/`):**
   - Refactor reusable helpers out of `scripts/blender/blender_asset_template.py` into:
     - `mesh_ops.py` (metric scale `1 unit = 1 m`, pivot `Y=0`, skirt `-0.40 m`, outward normals, manifold check, hero bevel)
     - `uv_bake.py` (non-overlapping UV unwrap, Cycles CPU PBR bake `_D/_N/_M/_AO`)
     - `lod_export.py` (Tier A–D 3-LOD generation, Unity FBX export `-Z/+Y`, `lod-stats.json`)
     - `studio_render.py` (5-view turnaround + 3-LOD wireframe renders + contact sheet for `qa-blender-asset`)
   - Keep `scripts/blender/blender_asset_template.py` working cleanly as a thin template importing `u3d_blender_lib` (`--self-test` must pass).
2. **Unity Out-of-Assets Shared Tools (`scripts/unity/Tools/`):**
   - `FloraAndTerrainTools.cs`: JSON-driven `PaintDomainWarpedGrassJson` (hard-locked to `DetailRenderMode.Grass`, `useInstancing = false`, `0.55 m` boardwalk / `0.45 m` deck exclusions, auto-emits `grass-report.json`), eliminating 95 KB per-map foliage scripts.
   - `QaCaptureAndInspectTools.cs`: JSON-driven `InspectShadersAndDetailsJson` + `CaptureMultiViewPanelJson` (Stress Cameras `(0,0,0)` / under-bridge / waterline + Eye-Level 1:1 stitched into 2×1 / 2×2 PNG panels), eliminating throwaway `HotfixCheck.cs` scripts.

### Task 4 — `gemini-4-neon` Effort Tiering & AGY UI Budget Calibration
- Update `scripts/orchestrator/config/roles.json` (still **100% `gemini-4-neon`**, zero `carbon`):
  - `blender-asset`, `shader-lookdev`: `"effort": "xhigh"`
  - `flora-terrain`, `level-assembly`: `"effort": "high"`
  - `qa-blender-asset`, `qa-shader`, `qa-flora`, `qa-level`: `"effort": "medium"`
- Update `scripts/orchestrator/runners/u3d_stage_qa_workflow.py` defaults:
  - `maxTokens = 1_200_000`, `maxAgents = 12`, `maxSeconds = 2400`.
- Enforce contact-sheet consolidation (`build_contact_sheet.py`) before QA staging in `qa-*.md` / Builder prompts to minimize vision token count.

### Task 5 — Validation & Verification Checklist (Must Run Before Handoff)
```powershell
python -B scripts/python/validate_pack.py --self-test
python -B scripts/orchestrator/qa_precheck.py --self-test
python -B scripts/blender/blender_asset_template.py --self-test
.\scripts\orchestrator\run_pipeline.ps1 -Mode status -ProjectPath .
```
- Extend `scripts/python/validate_pack.py` to validate `scripts/tool-registry.json` (valid JSON, `<= 4096 B` or budgeted, all referenced `path`s exist on disk) and verify `qa_precheck.py` exists.
- Confirm pure ASCII in all `.ps1` files (avoid UTF-8 without BOM em-dash parse bugs on Windows PowerShell 5.1).

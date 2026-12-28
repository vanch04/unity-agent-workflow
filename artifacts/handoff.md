# Session Context & Handoff — `unity-agent-workflow` (`v4.4` Clean Portable Kit)

- **Updated:** 2026-12-28 14:28 (+07:00)
- **Branch:** `main` (3 local commits ahead of `origin/main`: `7695f3e`, `0323744`, `c815232` + uncommitted clean-kit upgrades listed below)
- **Kit Status:** Clean portable plugin/skill repository (**zero nested Unity sample projects**; all tests PASS).
- **Hard Rules (User-Locked):**
  1. **100% Blender-Only 3D Meshes** (`ZERO` C# procedural mesh generation); Unity C# strictly for JSON scene assembly, terrain/grass painting, shader/material wiring, lighting, cameras, and QA audits.
  2. **100% `gemini-4-neon`** (zero `carbon`); control cost via effort tiering (`xhigh` / `high` / `medium`), 0-token `qa_precheck.py`, and shared reusable libraries.
  3. **Design-First Read-Only Source Policy:** Never mutate original artist folders (`Assets/ArtResources/`, `Art/`, `Prefabs/`, `Scenes/`, `Terrain_Data/`, `Editor/`) or hand-edit `Packages/manifest.json` / `ProjectSettings/ProjectSettings.asset`; enforced both in `rules/AGENTS.md` and deterministically via `hooks.json`.
  4. **In-Project Persistent 6-Layer Blind QA Sandbox:** `artifacts/dispatch/runs/<stepId>/attempt-XX/qa-sandbox/` shared 100% between AGY UI (`run_workflow`) and CLI (`watch_dispatch.ps1`).
  5. **Interactive Choices & Human Gates:** Present multi-option decisions via `ask_question` UI; never commit/push without explicit user confirmation.

---

## 1. Completed & Verified Upgrades (Ready to Commit in Working Tree)

### A. Blender Shared Primitives & Pre-UV Hygiene (`L-MESH-13`)
- **NEW `scripts/blender/u3d_blender_lib/arch_primitives.py`** (exported in `__init__.py` & registered in `scripts/tool-registry.json`): `PartBuilder` with `add_box`, `add_framed_panel`, `add_cylinder`, `add_bishop_tube(..., v_band=...)`, watertight parametric-slope `add_gable_thatch_roof` / `add_shed_thatch_roof` / `add_cupola_thatch_roof` (`v_max=0.98`, `nonManifold=0`), `add_gable_triangle_wall`, and `make_textured_preview_material`.
- **UPDATED `scripts/blender/u3d_blender_lib/studio_render.py`:** Added `_create_y0_skirt_mask()` (`mask_below_z0=True`) so `-0.40 m` terrain skirts do not distort ortho turnaround silhouettes.
- **UPDATED `lessons/mesh-and-roof-lessons.md` & `skills/u3d-mesh-architecture/SKILL.md`:** Added **`L-MESH-13`** (mandatory Pre-UV `_BaseMap` classification: `Tileable` vs `TrimSheet v_band` vs `FramedCutout 0..1` vs `BakedAtlas`, parametric slope UVs, real texture preview in Blender).

### B. Pure-Stdlib `overlay_compare.py` False-Fail Fix
- **UPDATED `scripts/python/overlay_compare.py`** (100% stdlib, `schemaVersion: 1` & existing CLI flags unchanged):
  - Replaced global pixel thresholding in `extract_foreground_mask()` with **iterative 4-way border-connected BFS flood-fill** (`collections.deque`) so enclosed dark cores/shadows remain foreground (`1`).
  - Added pure-stdlib PNG alpha extraction (`colorType == 6` RGBA and `colorType == 4` Grayscale+Alpha); uses `alpha >= 16` directly when `min_alpha < 250`.
  - Added adaptive `bg_tol` using four `5×5` corner patches (`bg_tol=5.0` when `spread <= 3`, `16.0` when `spread > 3`) plus optional `--bg-tol <float>` override.
  - Verified on `--self-test` (PASS), external dark-backdrop renders (`oni_dragon_shrine`: plinth IoU `0.81 / 0.79 / 0.82` PASS), and Xà Điện regression (`0.94 / 0.89 / 0.93` PASS).

### C. Antigravity Plugin Standard Completion & `PreToolUse` Safety Guard
- **NEW `hooks.json` + `scripts/python/u3d_pretool_guard.py` (33/33 self-tests PASS + 5/5 `cmd /c` E2E PASS):**
  - `deny`: direct writes/edits/shell overwrites on `Packages/manifest.json`, `Packages/packages-lock.json`, `ProjectSettings/ProjectSettings.asset`, and read-only Unity source folders (`Assets/{ArtResources,Art,Prefabs,Scenes,Terrain_Data,Editor}/`), exempting `Assets/_AI_Generated/`, `AgentBuilders/`, `artifacts/`, `packages/`.
  - `deny`: `unity ... console clear`.
  - `ask` (Human Gate): `git push` (ignores quoted strings inside commit messages).
- **UPDATED `plugin.json` + NEW `assets/logo.svg`:** Added `logo` (`assets/logo.svg`, 256×256 transparent SVG) and `author`.
- **UPDATED `skills/skill-router.json` (`13,727 / 15,000 B`) & `skills/u3d-qa-release/references/build-web-and-release.md`:** Added `craft-game-floors` under `externalUnityPlugin.delegatesBySkill.u3d-qa-release`, registered `u3d_pretool_guard.py`, and added `optionalExternalPlugins.chrome-devtools-plugin` for `webgl_webgpu`.
- **UPDATED `scripts/python/validate_pack.py`:** Enforces `plugin.json` `logo` validation, `hooks.json` schema & referenced script existence, and `optionalExternalPlugins` validation.

### D. Unified `UI ↔ CLI` Orchestrator Live Verification & Fixes
- Verified live bidirectional cross-resume (`UI → CLI → UI`) on `artifacts/dispatch/pipeline.json` (`sync-demo-ui-cli-v44`): UI completed Step 1 (`10s`, 0-token `qa_precheck.py` PASS) → CLI auto-skipped Step 1 and completed Step 2 (`0.16s`, 0-token `qa_precheck.py` PASS) → UI resumed and auto-skipped both steps (`0` tokens).
- **FIXED 2 real production bugs in `scripts/orchestrator/runners/watch_dispatch.ps1`:**
  1. `Resolve-PythonExecutable` now probes candidate execution (`python -B -c "import sys; print(sys.executable)"`) instead of blindly excluding all `*\WindowsApps\*`, properly detecting real Microsoft Store Python installs so 0-token `qa_precheck.py` works in CLI mode.
  2. CLI Blind QA prompt now passes exact staged JSON file lists (`ref/*`, `evidence/*`) and forbids shell/Bash commands inside the read-only `allow: []` sandbox (100% parity with `u3d_stage_qa_workflow.py`).

### E. Clean Portable Kit Separation (`samples/` Extracted)
- Gracefully closed Unity Editor locking `jx3d-urp-sample` and moved `jx3d-urp-sample` + `jx3d-birp-sample` + `README.md` out of the kit repo to sibling `../samples/`.
- Updated `.agents/skills.json` in both moved sample projects to inherit from `../../unity agent workflow/.agents/skills.json` and documented UPM package re-link commands in `../samples/README.md`.
- Removed `samples/` from kit repo (`6,986` tracked entries deleted from working tree), added `/samples/` to `.gitignore`, cleaned all stale `samples/` references across kit docs/scripts (`0` hits remaining), and created **[docs/NEW_PROJECT_SETUP.md](../docs/NEW_PROJECT_SETUP.md)** linked from [README.md](../README.md).

---

## 2. Verification Status (All Green)

| Check | Result |
| :--- | :---: |
| `python -B scripts/python/validate_pack.py --self-test` | **PASS** (18 skills, `plugin.json`, `hooks.json`, `rules/AGENTS.md`, `skill-router.json`, `.agents/skills.json`, lessons, 0 YAML, 0 broken links) |
| `python -B scripts/python/u3d_pretool_guard.py --self-test` | **PASS** (33/33 cases + 5/5 `cmd /c` E2E) |
| `python -B scripts/python/overlay_compare.py --self-test` | **PASS** (incl. dark-core flood-fill + RGBA/Gray+Alpha) |
| `python -B scripts/orchestrator/qa_precheck.py --self-test` | **PASS** |
| Bidirectional `UI → CLI → UI` live pipeline test | **PASS** (0-token auto-skip verified both ways) |

---

## 3. Open / Next Recommended Actions

1. **Commit & Push Clean Kit (`main`):** Stage & commit all clean-kit upgrades + `samples/` removal once user confirms (ask explicit confirmation before `git push`).
2. **Optional Antigravity Plugin Integrations (deferred from earlier audit):**
   - **Option 1 (`blender` plugin):** Hybrid CLI + `blender_blender` MCP (`search_api_docs` / `get_python_api_docs` + optional viewport/blend inspection).
   - **Option 2 (`gemini-api-cli`):** Optional shell image/transparent cutout (`--background transparent`) & CLI-mode media generation fallback.
   - **Option 4 (Global Plugin Install):** Install/link kit into `~/.gemini/config/plugins/unity-agent-workflow/` so every external Unity project auto-loads `rules/AGENTS.md`, `hooks.json`, and all 18 skills.
3. **If Reopening External Samples (`../samples/`):** Run the 2 `unity command package add` commands in `../samples/README.md` to re-point local UPM packages (`com.vanch.u3d-workflow.{core,urp|birp}`) to the sibling kit folder.

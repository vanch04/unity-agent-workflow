# Session Context & Handoff — `unity-agent-workflow` (`v6.0` Clean Architecture)

- **Updated:** 2027-01-02 (+07:00)
- **Repo:** Portable Unity 6 Agent Workflow Kit (`main`, `v6.0.0` Clean Architecture — zero nested sample Unity projects, zero hardcoded machine paths)

## Standing Rules (User-Locked)
1. **Non-Destructive Sandbox (Hard Red Line):** NEVER edit, rename, move, or mutate artist source folders (`Assets/ArtResources/`, `Assets/Art/`, `Assets/Prefabs/`, `Assets/Scenes/` originals, `Assets/Terrain_Data/`, `Assets/Editor/`). Write all AI assets strictly under `Assets/_AI_Generated/Maps/<sceneId>/` (or `Assets/_AI_Generated/Shared/`) and project scripts under `<project>/AgentBuilders/`.
2. **Deterministic Engine Core (0 AI Tokens):** Never rewrite lighting, importer, or shader boilerplate per map. Install UPM packages (`packages/com.vanch.u3d-workflow.{core,urp,birp}`) via `unity command package add --confirm true --wait true`, lock lighting/SSAO/ACES/`SharedPlates` via `LookdevPresetEngine.cs`, and rely on `U3DAssetImportGuard` for Blender FBX normals/MikkTSpace/ASTC import locks.
3. **100% Unity-Render Blind QA:** Never grade assets from Blender Cycles renders. Every asset step runs `AssetStudyTools.ImportAndCaptureUnityStudyJson` (auto-invoked by `runner.py`) and is verified by `qa-asset` strictly on real Unity renders (`unity-hero-3q.png`, `unity-turnaround.png`, `unity-lods.png`, `asset-audit.json`), capped at `maxQaRetries = 2`.
4. **Private Orchestrator Notes:** Keep machine-specific project state, local paths, and personal folder IDs strictly inside gitignored `.orchestrator-brain/` — never commit private IDs or host paths into the portable kit.
5. **Git Safety Gate:** Never `git commit` or `git push` without explicit user confirmation.

---

## 1. Completed & Verified Kit Upgrades (`v4.7/v5.1 -> v6.0.0`)

Restructured the kit from v5.1 (`18` skills, `21` symptom lessons, `1,790`-line `watch_dispatch.ps1`, `2,046`-line `qa_precheck.py`, Cycles-graded QA) into a lean, deterministic **v6.0 Clean Architecture** (`-86%` skill bloat, `-78%` orchestrator bloat, **100% Unity-Render Blind QA**):

### A. Deterministic Engine Core (0 AI Tokens)
- **`packages/com.vanch.u3d-workflow.core/Editor/U3DAssetImportGuard.cs`** (`v2.0.0`): Automatic `AssetPostprocessor` scoped strictly to `Assets/_AI_Generated/` — enforces Blender FBX `ModelImporterNormals.Import` + `CalculateMikk` tangents, Texture `NormalMap`/`sRGB=false`, foliage mip coverage, and Mobile ASTC (`6x6`/`5x5`/`4x4`).
- **`scripts/unity/Tools/LookdevPresetEngine.cs`** + `docs/templates/lookdev-profile.template.json`: Pipeline-agnostic (URP + BIRP) engine locking Sun/Ambient, URP 4-cascade splits (`Cascade 0 <= 40 m`), persistent SSAO & ACES `VolumeProfile` (`0` null components), and generating clean `SharedPlates` materials (`_UseWorldSpaceUV=1` where tiled, clean weathering defaults `0`).
- **`scripts/unity/Tools/AssetStudyTools.cs` (`ImportAndCaptureUnityStudyJson`)**: Real-Unity Study capture hook (`~0.58 s` runtime) mirroring active scene Sun + ACES Post-Processing + MSAA to emit `unity-hero-3q.png` (`1280x720` beside `1.70 m` human ref), `unity-turnaround.png` (`1920x1080` 4-side), `unity-lods.png` (`1440x480`), and `asset-audit.json`.
- **Clean Shaders & Auditors:** `URP_MobileWeatheredArch` (`_UseWorldSpaceUV`, clean defaults, `_OcclusionMap.g` crevice), `URP_MobileFoliageCutout` (`VFACE` + sky ambient floor), `URP_MobileStylizedWater` (soft foam/glints), `AuditMobileBudget.cs` (fixed `ClassifyAssetCategory`, per-instance LOD0 tris, `>= 85%` Grove guard), `VerifySceneGeometry.cs`, `SampleSceneProbe.cs`.

### B. Single Pure-Python Orchestrator + 100% Unity-Render Blind QA
- Replaced legacy `watch_dispatch.ps1`, `qa_precheck.py`, `parallel_cli_runner.py`, `u3d_stage_qa_workflow.py`, `batch_runner.py`, `run_pipeline.ps1`, `start_watcher.bat`, and 7 legacy QA rubrics with **`scripts/orchestrator/{runner.py, dag.py, precheck.py}`**.
- Unified **`config/roles.json`** (`5` roles + `4` critics), **`qa-skills/qa-{layout,lookdev,asset,world}.md`**, and flat 6–7 step **`docs/templates/pipeline.template.json`**.
- `runner.py` executes parallel Blender workers (`maxBlenderParallel=2`) + serialized `unity_lock` Unity Study Capture Hook; `precheck.py` blocks Cycles-only renders (`PRE-ASSET-CYCLES-ONLY`) and enforces `maxQaRetries=2`.

### C. 5 Core Skills, `presets/`, Rules & Dashboard MCP App
- Consolidated `18` skills + `21` lessons -> **`5` Core Skills**: `u3d-director`, `u3d-layout-terrain`, `u3d-lookdev`, `u3d-assets` (3-Track Hybrid: `ARCH_MODULAR` + `SharedPlates`, `ORGANIC_SCULPT` Image-to-3D + retopo, `FOLIAGE_CARDS` `<= 120t` Grove), `u3d-assembly-qa`.
- Extracted reusable style cards into **`presets/{art-styles,arch-styles,biomes}.md`**; consolidated docs into **`docs/ARCHITECTURE.md`** + lean **`rules/AGENTS.md`** + **`plugin.json`** (`6.0.0`).
- Rewired **`scripts/mcp/u3d_workflow_mcp.py`** & **`scripts/mcp/dashboard_app.html`** to launch `runner.py` / `intake_map_folder.py` directly (zero PowerShell), validate DAG via `dag.py`, and read style presets from `presets/`.

---

## 2. Verification Status (100% PASS)
- `python -B scripts/python/validate_pack.py --self-test`: **PASS** (`5` core skills, `0` broken links, `0` machine paths)
- `python -B scripts/python/lint_shaders.py packages --fail-on-warnings`: **PASS** (`9/9` shaders, `0` errors/warnings, `0` ortho-safety violations)
- `dag.py --self-test` (`4/4`), `precheck.py --self-test` (`4/4`), `runner.py --self-test`, `u3d_workflow_mcp.py --self-test` (`14/14`), `u3d_pretool_guard.py --self-test` (`33/33`), and all `24/24` `scripts/python/* --self-test`: **ALL PASS**
- Unity 6 (`6000.7.1f1`) live compile & smoke test verified on URP pilot (`AuditMobileBudget` `0` err, `VerifySceneGeometry` `0` err, `SampleSceneProbe` `0` issues with `Cascade 0 = 25.2 m`, `ExportAiAssetReport` `allOriginalsIntact = true`, live `AssetStudyTools` capture `579 ms`).

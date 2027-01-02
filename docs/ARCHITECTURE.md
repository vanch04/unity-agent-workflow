# Unity 6 Agent Workflow Kit — v6.0 Clean Architecture

Kit v6.0 separates **Deterministic Engine Code (0 AI tokens)** from **AI Creative Decisions**, replacing 18 overlapping skills, 21 symptom lessons, and a 1,790-line PowerShell dispatcher with **5 Core Skills**, **1 Pure-Python Orchestrator (`runner.py`)**, and **100% Unity-Render Blind QA**.

## 1. Three Clean Layers

| Layer | Responsibility | Key Files |
| :--- | :--- | :--- |
| **Deterministic Engine Core (0 AI Tokens)** | Eliminates repeating visual/import bugs at the engine level: auto-locks Blender FBX `Normals=Import` + `CalculateMikk` + ASTC textures, applies URP/BIRP Lighting + tight `Cascade 0 <= 40m` + SSAO + ACES Volume + clean `SharedPlates` materials, captures real `1280×720` Unity Study renders, and enforces objective geometry/budget invariants. | `packages/com.vanch.u3d-workflow.{core,urp,birp}` (`U3DAssetImportGuard.cs`, clean shaders), `scripts/unity/Tools/{LookdevPresetEngine,AssetStudyTools,LevelAssemblyTools,FloraAndTerrainTools,GenericLayoutBuilder}.cs`, `scripts/unity/Checks/{VerifySceneGeometry,AuditMobileBudget,SampleSceneProbe,BootstrapAiSandbox,ExportAiAssetReport,IndexAssetLibrary}.cs` |
| **Single Python Orchestrator + Dashboard** | Runs flat 6–7 step DAG pipelines with parallel Blender workers + serialized Unity lock, automatically invokes the **3-Second Unity Study Capture Hook** after Blender exports, runs lean `precheck.py`, grades strictly on **real Unity renders** in isolated Blind QA sandboxes (`maxQaRetries = 2`), and syncs live state/logs with the MCP Dashboard UI. | `scripts/orchestrator/{runner.py,dag.py,precheck.py}`, `scripts/orchestrator/config/roles.json`, `scripts/orchestrator/qa-skills/qa-{layout,lookdev,asset,world}.md`, `scripts/mcp/{u3d_workflow_mcp.py,dashboard_app.html}` |
| **5 Core Skills + Style Presets** | Single source of truth for AI creative workflows (`~22 KB` total skills, zero duplicated rules) plus modular style cards read by both Agents and the Dashboard 2-Layer Art Direction Picker. | `skills/{u3d-director,u3d-layout-terrain,u3d-lookdev,u3d-assets,u3d-assembly-qa}/SKILL.md`, `skills/skill-router.json`, `presets/{art-styles,arch-styles,biomes.md}` |

## 2. Flat 6–7 Step Production Flow

1. **`step-01-layout-terrain` (`HC-1`, `pauseAfter: true`)**: Bootstrap + `art-direction.md` + camera/elevation calibration + spatial solve + 4-layer water-bounded Terrain & Graybox → Unity capture → `qa-layout` → **Human Gate #1**.
2. **`step-02-unity-lookdev-slice` (`HC-2A`, `pauseAfter: true`)**: Run `LookdevPresetEngine.cs` + build 1 real Unity Vertical Slice (1 Hero + 1 Plaza/Water + 1 Tree) → Unity `1280×720` capture + `lookdev-integrity.json` → `qa-lookdev` → **Human Gate #2**.
3. **`step-03a/b/c-assets-*` (Parallel 3-Track Hybrid Factory)**:
   - **Track 1 (`ARCH_MODULAR`):** Blender clean semantic sub-meshes + locked `SharedPlates` + optional `4C` focal decal (zero blind cage bake on architecture). Type B repos reuse `>=60%` source assets read-only first.
   - **Track 2 (`ORGANIC_SCULPT`):** Image-to-3D (`Hunyuan3D`) → curvature-weighted retopo + white-gutter AO / tight-cage texture transfer.
   - **Track 3 (`FOLIAGE_CARDS`):** Pure `#FFFFFF` botanical cutouts + `<= 120–240t` Grove (`>= 85%`) & Hero trees (`URP/BIRP_MobileFoliageCutout`).
   - Every asset triggers `runner.py`'s **Unity Study Capture Hook** (`AssetStudyTools.ImportAndCaptureUnityStudyJson`) before `qa-asset` Blind QA — **NEVER graded on Blender Cycles**.
4. **`step-04-world-assembly`**: Data-driven JSON world assembly (`LevelAssemblyTools.cs`), continuous cliff belts, lush forest/grass scatter (`DetailRenderMode.Grass`, `useInstancing = false`), `VerifySceneGeometry` (`0` err), `AuditMobileBudget` (`0` err) → `qa-world`.
5. **`step-05-playmode-handoff` (`HC-3`, `pauseAfter: true`)**: Live Play Mode `SampleSceneProbe`, `ExportAiAssetReport` (`allOriginalsIntact == true`), `SCENE_CONTEXT.md` & `PROJECT_WORKTREE.md` refresh → **Human Gate #3**.

## 3. Running Pipelines & Validation

```powershell
# Run a pipeline via the unified pure-Python orchestrator
python -B scripts/orchestrator/runner.py --project-path <unity-project> --pipeline <pipeline.json> --allow-all-tools

# Check pipeline status (0 tokens)
python -B scripts/orchestrator/runner.py --project-path <unity-project> --pipeline <pipeline.json> --mode status

# Run full kit self-tests
python -B scripts/python/validate_pack.py --self-test
python -B scripts/orchestrator/dag.py --self-test
python -B scripts/orchestrator/precheck.py --self-test
python -B scripts/orchestrator/runner.py --self-test
python -B scripts/python/lint_shaders.py packages --fail-on-warnings
```

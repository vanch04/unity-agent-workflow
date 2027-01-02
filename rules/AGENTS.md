# Unity 6 Agent Workflow Rules (`unity-agent-workflow` v6.0)

Portable Clean-Architecture kit for Unity 6 (URP & BIRP). Target external Unity projects via `--project-path <project>` and resolve kit tools relative to `<kit>/`. Load only the active skill from `<kit>/skills/skill-router.json` (`5` Core Skills) and style cards from `<kit>/presets/`.

## 1. Non-Destructive Sandbox & Engine-First Rule
- **Hard Red Line (Read-Only Originals):** NEVER edit, rename, move, or mutate artist source folders (`Assets/ArtResources/`, `Assets/Art/`, `Assets/Prefabs/`, `Assets/Scenes/` originals, `Assets/Terrain_Data/`, `Assets/Editor/`). Write all AI assets strictly under `Assets/_AI_Generated/Maps/<sceneId>/` (or `Assets/_AI_Generated/Shared/`).
- **Design-First Policy:** On existing-library repos (Type B), place original source prefabs/FBXs directly read-only via `LevelAssemblyTools.cs`. Defer copy/optimize (`OPT_*`) until the user approves the finished look.
- **Deterministic Engine Core (0 AI Tokens):** Never rewrite lighting, importer, or shader boilerplate per map:
  - Install `<kit>/packages/com.vanch.u3d-workflow.{core,urp,birp}` via `unity command package add --confirm true --wait true` (never hand-edit `Packages/manifest.json`). `U3DAssetImportGuard` auto-locks Blender FBX `Normals=Import` + `CalculateMikk` + Mobile ASTC.
  - Lock lighting, tight `Cascade 0 <= 40 m`, SSAO, persistent ACES `VolumeProfile`, and clean `SharedPlates` materials (`_UseWorldSpaceUV=1` on stretched tiles, clean weathering defaults `0`) via `<kit>/scripts/unity/Tools/LookdevPresetEngine.cs`.
  - Keep project scripts outside `Assets/` in `<project>/AgentBuilders/` (0 domain reloads).

## 2. Flat 6–7 Step Flow & Unity-Render Blind QA
Run pipelines via `<kit>/scripts/orchestrator/runner.py` (or Dashboard UI). Never execute an entire map without Human Checkpoints:
1. **`HC-0` (`u3d-director`):** Lock 3 axes (`Archetype × URP/BIRP × Platform`), `art-direction.md`, `lookdev-profile.json`, and `production-plan.md` → **STOP for approval**.
2. **`HC-1` (`u3d-layout-terrain`, `pauseAfter: true`):** Calibrate refs, solve spatial footprints, build 4-layer water-bounded Terrain + Graybox (zero flat green `GB_OuterSkirt_*` slabs on water islands) → `qa-layout` → **STOP for approval**.
3. **`HC-2A` (`u3d-lookdev`, `pauseAfter: true`):** Apply `LookdevPresetEngine.cs` + build 1 real Unity Vertical Slice (1 Hero + 1 Plaza/Water + 1 Tree) → `qa-lookdev` → **STOP for visual sign-off before parallel assets**.
4. **3-Track Hybrid Assets (`u3d-assets`):**
   - **Track 1 (`ARCH_MODULAR`):** Clean Blender semantic sub-meshes + `SharedPlates` + optional `4C` focal decal (ZERO blind cage bake on buildings).
   - **Track 2 (`ORGANIC_SCULPT`):** Image-to-3D (`Hunyuan3D`) → clean retopo + safe UV/texture bake.
   - **Track 3 (`FOLIAGE_CARDS`):** Pure `#FFFFFF` cutouts + `<= 120–240t` Grove (`>= 85%` of forest) & Hero trees (`URP/BIRP_MobileFoliageCutout`).
   - **Unity-Render QA Only:** Every asset step runs `AssetStudyTools.ImportAndCaptureUnityStudyJson` (auto-invoked by `runner.py`) and is graded by `qa-asset` strictly on **real Unity renders** (NEVER Blender Cycles), capped at `maxQaRetries = 2`.
5. **`HC-3` (`u3d-assembly-qa`, `pauseAfter: true`):** JSON world assembly (`LevelAssemblyTools.cs`), continuous cliff belts, lush forest/grass (`DetailRenderMode.Grass`, `useInstancing = false`), `VerifySceneGeometry` (`0` err), `AuditMobileBudget` (`0` err), Play Mode `SampleSceneProbe`, and `ExportAiAssetReport.cs`.

## 3. Editor Safety, Official Unity Plugin & Handoff
- Check `unity command editor status` before Unity runs (halt if `blocked_by_dialog`; enable `editor set_auto_tick --enabled true`). Never call `console clear`.
- Delegate core Unity APIs (NavMesh, UI Toolkit, Physics, Audio, `unity-pipeline`) to `using-unity` / `unity-pipeline`. Ask explicit approval before Editor installs, login/licenses, `git commit`/`push`, or release builds.
- Never `read_file` raw `asset-library-catalog.json` or `ai-asset-report.json`; validate kit changes with `python -B scripts/python/validate_pack.py --self-test`.

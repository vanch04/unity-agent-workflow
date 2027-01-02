---
name: u3d-director
description: Stage 0 Director & Art Direction skill for Unity 6 (URP/BIRP): classifies Archetype x Pipeline x Platform, creates docs/art-direction.md + lookdev-profile.json + production-plan.md + flat 6-7 step v6.0 pipeline.json, and enforces Read-Only source protection and HC-0..HC-3 checkpoints.
---

# Unity 6 Director & Planner (`u3d-director`)

Use this skill at kickoff (`HC-0`) or when planning a new map from `artifacts/intake/<mapId>/` references.

## 1. Non-Negotiable Red Lines
- **Read-Only Source Folders:** NEVER edit, rename, move, or mutate `Assets/ArtResources/`, `Assets/Art/`, `Assets/Prefabs/`, `Assets/Scenes/` (artist originals), `Assets/Terrain_Data/`, or `Assets/Editor/`. All AI output lives strictly inside `Assets/_AI_Generated/Maps/<sceneId>/` (or `Assets/_AI_Generated/Shared/`).
- **Design-First Policy:** On existing-library repos (**Type B**), place source prefabs/FBXs directly read-only via `LevelAssemblyTools.cs`. Defer mobile copy/optimize (`OPT_*`) until Level Design is approved.
- **Outside `Assets/`:** Keep per-project C# builders in `<project>/AgentBuilders/` (0 domain reloads) and invoke shared kit tools directly from `<kit>/scripts/`. Install UPM packages (`com.vanch.u3d-workflow.{core,urp,birp}`) via `unity command package add --confirm true --wait true` (never hand-edit `Packages/manifest.json`).
- **Official Unity Plugin:** Delegate engine subsystems (NavMesh, UI Toolkit, Physics, Audio, Render Graph custom features, `unity-pipeline` CLI) to `using-unity` / `unity-pipeline`.

## 2. Three Orthogonal Axes (Lock in `HC-0`)
1. **Archetype:** `Type A (Greenfield Scratch)` vs `Type B (Existing Library-First — reuse >=60% matches read-only, build only missing gaps)`.
2. **Render Pipeline:** `URP 6` (`com.vanch.u3d-workflow.urp`) vs `BIRP` (`com.vanch.u3d-workflow.birp`).
3. **Platform:** `Mobile (Android/iOS, <=150k LOD0 tris, <=4 TerrainLayers, ASTC)` vs `PC Desktop (<=500k tris)` vs `Web`.

## 3. Art Direction & LookDev Profile Lock
- Load ONLY 1 visual style from `<kit>/presets/art-styles/*.md` (+ optional 1 secondary mix), 1 architectural playbook from `<kit>/presets/arch-styles/*.md`, and 1 biome row from `<kit>/presets/biomes.md`.
- Write three concise contracts before running Step 1:
  1. `docs/scenes/<sceneId>/art-direction.md` (palette hexes, lighting mood, weathering level `0.0..1.0`, foliage species).
  2. `Assets/_AI_Generated/Maps/<sceneId>/Data/lookdev-profile.json` (from `docs/templates/lookdev-profile.template.json` — drives `LookdevPresetEngine.cs` deterministically with 0 AI guesswork).
  3. `docs/scenes/<sceneId>/production-plan.md` + flat `artifacts/dispatch/pipelines/<sceneId>.pipeline.json` (from `docs/templates/pipeline.template.json`).

## 4. Flat 6–7 Step v6.0 Pipeline Contract
- **Step 1 (`layout`, `pauseAfter: true`):** `u3d-layout-terrain` → Unity Layout/Graybox + `qa-layout` → **HC-1 Human Gate**.
- **Step 2 (`lookdev`, `pauseAfter: true`):** `u3d-lookdev` → `LookdevPresetEngine.cs` + 1 Hero + 1 Water/Plaza + 1 Tree in real Unity → `qa-lookdev` → **HC-2A Vertical Slice Gate**.
- **Step 3A/3B/3C (`assets`, parallel):** `u3d-assets` 3-Track Hybrid Factory (Arch Modular / Organic Sculpt / Flora Cards) → automatic 3-second **Unity Study Capture Hook** → `qa-asset` (**ALWAYS real Unity renders, NEVER Blender Cycles**).
- **Step 4 (`assembly`):** `u3d-assembly-qa` → JSON placement + cliff belts + lush forest scatter → `qa-world`.
- **Step 5 (`qa`, `pauseAfter: true`):** Play Mode probe + `ExportAiAssetReport.cs` + docs refresh → **HC-3 Final Gate**.

## 5. Bootstrap & Context Hygiene
- Run `scripts/unity/Checks/BootstrapAiSandbox.cs` once on new projects/scenes.
- Never `read_file` raw `asset-library-catalog.json` or `artifacts/ai-asset-report.json`; read `asset-library-summary.json` / `ai-asset-report.md` and query via `scripts/python/query_asset_catalog.py`.
- STOP at `HC-0` and confirm scope with the user via `ask_question` before executing Step 1.

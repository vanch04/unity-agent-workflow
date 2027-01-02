---
name: u3d-assembly-qa
description: Step 4 & Step 5 (HC-3) Data-Driven World Assembly, Deterministic Forest/Grass Scatter, Play Mode Verification, and Handoff skill for Unity 6 (plus opt-in Mobile Optimization Pass).
---

# World Assembly, Play Mode QA & Handoff (`u3d-assembly-qa`)

Executes **Step 4 (`step-04-world-assembly`)** and **Step 5 (`step-05-playmode-handoff`, `HC-3`)**. Keep all per-map placement data-driven in compact JSON specs driven by shared kit C# tools (never write 2,000-line hardcoded placement scripts).

## 1. Data-Driven World Assembly (`LevelAssemblyTools.cs`)
Assemble cleanly in four logical layers inside `<SceneName>.unity`:
1. **Terrain, Water & Cliffs:** Verify smooth water-bounded coastline (zero `GB_OuterSkirt_*` plastic slabs, wide calm outer water plane with no corner seams), dress multi-tier elevation drops with continuous instanced 3D rock cliff belts (`_UseWorldSpaceUV = 1`), and verify dry shoreline backing under every quay/dock.
2. **Hero & Modular Quarters:** Place approved Step 3 prefabs (and Type B read-only library prefabs) via `LevelAssemblyTools.cs` JSON placement specs with grounded `Slot_*` wrappers (`-0.35..-0.50 m` skirts on slopes, positive uniform scale + Y rotation, primitive BoxColliders).
3. **Lush Dual-Tier Forest & Contact Dressing (`FloraAndTerrainTools.cs`):**
   - Scatter **`>= 85%` Grove trees (`<= 120–240t`) + `<= 15%` Hero landmark trees** across island forest masks (`300–500+` trees comfortably inside `150k` mobile tris!).
   - Keep off-island/submerged slots retired (`terrainY < waterY + 0.8 m` -> do not place dry-land trees/boulders).
   - Bake terrain contact AO/grass using `DetailRenderMode.Grass` + `useInstancing = false` (mandatory for custom URP grass shaders).
4. **Lighting Sync:** Re-verify `LookdevPresetEngine` lock (no fog regressions, `Cascade 0 <= 45 m`, ACES active).

## 2. Hard 0-Token Technical Audits (All Must Pass `0` Errors)
1. `scripts/unity/Checks/VerifySceneGeometry.cs` (`RunJson`) -> `geo.json`: `passed: true`, `errorCount == 0`, `0` floating objects, `0` disconnected docks, `0` missing prefabs/pink shaders.
2. `scripts/unity/Checks/AuditMobileBudget.cs` (`RunFinalJson`) -> `budget.json`: `passed: true`, `0` errors (`<= 150k` Mobile / `<= 500k` PC, per-instance LOD0 <= cap, `<= 4` TerrainLayers, `>= 85%` Grove forest ratio).
3. `scripts/unity/Checks/SampleSceneProbe.cs` (`AuditLookdevJson`) -> `lookdev-integrity.json`: `passed: true`, `recalculatedNormalMapMeshes: []`, `cascade0RangeMeters <= 60`.
4. Capture full-res `1280×720` Unity shots (`unity-overview.png`, `unity-plaza-closeup.png`, `unity-hero-eyelevel.png`) and pass `qa-world` Blind QA.

## 3. Step 5 — Live Play Mode Probe & Clean Handoff (`HC-3`)
1. Check `unity command console status` (`consoleErrors == 0`, `compilationFailed == false`).
2. Enter Play Mode briefly (`unity command editor.playmode start`), run `SampleSceneProbe.cs` -> `playmode-snapshot.json`, then stop Play Mode (`unity command editor.playmode stop`).
3. Refresh `artifacts/ai-asset-report.{md,json}` (`ExportAiAssetReport.cs` — confirm `allOriginalsIntact == true`), `docs/PROJECT_WORKTREE.md` (`export_context_worktree.py`), `docs/SCENES_INDEX.json`, and `docs/scenes/<sceneId>/SCENE_CONTEXT.md`.
4. **PAUSE (`pauseAfter: true`) at `HC-3`** for Human sign-off. Only run an **Opt-In Mobile Optimization Pass** (`OPT_*` atlasing/welding) if the user explicitly requests it after approving the finished look.

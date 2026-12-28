# Project Context (Unity 6)

> Replace bracketed placeholders (`<...>`) when bootstrapping a specific Unity project from `unity-agent-workflow`.

## Goal and Current State

- **Project name:** `<ProjectName>`
- **Archetype:** `<Type A Greenfield Scratch | Type B Existing Library (Design-First Read-Only)>`
- **Target platforms:** `<Mobile (Android/iOS) | Desktop (Windows/macOS)>`
- **Unity version:** `<6000.x>` (read authoritative value from `ProjectSettings/ProjectVersion.txt`; avoid `6000.5.0`–`6000.5.2`)
- **Render pipeline:** `<Universal Render Pipeline (URP, Render Graph) | Built-in Render Pipeline (BIRP)>`
- **Multi-Scene Index:** `docs/SCENES_INDEX.json` (routes each map to its isolated `docs/scenes/<sceneId>/SCENE_CONTEXT.md` & `Assets/_AI_Generated/Maps/<sceneId>/` — never scan unrelated scenes!)

## Repository Layout and Module Ownership

| Area | Path | Ownership |
| --- | --- | --- |
| Multi-Scene Context Boxes | `docs/SCENES_INDEX.json`, `docs/scenes/<sceneId>/` | Per-scene `SCENE_CONTEXT.md` (`<= 4 KB`), `production-plan.md`, `studies/` (created via `BootstrapAiSandbox.InitSceneJson`) |
| Art Direction Lock | `docs/art-direction.md` | Single baked Phase 0 contract (`visualStyleMix` × `architecturalStyle` × `biome` + anchor swatches) |
| Data & Shared Catalogs | `Assets/_AI_Generated/Data/Catalogs/`, `Maps/<sceneId>/Data/` | `asset-library-summary.json` (`< 6 KB`), `asset-library-catalog.json` (query offline via `query_asset_catalog.py` — NEVER `read_file` raw), per-scene calibrations & placement JSON specs |
| Editor Builders (0 Reload) | `AgentBuilders/{blender,scenes/<sceneId>}/` *(outside `Assets/`)* | Thin Blender 5.2 asset scripts importing `<kit>/scripts/blender/u3d_blender_lib/` + compact Unity assembly scripts run via `unity command script run` |
| Shared Kit Tools & Checks | `<kit>/scripts/{python,blender,unity,orchestrator}/` | Out-of-Assets reusable CLI tools (`LevelAssemblyTools`, `FloraAndTerrainTools`, `QaCaptureAndInspectTools`, `AssetStudyTools`, `VerifySceneGeometry`, `AuditMobileBudget`, `ExportAiAssetReport`, `SampleSceneProbe`) — NEVER copy into project |
| Shared UPM Shaders & Core | `<kit>/packages/com.vanch.u3d-workflow.{core,urp,birp}` | `WorkflowMath`, `IRegionController`, and single-source URP/BIRP shaders (`TerrainAntiTile`, `TerrainGrassBlended`, `FoliageCutout`, `WeatheredArch`, `OrthoSafeMist`) |
| Regions | `Assets/_AI_Generated/Maps/<sceneId>/Scenes/` *(or `Assets/Scenes/Regions/`)* | Additive Region Scenes implementing `IRegionController` with local bounds, `LODGroup`, Occlusion Culling, and `Terrain.SetNeighbors` |
| Independent Studies | `Assets/Scenes/Studies/` *(or `Assets/_AI_Generated/Scenes/Studies/`)* | Isolated Stage 2 asset study scenes (`Study_<Asset>.unity`) with neutral `#808080` lighting & `PF_Ref_Human170` |
| Tests | `Assets/Tests/EditMode/`, `Assets/Tests/PlayMode/` | Fast deterministic unit tests and runtime Play Mode checks |

## Spatial, Coordinate, and Visual Contracts

- **Units & Axes:** `+Y` up, `XZ` ground plane, `1 unit = 1 metre`, Unity **Left-Handed** coordinate system. All 3D meshes are modeled in **Blender 5.2** and exported to Unity FBX (`axis_forward='-Z'`, `axis_up='Y'`, `FBX_SCALE_ALL`, pivot `Y = 0`, subterranean skirt `-0.35..-0.50 m`).
- **Region Contract (`IRegionController`):**
  - Every region exposes `RegionId`, `WorldBounds`, `LocalOrigin`, `IndependentSeed`, and explicit `OnRegionLoaded()` / `OnRegionUnloaded()` hooks.
  - No region shares a sequential RNG stream with another region; shared materials/textures live under `Assets/_AI_Generated/Shared/` and are never destroyed by region unload.
- **URP / BIRP Terrain & Grass Contract:** `<= 4` `TerrainLayer`s per tile (`drawInstanced = true`), custom URP Terrain Detail grass hard-locked to `DetailRenderMode.Grass` + `useInstancing = false` (boardwalk clearance `>= 0.55 m`, deck `>= 0.45 m`, `anchoredPct >= 85%`), and Ortho-safe depth shaders (`unity_OrthoParams.w` branch).

## Rendering Layers and Quality Tiers

Assign explicit **URP Rendering Layer Masks** (never name-regex scene traversals):

| Layer | Role | Consumers |
| --- | --- | --- |
| `Default` | Standard opaque & alpha-clipped world geometry | Main camera pass |
| `ReflectionCasters` | Architecture, props, and foliage reflected in water/puddles | Water / planar reflection pass |
| `WetGround` | Flagstones, dirt paths, and piers receiving dampness/specular modulation | Weathering & wet-ground shaders |
| `Foliage` | Trees, shrubs, and grass with `ShadowCaster`-synced wind | Global wind & mist parameters |

Quality tiers live in **Project Settings -> Quality** paired with URP Pipeline Assets (`URP-High`, `URP-Medium`, `URP-Low`) controlling shadow resolution (`4096` / `2048` / `1024`), MSAA, SSAO, and render scale atomically.

## Evidence, Blind QA & Baseline Rules

- Reference images & approved turnarounds live in git-tracked `artifacts/references/<sceneId>/`; asset study specs live in `docs/studies/` (see [STUDIES_TEMPLATE.md](STUDIES_TEMPLATE.md)).
- Approved visual baselines live in `artifacts/qa-baseline/` and are replaced only on explicit user approval with Unity version, Graphics API, and commit SHA noted.
- Dispatch runs, 0-token Pre-QA reports, and persistent 6-layer isolated `qa-sandbox/` directories live in `artifacts/dispatch/runs/<stepId>/attempt-XX/`; temporary test captures live in gitignored `artifacts/qa-runs/`.
- Quantitative verification thresholds are governed by [VERIFICATION_CONTRACTS.md](../VERIFICATION_CONTRACTS.md).

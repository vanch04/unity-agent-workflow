# Project context (Unity 6)

> Replace bracketed placeholders (`<...>`) when bootstrapping a specific Unity project from this workflow kit.

## Goal and current state

- **Project name:** `<ProjectName>` (e.g., Ba Lăng Huyện — Unity 6 Edition)
- **Target mode:** `<Interactive 3D Environment | Playable Game with Craft Floors>`
- **Target platforms:** `<Desktop (Windows/macOS) | Mobile (iOS/Android) | Web (WebGL/WebGPU)>`
- **Unity version:** `<6000.x>` (read authoritative value from `ProjectSettings/ProjectVersion.txt`; avoid `6000.5.0`–`6000.5.2` due to `com.unity.pipeline` incompatibility)
- **Render pipeline:** `<Universal Render Pipeline (URP, Render Graph) | Built-in Render Pipeline (BIRP)>`
- **Multi-Scene Index:** `docs/SCENES_INDEX.json` (routes each map to its isolated `docs/scenes/<sceneId>/SCENE_CONTEXT.md` & `Assets/_AI_Generated/Maps/<sceneId>/` — never scan unrelated scenes!)

## Repository layout and module ownership

| Area | Path | Ownership |
| --- | --- | --- |
| Multi-Scene Context Boxes | `docs/SCENES_INDEX.json`, `docs/scenes/<sceneId>/` | Per-scene `SCENE_CONTEXT.md` (`<= 4 KB`), `production-plan.md`, `studies/` (created via `BootstrapAiSandbox.InitSceneJson`) |
| Data & Shared Asset Catalogs | `Assets/_AI_Generated/Data/Catalogs/`, `Maps/<sceneId>/Data/` | `asset-library-summary.json` (`< 6 KB`), `asset-library-catalog.json` (query offline via `query_asset_catalog.py` — NEVER `read_file` raw!), per-scene calibrations & placement catalogs |
| Editor procedural builders | `AgentBuilders/{shared,scenes/<sceneId>}/` *(outside `Assets/`)* | Code-first Mesh/Prefab/Level builders executed via `unity command script run` (0 domain reload, GUID-stable `.asset` updates into `Assets/_AI_Generated/`) |
| Shared Kit Checks & Python tools | `<kit>/scripts/unity/Checks/`, `<kit>/scripts/python/` | Shared read-only checks (`BootstrapAiSandbox`, `AuditMobileBudget`, `IndexAssetLibrary`, `ExportAiAssetReport`, `SampleSceneProbe`) and 12 zero-dep Python tools (`query_asset_catalog.py`, etc.) — NEVER copy into project |
| Core runtime | `Assets/Scripts/Runtime/Core/` | `WorldClock`, `CoordBridge`, `IRegionController`, `RuntimeMetrics`, quality tier sync |
| Camera & input | `Assets/Scripts/Runtime/Interaction/` | Reference `OrthographicCamera`, preset system, portrait framing, optional Cinemachine/Input System gameplay mode |
| Rendering & weather | `Assets/Art/Shaders/`, `Assets/Scripts/Runtime/Rendering/` | URP Render Graph `ScriptableRendererFeature` (or BIRP Standard materials in Type B BIRP), Shader Graph weathering/wind/snow, Volume profiles |
| Regions | `Assets/Scenes/Regions/` *(or `Assets/_AI_Generated/Scenes/Regions/`)* | Additive Scenes (`Courtyard.unity`, `Village.unity`, etc.) with local origin, bounds, `LODGroup`, Occlusion Culling, NavMesh |
| Independent studies | `Assets/Scenes/Studies/` *(or `Assets/_AI_Generated/Scenes/Studies/`)* | Isolated architecture/character study scenes (`<Asset>_Study.unity`) with neutral `#808080` studio lighting & `PF_Ref_Human170` |
| Inhabitants & wildlife | `Assets/Scripts/Runtime/Life/` | Deterministic wildlife simulation (Jobs/Burst), NPC footing/IK/schedules, `ScriptableObject` anchor catalogs |
| HUD & UI | `Assets/UI/` | UI Toolkit (UXML + USS) collapsible controls, keyboard shortcuts, touch ergonomics |
| Tests | `Assets/Tests/EditMode/`, `Assets/Tests/PlayMode/` | Fast deterministic unit tests and runtime contact/collision/camera regression tests |

## Spatial, coordinate, and visual contracts

- **Units & axes:** Y up, XZ ground plane, `1 unit = 1 metre`, Unity **Left-Handed** coordinate system.
- **Right-Handed migration (`CoordBridge`):** When importing spatial tables or reference camera parameters from Right-Handed sources (e.g., Three.js / glTF), apply a single consistent conversion (`(x, y, z)_unity = (x, y, -z)_rh`, yaw sign inverted, winding order flipped when porting raw triangle buffers). Lock `CoordBridge` behavior with EditMode unit tests.
- **Reference camera contract:** Preserve the calibrated orthographic framing (`Home` preset) and pixel-to-world helper `At(u, v, y)` for courtyard/landmark comparisons. Portrait framing may use an explicit alternate preset without altering the desktop reference baseline.
- **Region contract (`IRegionController`):**
  - Every region exposes `RegionId`, `WorldBounds`, `LocalOrigin`, `IndependentSeed`, `CameraPresets`, and explicit `OnRegionLoaded()` / `OnRegionUnloaded()` hooks.
  - No region may share a sequential RNG stream with another region.
  - Shared materials, textures, and shader subgraphs live in a dedicated shared folder and are never destroyed by an individual region unload.

## Rendering layers and quality tiers

Instead of name-based traversal, assign explicit **URP Rendering Layer Masks**:

| Layer | Role | Consumers |
| --- | --- | --- |
| `Default` | Standard opaque & alpha-clipped world geometry | Main camera pass |
| `ReflectionCasters` | Architecture, props, foliage, NPCs reflected in puddles/water | Planar Reflection Render Graph pass (excludes ground/roads/puddles to avoid feedback) |
| `RainCatchment` | Static roofs, walls, ground surfaces blocking precipitation | Static Catchment Height Map bake |
| `WetGround` | Flagstones, dirt roads, piers receiving puddle/wetness shading | Wet ground shader & reflection sampling |
| `Foliage` | Trees, shrubs, grass with synchronized vertex wind + shadow pass | Wind global parameters, follow-cam sightline dither |

Quality tiers live in **Project Settings -> Quality** paired with 3 URP Pipeline Assets (`URP-High`, `URP-Medium`, `URP-Low`) controlling shadow resolution (`4096` / `2048` / `1024`), MSAA, SSAO, render scale, and a companion `QualityProfile` ScriptableObject read by weather/reflection/particle systems so every tier switch stays synchronized.

## Evidence and baseline rules

- Source design inputs live in `artifacts/references/`; individual asset study interpretations live in `docs/studies/` (see [STUDIES_TEMPLATE.md](STUDIES_TEMPLATE.md)).
- Approved visual baselines live in `artifacts/qa-baseline/` and are replaced only when intentionally updating the baseline with revision, platform, Unity version, Graphics API, and GPU noted.
- Repeatable test captures, contact sheets, and diff heatmaps write to gitignored `artifacts/qa-runs/<run-name>/` and can be reviewed interactively with [compare.html](compare.html) (copied into `artifacts/compare.html`).
- Quantitative verification thresholds (`RuntimeMetrics`, stateful invariants, simulation replay, grounding/IK tolerances) are governed by [VERIFICATION_CONTRACTS.md](../VERIFICATION_CONTRACTS.md). Passing a build or pixel-variance check proves rendering occurred; architectural and stylistic fidelity still require inspecting the rendered views against the 6-axis comparison criteria.

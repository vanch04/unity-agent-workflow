# Project context (Unity 6)

> Replace bracketed placeholders (`<...>`) when bootstrapping a specific Unity project from this workflow kit.

## Goal and current state

- **Project name:** `<ProjectName>` (e.g., Ba Lăng Huyện — Unity 6 Edition)
- **Target mode:** `<Interactive 3D Environment | Playable Game with Craft Floors>`
- **Target platforms:** `<Desktop (Windows/macOS) | Mobile (iOS/Android) | Web (WebGL/WebGPU)>`
- **Unity version:** `<6000.x>` (read authoritative value from `ProjectSettings/ProjectVersion.txt`; avoid `6000.5.0`–`6000.5.2` due to `com.unity.pipeline` incompatibility)
- **Render pipeline:** Universal Render Pipeline (URP) with **Render Graph API** enabled.

## Repository layout and module ownership

| Area | Path | Ownership |
| --- | --- | --- |
| Data catalogs | `Assets/_Project/Data/` | `ScriptableObject` / JSON catalogs (anchor coordinates, dimensions, NPC statures, weather & camera presets) — kept separate from geometry builders |
| Editor procedural builders | `AgentScripts/Builders/` | Code-first Mesh/Prefab generators executed via `unity command script run` (no domain reload, GUID-stable `.asset` updates, URP Lit materials) |
| World integrators | `AgentScripts/Integrators/` | Mount baked Prefabs (`includePresentation = false`) into Additive Scenes via `CoordBridge` & Placement Catalogs |
| QA probe & image scripts | `AgentScripts/Checks/`, `scripts/compare_captures.py`, `scripts/build_contact_sheet.py` | Read-only scene/grounding probes, stateful luma/delta assertions, and labeled contact-sheet / scale-lineup assembly |
| Core runtime | `Assets/_Project/Scripts/Runtime/Core/` | `WorldClock`, `CoordBridge`, `IRegionController`, `RuntimeMetrics`, quality tier sync |
| Camera & input | `Assets/_Project/Scripts/Runtime/Interaction/` | Reference `OrthographicCamera`, preset system, portrait framing, optional Cinemachine/Input System gameplay mode |
| Rendering & weather | `Assets/_Project/Shaders/`, `Assets/_Project/Scripts/Runtime/Rendering/` | URP Render Graph `ScriptableRendererFeature` (rain height catchment, planar reflections), Shader Graph weathering/wind/snow, Volume profiles |
| Regions | `Assets/_Project/Scenes/Regions/` | Additive Scenes (`Courtyard.unity`, `Village.unity`, `Coast.unity`, etc.) with local origin, bounds, `LODGroup`, Occlusion Culling, NavMesh |
| Independent studies | `Assets/_Project/Scenes/Studies/` | Isolated architecture/character study scenes (`HouseStudy.unity`, `NpcShowcase.unity`) with cutaway and neutral lighting |
| Inhabitants & wildlife | `Assets/_Project/Scripts/Runtime/Life/` | Deterministic wildlife simulation (Jobs/Burst), NPC footing/IK/schedules, `ScriptableObject` anchor catalogs |
| HUD & UI | `Assets/_Project/UI/` | UI Toolkit (UXML + USS) collapsible controls, keyboard shortcuts, touch ergonomics |
| Tests | `Assets/Tests/EditMode/`, `Assets/Tests/PlayMode/` | Fast deterministic unit tests and runtime contact/collision/camera regression tests |

## Spatial, coordinate, and visual contracts

- **Units & axes:** Y up, XZ ground plane, `1 unit = 1 metre`, Unity **Left-Handed** coordinate system.
- **Right-Handed migration (`CoordBridge`):** When importing spatial tables or reference camera parameters from Three.js (`jx3d`), apply a single consistent conversion (e.g., `(x, y, z)_unity = (x, y, -z)_three`, yaw sign inverted, winding order flipped when porting raw triangle buffers). Lock `CoordBridge` behavior with EditMode unit tests.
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
- Repeatable test captures, contact sheets, and diff heatmaps write to gitignored `artifacts/qa-runs/<run-name>/` and can be reviewed interactively with [artifacts/compare.html](../artifacts/compare.html).
- Quantitative verification thresholds (`RuntimeMetrics`, stateful invariants, simulation replay, grounding/IK tolerances) are governed by [VERIFICATION_CONTRACTS.md](VERIFICATION_CONTRACTS.md). Passing a build or pixel-variance check proves rendering occurred; architectural and stylistic fidelity still require inspecting the rendered views against the 6-axis comparison criteria.

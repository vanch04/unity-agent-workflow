# Unity 6 Scene / Game Project Workflow Rules (`unity-agent-workflow`)

This portable kit works against **any external Unity 6 project** (no need to nest projects inside the kit). Resolve kit paths (`docs/`, `skills/`, `lessons/`, `scripts/`) relative to this kit's install directory (`<kit>/`), and target the user's Unity project via `--project-path <project>`.

Before substantial changes, inspect the target project's `docs/PROJECT_CONTEXT.md`, `docs/PROJECT_WORKTREE.md` (generate via `<kit>/scripts/python/export_context_worktree.py --project <project>`), `docs/studies/art-direction.md`, and `artifacts/game-progress.md`. Consult `<kit>/skills/skill-router.json` first so you load **only** the 1–2 skills, 1 domain lesson file (`<kit>/lessons/`), and 1 matching architectural style guide (`<kit>/lessons/arch-styles/`) needed for the active step.

## 1. Non-Destructive Project & Folder Discipline (Mandatory)

Follow [PROJECT_STRUCTURE_RULES.md](../docs/PROJECT_STRUCTURE_RULES.md) on every target Unity project:

- **Outside `Assets/`:** Keep only project-specific `.agents/` (optional `skills.json` pipeline `exclude`), `AgentBuilders/` (out-of-Assets C# builders, 0 domain reload), `docs/` (`PROJECT_CONTEXT.md`, `PROJECT_WORKTREE.md`, `studies/`), and `artifacts/` (`references/`, `catalog/`, `qa-baseline/`, `qa-runs/`, `ai-asset-report.md`, `ai-asset-report.json`, `game-progress.md`, `compare.html`). **NEVER copy shared `<kit>/scripts/` into target projects** — invoke them directly from `<kit>/scripts/`.
- **Inside `Assets/` — Strict `Assets/_AI_Generated/` Isolation:**
  - **Type A (Greenfield URP Mobile):** Standard Unity folders (`Art/`, `Audio/`, `Data/{Layout,Contours}`, `Prefabs/`, `Scenes/{Regions,Studies,Legacy}`, `Scripts/`, `Settings/`) + isolated `Assets/_AI_Generated/`.
  - **Type B (Existing Library-First BIRP/URP):** Treat ALL original team folders (`Assets/ArtResources/`, `Assets/Prefabs/`, `Assets/Scenes/`, `Assets/Terrain_Data/`, `Assets/Editor/`) as **strictly READ-ONLY** — isolate 100% of AI data, scratch assets, copied/optimized assets, AI terrains, graybox materials, and AI scenes inside `Assets/_AI_Generated/{Data,Generated,Optimized,Terrain,Materials/Graybox,Scenes}/`.
  - **Copy-Before-Optimize & Mandatory AI Asset Report:** NEVER mutate original artist assets in place. Copy/clone into `Assets/_AI_Generated/Optimized/` first, record provenance in `ai-asset-manifest.json`, and run `<kit>/scripts/unity/Checks/ExportAiAssetReport.cs` after **every** change inside `Assets/_AI_Generated/` to refresh `artifacts/ai-asset-report.md` & `.json`.

## 2. Step-by-Step Execution & 4 Mandatory Human Checkpoints (`HC-0` → `HC-3`)

**NEVER** execute an entire map/scene (Layout + Terrain + 10+ Assets + Assembly) in one uninterrupted prompt:

1. **`HC-0` (Phase 0 — Analyze, Lock Art Direction, Plan & Ask BEFORE Building):** Detect Type A vs Type B and active pipeline (**URP** vs **BIRP**), invoke `u3d-art-direction` to lock the 2-axis **`visualStyleMix`** (`1 primary + 1–2 secondary infusions`, e.g. `wuxia_jx3d_signature`) × **`architecturalStyle`** into `<project>/docs/studies/art-direction.md`, write `<project>/docs/studies/<map>-production-plan.md`, propose stage order & decision branches, and **STOP for explicit user confirmation**.
2. **`HC-1` (After Stage 1 — Layout Graybox & Spatial Audit):** Ref Clarification (Template 1) → Math Calibration, Per-Tier `elevationTiers` & Pure-Image Terrain Mask (`rectify_ground_plane.py` + `rectified_to_terrain_mask.py`, zero legacy 2D Tilemaps, `"coordinateSpace": "world3d"`) → Spatial Constraint Solve & Common-Sense Plausibility Audits (`spatial_layout_solver.py` Gate 2.5) → 4-Layer Terrain (`Sculpt → Paint`) + Tri-View Overlay Gate (`OverviewIso` Macro/Micro 2× `overlay_compare.py` + True-3D `TopDown90` + rotated elevation-junction view) → **STOP for layout approval**.
3. **`HC-2` (Stage 2 — Per-Batch Asset Approval, Max 1–2 Assets/Batch & `NO SILENT DOWNGRADE`):**
   - **NEVER** silently skip `u3d-asset-generation`'s 8 steps (5-View `2A+2B` Turnaround & Plinth-Locked Pixel-Ruler → Crop Blueprint & Roof Topology Plan → `image_to_pbr.py --weathering` Carved PBR + 2.5D Contours → Part-by-Part Mesh at `50–85%` LOD0 budget with world-parallel UVs & gold/trim bevel rims → Tier A–D LODs → Nested Prefab → Isolated `1280×720` `16:9 RenderTexture` Study Scene + Plinth-Anchored 50/50 Sub-Band Overlay + Zoomed 4-Junction Self-Audit + `AuditMobileBudget`).
   - Produce **at most 1–2 Hero/Secondary assets per batch**, update `<map>-production-plan.md`, present Study proofs, and **STOP at `HC-2`**.
4. **`HC-3` (After Stage 3 — World Assembly):** Mount approved Prefabs (`0` post-gate layout drift), confirm lighting/closeups with the user, then run Stage 4 QA.

## 3. Architecture, Unity 6 CLI & Validation Discipline

- **Scale & Budget Contract:** `1 unit = 1 m`, `+Y` up, **Left-Handed**, `1.70 m` human reference, `-0.35..-0.50 m` terrain skirts, `256–512 px/m` texel density, fixed per-asset LOD0 budgets ([MOBILE_ASSET_STANDARDS.md](../docs/MOBILE_ASSET_STANDARDS.md)), pure primitive `BoxCollider`/`CapsuleCollider`, `<= 4` `TerrainLayer`s (`drawInstanced = true`).
- **Code-First at Editor Time, Native at Runtime:** Author project builders in `<project>/AgentBuilders/` and run via `unity command script run --project-path <project> --caller plugin --skill <skill>` (`0` domain reloads). Bake meshes GUID-safely in place (`existing.Clear()` + direct buffer assignment + `UploadMeshData(false)`). Never couple rendering to `GameObject.name` regexes; use Rendering Layer Masks, Shader Graph keywords, `WorldClock`, and `IRegionController`.
- **Editor Safety:** Check `unity status --format json` first (rule out Safe Mode). Never hand-edit `Packages/manifest.json` or `ProjectSettings/ProjectSettings.asset`, never move `Assets/` files outside Unity (preserve `.meta` via `AssetDatabase.MoveAsset`), and never run `console clear` (use `console status` cursor + `console get -- --since <cursor> --level error`).
- **Validation Before Handoff:**
  1. Zero compile/console errors (`console status`), EditMode/PlayMode tests green.
  2. `<kit>/scripts/unity/Checks/AuditMobileBudget.cs` PASS (`0` errors/warnings) + `<kit>/scripts/unity/Checks/ExportAiAssetReport.cs` PASS (`allOriginalsIntact: true`).
  3. Play Mode visual loop (`auto_tick` → `run_in_background` → `playmode start` → `job wait` on `Time.frameCount` → capture into gitignored `artifacts/qa-runs/` → `SampleSceneProbe.cs` → revert flags & stop Play Mode) verified with `compare_captures.py` & `build_contact_sheet.py`.
  4. Refresh `<project>/docs/PROJECT_WORKTREE.md` via `python -B <kit>/scripts/python/export_context_worktree.py --project <project>` and update `<project>/artifacts/game-progress.md`.
- **Human Gates:** Always ask explicit approval before installing Unity Editors, signing in/activating licenses, accepting Unity Terms, pushing public branches, or publishing builds. Never commit secrets, `Library/`, `Temp/`, `obj/`, `Build/`, or `artifacts/qa-runs/`.

## 4. Three-Tier Knowledge Routing & Context Hygiene (`skills/skill-router.json`)

- **Tier 1 (6 Core Orchestrators) & Tier 2 (14 Specialized Skills):** All 20 skills live flat under `<kit>/skills/u3d-*/SKILL.md` (`<= 6 KB` each) for native Plugin & `.agents/skills.json` auto-discovery, logically routed by `<kit>/skills/skill-router.json` (`<= 11.4 KB`) across 3 orthogonal axes: **Archetype** (`Scratch` vs `Library`) × **Render Pipeline** (`u3d-urp-rendering` vs `u3d-birp-rendering`) × **Target Platform** (`u3d-mobile-optimization` vs PC).
- **Tier 3 (Lessons, Architectural Styles & Visual Art Styles):** `<kit>/lessons/` (`<= 12 KB`/file) — load only the mapped domain lesson file and the single active `lessons/arch-styles/<arch>.md`; resolve `lessons/art-styles/*.md` **once** at `HC-0` into `<project>/docs/studies/art-direction.md` so Stages 1–4 read only that single 2 KB contract!
- **Checkpoint Context Flush & Media/Doc Economy:** After `HC-1` and every `1–2` `HC-2` batches (once `<map>-production-plan.md`, `PROJECT_WORKTREE.md`, and `game-progress.md` are saved), recommend `/compact` or a fresh session so accumulated QA/turnaround PNGs never cause context decay. Read overview/audit PNGs at `medium` resolution (reserve `high` for zoomed 4-junction/pixel-ruler audits), slice large reference docs (`> 15 KB`, e.g., `docs/AI_REF_PROMPT_TEMPLATES.md` & `docs/REF_TO_LEVEL_PIPELINE.md`) by line range via their Quick Slice Index, and **NEVER `read_file` full `asset-library-catalog.json` or `artifacts/ai-asset-report.json`** — read `asset-library-summary.json` (`< 3 KB`) / compact `ai-asset-report.md` and query Top-K candidates offline via `<kit>/scripts/python/query_asset_catalog.py`.
- Validate any edit to the kit with `python -B <kit>/scripts/python/validate_pack.py --self-test`. Delegate core Unity engine APIs to `using-unity`.

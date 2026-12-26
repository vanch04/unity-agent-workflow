---
name: u3d-asset-library-ops
description: "Operate on existing Unity asset libraries (BIRP or URP) in Design-First Read-Only Mode: incremental Hash128 indexing (IndexAssetLibrary.cs -> asset-library-summary.json), offline Top-K query (query_asset_catalog.py), 4-angle orientation & Asset Match Gate, Direct Read-Only Source Placement via LevelAssemblyTools.cs (optimization/copy-optimize DISABLED by default until Level Design is approved), and ExportAiAssetReport.cs."
---

# Unity Asset Library Operations (Design-First Direct Source Placement)

Use this skill whenever a Unity project already contains an artist-authored asset library (`Assets/ArtResources/`, `Assets/Art/`, `Assets/Prefabs/`) — whether **BIRP** or **URP**.

Read [copy-optimize and report contract](references/copy-optimize-and-report-contract.md), [project structure rules](../../docs/PROJECT_STRUCTURE_RULES.md), and [unity-cli-and-ops-lessons.md](../../lessons/unity-cli-and-ops-lessons.md) (`L-CLI-02`, `L-CLI-03`, `L-CLI-05`).

## 3 Non-Negotiable Rules (Design-First Mode)

1. **Agent NEVER Modifies Original Artist Assets (Humans Exempt):**
   - Treat source library folders (`Assets/ArtResources/`, `Assets/Art/`, `Assets/Prefabs/`, `Assets/Terrain_Data/`) as **100% read-only for the AI agent** — never edit, rename, move, swap shaders, or change import settings on originals. *(Manual human edits by the user are intentional and never reverted.)*
2. **OPTIMIZATION / COPY-OPTIMIZE DISABLED BY DEFAULT (`DESIGN-FIRST`):**
   - **DO NOT** run `Optimize*Library.cs`, clone materials/textures, weld LODs, decimate meshes, or create `OPT_*` prefabs during Level Design (`Stage 1–3`)!
   - Place original source FBX/Prefabs **directly read-only** into the scene via `<kit>/scripts/unity/Tools/LevelAssemblyTools.cs` (`PlaceDirectSlotsJson` / `BuildWallAndFenceChainsJson`), which wraps each source prefab in a lightweight grounded `Slot_<Id>` GameObject preserving native Z-up `localRotation` and offsetting `-pivotMinY` (**zero copies, zero source edits, live artist link**).
   - Only create **new assets** when a required landmark is genuinely missing (`GAP` → `u3d-asset-generation` into `Assets/_AI_Generated/Maps/<sceneId>/UniqueAssets/` or `Shared/Generated/`).
   - **Deferred Opt-In Only:** Copy-Before-Optimize (`Assets/_AI_Generated/Shared/Optimized/`) stays **disabled** until the user approves the final Level Design look and explicitly requests an Optimization Pass!
3. **Hard Token-Safe Rule (`NEVER read_file` Full Catalog/Report JSON):**
   - **NEVER `read_file` full `asset-library-catalog.json` or `artifacts/ai-asset-report.json`** (400 KB–4 MB = 100K–1M+ tokens!). Read `asset-library-summary.json` (`< 6 KB`), filter Top-K offline via `<kit>/scripts/python/query_asset_catalog.py` (`~400 tokens`), then inspect 1 contact sheet (`RenderSpecificPathsJson`).

## 4-Phase Design-First Library Workflow

1. **Phase L1 — Incremental Indexing (`IndexAssetLibrary.cs`):** Run `IndexAssetLibrary.IndexToJson` via `unity command script run` (0 domain reloads; caches by `GUID` + `Hash128`, preserves Z-up `localRotation`, emits `asset-library-summary.json` + `asset-library-catalog.json`).
2. **Phase L2 — Offline Query & Strict Asset Match Gate (No Ugly Kitbashing!):**
   - Filter Top-12..16 candidates via `query_asset_catalog.py --category <cat> --target-size WxDxH --top 15` (`--format paths` → `IndexAssetLibrary.RenderSpecificPathsJson` for 1 visual sheet with `1.70 m` scale posts).
   - **3-Tier Asset Sourcing Decision Tree (MANDATORY Priority Order):**
     - **Tier 1 — Direct Use Existing Library Asset (Priority #1):** Inspect ALL matching `ArtResources` prefabs, 3D flora/grass meshes, and textures FIRST; map directly read-only in `slots.json` / `walls-fences.json` / Terrain Details whenever silhouette & quality match (`>= 60%`).
     - **Tier 2 — Style-Guided Upgrade / Re-Gen From Existing Reference (Fallback #1):** If a category exists in the library (e.g., low-quality strip grass `Grass_01..03.png`) but quality or style is insufficient, **inspect & attach the existing asset + authentic `ArtResources` Style Anchor textures** so the regenerated replacement inside `Assets/_AI_Generated/` matches the project's exact style & color DNA (never modify the original!).
     - **Tier 3 — Full Scratch Generation (Last Resort ONLY):** **DO NOT force ugly kitbashing** when the library genuinely has ZERO match (e.g., unique dock or gnarled hero tree). Flag explicitly as **`GAP`** at `HC-2` and generate 1 clean style-locked asset via [u3d-asset-generation](../u3d-asset-generation/SKILL.md).
3. **Phase L3 — 4-Angle Orientation Lock (`L-LAY-07`) & Direct Assembly:** For every asymmetric building, corner wall, gate, and dock, render `0°/90°/180°/270°` under the map camera via `<kit>/scripts/unity/Tools/AssetStudyTools.cs` (`RenderTurntableJson`) before locking `yawDeg` in `slots.json` / `walls-fences.json`, then run `<kit>/scripts/unity/Tools/LevelAssemblyTools.cs` (zero 2,000-line per-map C#!).
4. **Phase L4 — Pre-HC Self-QA & Report:** Run `<kit>/scripts/unity/Checks/VerifySceneGeometry.cs` (`0` errors) + `<kit>/scripts/unity/Checks/ExportAiAssetReport.cs` (only for new files under `Assets/_AI_Generated/`).

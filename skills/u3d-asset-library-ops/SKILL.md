---
name: u3d-asset-library-ops
description: "Operate on existing Unity asset libraries (BIRP or URP) in Design-First Read-Only Mode: incremental Hash128 indexing (IndexAssetLibrary.cs -> asset-library-summary.json), offline Top-K query (query_asset_catalog.py), 4-angle orientation & Asset Match Gate, Direct Read-Only Source Placement via LevelAssemblyTools.cs (optimization/copy-optimize DISABLED by default until Level Design is approved), and ExportAiAssetReport.cs."
---

# Unity Asset Library Operations (Design-First Direct Placement)

Operate on existing artist asset libraries (`Assets/ArtResources/`, `Assets/Art/`, `Assets/Prefabs/`) in **Design-First Read-Only Mode** (URP or BIRP). See [rules/AGENTS.md](../../rules/AGENTS.md) for Read-Only & Optimization-Deferred rules, [copy-optimize & report contract](references/copy-optimize-and-report-contract.md) (used only during an explicit Optimization Pass), and [unity-cli-and-ops-lessons.md](../../lessons/unity-cli-and-ops-lessons.md) (`L-CLI-02`, `L-CLI-03`).

## 4-Phase Library Workflow

1. **L1 — Incremental Index (`IndexAssetLibrary.cs`):**
   - Run `IndexAssetLibrary.IndexToJson` (`0` domain reloads, `GUID` + `Hash128` cache, preserves native Z-up `localRotation`) → emits `asset-library-summary.json` (`< 6 KB`) + `asset-library-catalog.json`.
   - Read only `asset-library-summary.json`; never `read_file` full `asset-library-catalog.json` or `artifacts/ai-asset-report.json`.
2. **L2 — Offline Query & 3-Tier Sourcing Decision Tree:**
   - Filter Top-12..16 candidates offline via `<kit>/scripts/python/query_asset_catalog.py --category <cat> --target-size WxDxH --top 15` (`--format paths` → `IndexAssetLibrary.RenderSpecificPathsJson` for 1 visual sheet with `1.70 m` scale posts).
   - **Priority Order:**
     - **Tier 1 (Direct Existing — Primary):** Whenever silhouette & quality match (`>= 60%`), map original source paths directly read-only in `slots.json` / `walls-fences.json` / Terrain Details — no `OPT_*` cloning or material optimization during Level Design!
     - **Tier 2 (Reference-Guided Upgrade):** If a category exists in the library with poor quality/style, attach that existing asset + project Style Anchor textures from `docs/art-direction.md` and generate a style-locked replacement inside `Assets/_AI_Generated/` (originals stay untouched).
     - **Tier 3 (Full Scratch Gap):** Avoid forced kitbashing when zero match exists. Flag as `GAP` at `HC-2` and delegate to [u3d-asset-generation](../u3d-asset-generation/SKILL.md).
3. **L3 — 4-Angle Orientation Lock (`L-LAY-07`) & Direct Assembly:**
   - For asymmetric buildings, corner walls, gates, and docks, run `<kit>/scripts/unity/Tools/AssetStudyTools.cs` (`RenderTurntableJson` at `0°/90°/180°/270°` under the map camera) before locking `yawDeg` in JSON specs.
   - Assemble directly read-only via `<kit>/scripts/unity/Tools/LevelAssemblyTools.cs` (`PlaceDirectSlotsJson` / `BuildWallAndFenceChainsJson`).
4. **L4 — Self-QA & AI Report:**
   - Run `VerifySceneGeometry.cs` (`0` errors) and `ExportAiAssetReport.cs` (`allOriginalsIntact: true`) for files under `Assets/_AI_Generated/`.

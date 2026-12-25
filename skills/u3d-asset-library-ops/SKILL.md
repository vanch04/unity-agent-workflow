---
name: u3d-asset-library-ops
description: "Operate on existing Unity asset libraries (BIRP or URP) non-destructively: index FBX/Prefab/TerrainLayer catalogs with true post-scale bounds and thumbnails, enforce strict Copy-Before-Optimize inside Assets/_AI_Generated/Optimized/ (never mutating original artist assets), and emit a mandatory unified AI Asset Report (artifacts/ai-asset-report.md & .json) on every change."
---

# Unity Asset Library Operations (Non-Destructive Copy-Optimize & AI Asset Report)

Use this skill whenever a Unity project already contains an artist-authored asset library (such as `Assets/ArtResources/`, `Assets/Art/`, or third-party packs) — whether **Built-in Render Pipeline (BIRP)** or **URP**.

Read [copy-optimize and report contract](references/copy-optimize-and-report-contract.md), [project structure rules](../../docs/PROJECT_STRUCTURE_RULES.md), and [mobile asset standards](../../docs/MOBILE_ASSET_STANDARDS.md) before touching any asset or building library-driven levels.

## 3 Non-Negotiable Rules

1. **NEVER Modify Original Artist Assets (Zero Mutation):** Treat original folders (`Assets/ArtResources/`, `Assets/Art/`, `Assets/Prefabs/`, `Assets/Terrain_Data/`) as **strictly read-only** — never edit, rename, move, swap shaders, add colliders, or alter `globalScale`/import settings on originals.
2. **Strict Copy-Before-Optimize (`Assets/_AI_Generated/Optimized/`):** Before any optimization or adaptation (bottom-center `Y = 0` Prefab wrapper, `LODGroup`, primitive `BoxCollider`/`CapsuleCollider`, `GPU Instancing` material clone, resized/ASTC texture copy, cloned `TerrainData`/`TerrainLayer`, or BIRP↔URP shader swap), **copy/clone into `Assets/_AI_Generated/Optimized/` first** with clean deterministic names (avoid `" 1."` duplicates).
3. **Mandatory Unified AI Asset Report (`ExportAiAssetReport.cs`):** After EVERY add/copy/optimize/move/delete inside `Assets/_AI_Generated/`, run `<kit>/scripts/unity/Checks/ExportAiAssetReport.cs` to refresh compact `artifacts/ai-asset-report.md` (`<= 8 KB`) and machine DB `artifacts/ai-asset-report.json`.

## 4-Phase Library-First Workflow (Token-Safe Anti-Overflow)

> **Hard Context Rule:** **NEVER `read_file` full `asset-library-catalog.json` or `artifacts/ai-asset-report.json`** (400 KB–4 MB = 100K–1M+ tokens!). Read `asset-library-summary.json` (`< 6 KB`), filter Top-K candidates offline via `<kit>/scripts/python/query_asset_catalog.py` (`~400 tokens`), then visually confirm 1 contact sheet via `RenderSpecificPathsJson`.

1. **Phase O1 — Incremental Indexing (`IndexAssetLibrary.cs`):** Run `IndexAssetLibrary.IndexToJson` via `unity command script run` (0 domain reloads). Caches by `GUID` + `AssetDatabase.GetAssetDependencyHash` (skips unchanged assets, preserves `semanticRole`/`semanticTags`, unloads unused assets every 100 fresh items) and emits `asset-library-summary.json` + `asset-library-catalog.json`. Query candidates offline via `query_asset_catalog.py --category Architecture --target-size WxDxH --top 15` (`--format paths` feeds `RenderSpecificPathsJson` for 1 contact sheet with `1.70 m` scale posts).
2. **Phase O2 — Gap Audit (Reuse vs. Copy-Optimize vs. Generate):** Match landmarks/props/foliage via `query_asset_catalog.py`:
   - **Direct Reuse:** Clean & pipeline-compatible → reference read-only or wrap as lightweight Prefab Variant in `Assets/_AI_Generated/Optimized/Prefabs/`.
   - **Copy-Optimize:** Needs pivot/collider/LOD/instancing/shader fix → clone into `Assets/_AI_Generated/Optimized/` and log provenance in `Assets/_AI_Generated/Data/Catalogs/ai-asset-manifest.json`.
   - **Gap Asset:** Missing from library → delegate to [u3d-asset-generation](../u3d-asset-generation/SKILL.md) under `Assets/_AI_Generated/Generated/`.
3. **Phase O3 — Non-Destructive Execution:** Run out-of-Assets builders (`AgentBuilders/`) to write clones into `Assets/_AI_Generated/Optimized/` + update `ai-asset-manifest.json`; verify via `git status` that zero original artist files changed.
4. **Phase O4 — Report & Budget Audit:** Run `<kit>/scripts/unity/Checks/ExportAiAssetReport.cs` (`RunJson`) and pipeline-aware `<kit>/scripts/unity/Checks/AuditMobileBudget.cs` (`0` errors).

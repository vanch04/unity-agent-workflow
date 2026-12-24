---
name: u3d-asset-library-ops
description: "Operate on existing Unity asset libraries (BIRP or URP) non-destructively: index FBX/Prefab/TerrainLayer catalogs with true post-scale bounds and thumbnails, enforce strict Copy-Before-Optimize inside Assets/_AI_Generated/Optimized/ (never mutating original artist assets), and emit a mandatory unified AI Asset Report (artifacts/ai-asset-report.md & .json) on every change."
---

# Unity Asset Library Operations (Non-Destructive Copy-Optimize & AI Asset Report)

Use this skill whenever a Unity project already contains an artist-authored asset library (such as `Assets/ArtResources/`, `Assets/Art/`, or third-party packs) — whether **Built-in Render Pipeline (BIRP)** or **URP**.

Read [copy-optimize and report contract](references/copy-optimize-and-report-contract.md), [project structure rules](../../docs/PROJECT_STRUCTURE_RULES.md), and [mobile asset standards](../../docs/MOBILE_ASSET_STANDARDS.md) before touching any asset or building library-driven levels.

## 3 Non-Negotiable Rules

1. **NEVER Modify Original Artist Assets (Zero Mutation Guardrail):**
   - Treat original folders (`Assets/ArtResources/`, `Assets/Art/`, `Assets/Prefabs/`, `Assets/Terrain_Data/`, etc.) as **strictly read-only**.
   - NEVER edit, rename, move, reimport-overwrite, add colliders to, swap shaders on, or alter `globalScale`/texture import settings on original artist files.
2. **Strict Copy-Before-Optimize (`Assets/_AI_Generated/Optimized/`):**
   - Whenever an existing asset needs optimization or adaptation (wrapping a raw `.fbx` into a grounded Prefab with bottom-center pivot `Y = 0`, adding a `LODGroup`, replacing heavy `MeshCollider`s with primitive `BoxCollider`/`CapsuleCollider`, enabling `GPU Instancing` on cloned materials, resizing/ASTC-compressing copied textures, cloning `TerrainData`/`TerrainLayer`s, or adapting BIRP↔URP shaders), **ALWAYS copy/clone the asset into `Assets/_AI_Generated/Optimized/{Prefabs,Materials,Textures,Meshes}/` (or `Assets/_AI_Generated/Terrain/`) FIRST**, and apply edits strictly to the AI copy.
   - Avoid `" 1."` duplicate filenames (some projects run `OverwriteImporter` dialogs on `" 1."` paths); always write clean deterministic paths inside `Assets/_AI_Generated/`.
3. **Mandatory Unified AI Asset Report on Every Change (`ExportAiAssetReport.cs`):**
   - Every time ANY file inside `Assets/_AI_Generated/` is added, copied, optimized, generated from scratch, moved, or deleted (whether by `u3d-asset-library-ops`, `u3d-asset-generation`, or `u3d-level-layout`), run `<kit>/scripts/unity/Checks/ExportAiAssetReport.cs` to update:
     - `artifacts/ai-asset-report.json` (machine-readable inventory + provenance + change delta)
     - `artifacts/ai-asset-report.md` (human-readable report listing KPIs, latest delta, Original→Optimized before/after metrics, intact-original check, and full `Assets/_AI_Generated/` ledger).

## 4-Phase Library-First Workflow

1. **Phase O1 — Non-Destructive Library Indexing (`IndexAssetLibrary.cs`):**
   - Run `<kit>/scripts/unity/Checks/IndexAssetLibrary.cs` via `unity command script run` (0 domain reloads) on the target library roots.
   - Outputs `Assets/_AI_Generated/Data/Catalogs/asset-library-catalog.json` (or `Assets/Data/Catalogs/` in greenfield projects) containing every FBX/Prefab's real post-`globalScale` world bounds (`width`, `depth`, `height`, `pivotMinY`), triangle count, submesh/material count, shaders, GPU Instancing state, LOD count, collider types, and semantic tags — plus optional offscreen thumbnail contact sheets under `artifacts/catalog/` so AI selects assets visually instead of guessing numeric IDs.
2. **Phase O2 — Gap Audit (Reuse vs. Copy-Optimize vs. Generate-From-Scratch):**
   - Match required level landmarks, walls, ground tiles, props, and foliage against `asset-library-catalog.json`:
     - **Direct Reuse:** Original asset is already clean, properly scaled, and pipeline-compatible → reference directly in read-only mode or wrap as a lightweight Prefab Variant in `Assets/_AI_Generated/Optimized/Prefabs/`.
     - **Copy-Optimize:** Original asset needs grounded pivot wrapper, primitive colliders, `LODGroup`, GPU-instanced cloned material, ASTC texture copy, or BIRP↔URP material adaptation → clone into `Assets/_AI_Generated/Optimized/` and log provenance (`sourceAssetPath`, `changesApplied`, `beforeMetrics`) in `Assets/_AI_Generated/Data/Catalogs/ai-asset-manifest.json`.
     - **Gap Asset (Missing from Library):** Delegate to [u3d-asset-generation](../u3d-asset-generation/SKILL.md) to generate cleanly inside `Assets/_AI_Generated/Generated/` and log `originType = "GeneratedFromScratch"` in `ai-asset-manifest.json`.
3. **Phase O3 — Non-Destructive Optimization Execution:**
   - Run project-specific out-of-Assets builders (`AgentBuilders/`) to generate cloned materials/prefabs/LODs/colliders inside `Assets/_AI_Generated/Optimized/` and update `ai-asset-manifest.json`.
   - Verify via `git status` (or file timestamps/hashes) that **zero** files inside original artist folders were modified.
4. **Phase O4 — Mandatory Unified AI Asset Report & Audit:**
   - Run `<kit>/scripts/unity/Checks/ExportAiAssetReport.cs` (`ExportAiAssetReport.RunJson`) to regenerate `artifacts/ai-asset-report.json` and `artifacts/ai-asset-report.md`.
   - Run pipeline-aware `<kit>/scripts/unity/Checks/AuditMobileBudget.cs` on the target scene to confirm zero shader/collider/terrain errors.

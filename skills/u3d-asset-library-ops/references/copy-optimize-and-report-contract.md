# Library Placement, Deferred Copy-Optimize & Unified AI Asset Report Contract

> **DESIGN-FIRST POLICY (ACTIVE DEFAULT):** During Level Design (`Stage 1–3`), **DO NOT run Copy-Before-Optimize (`Assets/_AI_Generated/Shared/Optimized/`)**! Place original source FBX/Prefabs **directly read-only** via `<kit>/scripts/unity/Tools/LevelAssemblyTools.cs` (`PlaceDirectSlotsJson` / `BuildWallAndFenceChainsJson`). Only create new assets for approved missing **Gap Assets** (`Maps/<sceneId>/UniqueAssets/` or `Shared/Generated/`). The Copy-Before-Optimize section below is **OPT-IN ONLY** when the user explicitly requests an Optimization Pass after Level Design is finalized!

## 1. Unified `Assets/_AI_Generated/` Taxonomy (Both Project Archetypes)

To support both **Type A (Greenfield Scratch URP)** and **Type B (Existing Library-First BIRP/URP)** projects cleanly without polluting production folders:

```text
Assets/_AI_Generated/
├── Data/
│   ├── Catalogs/
│   │   ├── asset-library-summary.json   # Compact AI-readable summary (< 3 KB: category x region stats & query hint)
│   │   ├── asset-library-catalog.json   # Full read-only DB (GUID + Hash128 cached; NEVER read_file raw — query offline!)
│   │   └── ai-asset-manifest.json       # Provenance manifest written by AI builders/optimizers
│   ├── Layout/                          # Map calibrations, ground anchors, tilemap masks, placement catalogs
│   └── Contours/                        # 2.5D silhouette contour JSONs (when generating ornaments from scratch)
├── Generated/                           # 100% AI-authored from scratch (u3d-asset-generation)
│   ├── Meshes/
│   ├── Textures/
│   ├── Materials/
│   └── Prefabs/
├── Optimized/                           # Cloned & optimized copies of original artist assets (u3d-asset-library-ops)
│   ├── Meshes/                          # Optional decimated LOD meshes
│   ├── Textures/                        # Optional resized / ASTC copied textures
│   ├── Materials/                       # Cloned materials (GPU Instancing ON, BIRP/URP adapted)
│   └── Prefabs/                         # Grounded Prefab wrappers (Y=0 pivot, Box/CapsuleCollider, LODGroup)
├── Terrain/                             # AI-authored / cloned TerrainData & TerrainLayers per map
├── Materials/
│   └── Graybox/                         # Isolated graybox verification materials
└── Scenes/                              # AI-authored Level Design, Graybox Gate, and Study scenes (for existing repos)
    ├── Regions/
    ├── Studies/
    └── Legacy/
```

> **Greenfield compatibility note:** In greenfield projects (e.g. `samples/jx3d-urp-sample`) where `Assets/Data/`, `Assets/Scenes/`, and `Assets/_AI_Generated/{Meshes,Textures,Materials,Prefabs,Terrain}/` are already established, `ExportAiAssetReport.cs` automatically classifies assets in both the flat and `Generated/`/`Optimized/` subtrees without requiring forced migration of existing greenfield assets.

## 2. Provenance Manifest Schema (`ai-asset-manifest.json`)

Every builder or optimizer that writes to `Assets/_AI_Generated/` MUST append/update an entry in `Assets/_AI_Generated/Data/Catalogs/ai-asset-manifest.json`:

```json
{
  "schemaVersion": 1,
  "projectName": "jx3d-birp-sample",
  "renderPipeline": "BIRP",
  "updatedUtc": "2026-12-23T04:00:00Z",
  "entries": [
    {
      "aiAssetPath": "Assets/_AI_Generated/Optimized/Prefabs/Buildings/OPT_AR_House_laman_92638667.prefab",
      "category": "Prefab",
      "originType": "ClonedOptimized",
      "sourceAssetPath": "Assets/ArtResources/Environment/SM/1_Architecture/LamAn/92638667/AR_House_laman_92638667.fbx",
      "mapScope": "BaLangHuyen",
      "changesApplied": [
        "Wrapped raw FBX into bottom-center Y=0 Prefab",
        "Cloned materials into Optimized/Materials with enableInstancing=true",
        "Added primitive BoxCollider proxy (removed heavy MeshCollider)",
        "Added 2-tier LODGroup culling at 2% screen height"
      ],
      "beforeTriangles": 2480,
      "beforeLodCount": 0,
      "beforeInstancingEnabled": false,
      "beforeHasMeshCollider": true,
      "notes": "Original FBX and materials left 100% untouched."
    }
  ]
}
```

Allowed `originType` values:
- `GeneratedFromScratch` — Created purely by AI (`u3d-asset-generation` or procedural builder).
- `ClonedOptimized` — Copied from an original library asset and optimized (pivot, Prefab wrap, LOD, primitive collider, GPU instancing, texture compression).
- `ClonedAdapted` — Copied from an original asset and adapted for pipeline/biome (e.g. BIRP↔URP shader swap, tint, TerrainData copy).
- `OrganizedLegacyAI` — Pre-existing AI test asset relocated GUID-safely into `Assets/_AI_Generated/`.
- `LayoutArtifact` — Calibration JSON, placement catalog, graybox material, terrain data, or AI-assembled scene.

## 3. Mandatory Unified AI Asset Report (`artifacts/ai-asset-report.md` & `.json`)

Run after **EVERY** create/copy/optimize/reorganize operation inside `Assets/_AI_Generated/`:

```bash
unity command script run --project-path <project> --caller plugin --skill u3d-asset-library-ops -- \
  --file "<kit>/scripts/unity/Checks/ExportAiAssetReport.cs" --entry ExportAiAssetReport.RunJson
```

The report MUST record:
1. **Run Metadata:** UTC timestamp, active Render Pipeline (`BIRP` vs `URP`), Unity version, total AI asset count by category (`Prefab`, `Mesh`, `Material`, `Texture`, `TerrainData`, `TerrainLayer`, `Scene`, `Data`).
2. **Original-Safety Verification:** Confirms every `sourceAssetPath` referenced by `ClonedOptimized` / `ClonedAdapted` entries still exists outside `Assets/_AI_Generated/` and flags any unexpected missing source.
3. **Change Delta vs. Previous Report:** Exact lists of **Added**, **Modified**, and **Removed** AI assets since the previous run.
4. **Before vs. After Optimization Table:** Original asset path → AI optimized path, triangle counts, LOD tiers added, colliders simplified, GPU Instancing enabled, shader/pipeline status, and active scene reference counts.
5. **Token-Safe Compact View + Full Machine Ledger:** `artifacts/ai-asset-report.md` stays compact (`<= 8 KB` — KPIs, subtree rollup, latest delta, Copy-Before-Optimize ledger, key Scenes/Terrains & Top 25 Prefabs), while `artifacts/ai-asset-report.json` stores the full inventory queried offline via `python -B <kit>/scripts/python/query_asset_catalog.py artifacts/ai-asset-report.json --mode report --top 20`.

## 4. Token-Safe Library Query Workflow (`query_asset_catalog.py`)

Never load full `asset-library-catalog.json` or `artifacts/ai-asset-report.json` into LLM context:

```bash
# 1. Read <project>/Assets/_AI_Generated/Data/Catalogs/asset-library-summary.json (< 3 KB) first.
# 2. Filter Top-12..16 candidates offline (rotation-aware WxDxH matching):
python -B <kit>/scripts/python/query_asset_catalog.py <catalog.json> \
  --category Architecture --region BaLangHuyen,Shared --target-size 10x8x6 --max-tris 6500 --top 12

# 3. Export CSV paths for 1 visual contact sheet (with 1.70m scale posts):
python -B <kit>/scripts/python/query_asset_catalog.py <catalog.json> \
  --category Architecture --target-size 10x8x6 --top 12 --format paths
```

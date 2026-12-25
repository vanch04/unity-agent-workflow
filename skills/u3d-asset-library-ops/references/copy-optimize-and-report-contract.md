# Copy-Before-Optimize & Unified AI Asset Report Contract

## 1. Unified `Assets/_AI_Generated/` Taxonomy (Both Project Archetypes)

To support both **Type A (Greenfield Scratch URP)** and **Type B (Existing Library-First BIRP/URP)** projects cleanly without polluting production folders:

```text
Assets/_AI_Generated/
├── Data/
│   ├── Catalogs/
│   │   ├── asset-library-catalog.json   # Read-only index of original artist library (bounds, tris, LODs, shaders)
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
5. **Full Inventory Ledger:** Complete categorized list of everything under `Assets/_AI_Generated/`.

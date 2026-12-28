# External Asset Integration (Blender FBX / glTF / GLB)

Use this guide when importing Blender-authored 3D models or approved external library meshes into Unity 6.

## Pre-Import Audit

1. Confirm asset source, license, and read-only ownership before placing files in `Assets/_AI_Generated/`.
2. Verify units (`1 unit = 1 metre`), axis orientation (`+Y` up, `+Z` forward; Blender FBX exported with `axis_forward='-Z'`, `axis_up='Y'`, `FBX_SCALE_ALL`), pivot at base center (`Y = 0`), subterranean skirt (`-0.35..-0.50 m`), triangle budget, UV channels, and `LOD0/LOD1/LOD2` sub-meshes.
3. For glTF/GLB assets, install an approved glTF package via `unity command package add` (delegate to `unity-package-management`; never hand-edit `Packages/manifest.json`).

## Unity Import Configuration

- Configure Model Importer settings deterministically: disable `Import Cameras` and `Import Lights`, keep `Read/Write Enabled = false` (avoids doubling RAM), import custom vertex normals for foliage crowns (`Import Normals`), and wire `LODGroup` thresholds matching `lod-stats.json`.
- Verify texture color spaces via `AssetStudyTools.ConfigurePbrTextureSetJson`: **sRGB** for Albedo/Cutout maps (`_D`); **Linear (`sRGB = false`)** for Normal (`_N`), Mask (`_M`), and AO (`_AO`). Apply Android/iOS **ASTC** (`6×6` `_D`/`_M`, `5×5`/`4×4` `_N`) and `mipMapsPreserveCoverage = true` for cutouts.
- Remap imported materials onto URP/BIRP package shaders (`URP_MobileWeatheredArch`, `URP_MobileFoliageCutout`, `Universal Render Pipeline/Lit`, or BIRP equivalents) rather than leaving incompatible pink shaders.

## Prefab Packaging

- Wrap imported models inside a clean Prefab (`Assets/_AI_Generated/Maps/<sceneId>/Prefabs/` or `Shared/Prefabs/`) with explicit URP Rendering Layer Masks, primitive Colliders (`BoxCollider`/`CapsuleCollider`, no `> 500`-tri `MeshCollider`), `LODGroup`, and `0` baked Study helper slabs (`AuditPrefabGeometryJson`).
- Keep shared materials/textures in `Assets/_AI_Generated/Shared/` so per-region scene unloads never break shared references.

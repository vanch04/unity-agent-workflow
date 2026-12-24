# External asset integration (FBX / glTF / GLB)

Use this guide when importing external 3D models or animations into Unity 6; pure procedural builders require no external import pipeline.

## Pre-import audit

1. Confirm asset source, license, and usage rights before placing files in `Assets/`.
2. Inspect units (`1 unit = 1 metre`), axis orientation (`+Y` up, `+Z` forward), pivot location (feet or plinth at `Y = 0`), triangle count, UV channels, material maps, and embedded animations.
3. For glTF/GLB assets, install the project's approved glTF package via `unity-package-management` (never hand-edit `Packages/manifest.json`).

## Unity import configuration

- Configure Model Importer settings deterministically (via Editor preset or import script): disable unused `Import Cameras` / `Import Lights`, enable `Read/Write` only when runtime mesh sampling (e.g., footing or runtime combining) actually needs it, and generate or author LOD meshes for large assets.
- Verify texture color spaces on import: **sRGB** for Albedo/Color maps; **Linear (sRGB off)** for Normal, Mask/Metallic-Smoothness, Roughness, and Ambient Occlusion maps. Prefer **KTX2 / Basis Universal** or platform-appropriate block compression (`BC7` desktop, `ASTC` mobile) for runtime budgets.
- Remap imported materials onto project URP Lit / custom Shader Graph materials rather than leaving legacy Standard (Built-in) shaders that render pink in URP.

## Ownership, Prefabs, and animation

- Wrap imported models inside a project Prefab (`Assets/Prefabs/` or `Assets/_AI_Generated/Optimized/Prefabs/`) with explicit URP Rendering Layer Masks, simplified Colliders, and `LODGroup`.
- Clearly separate shared materials/textures from region-owned assets so Addressables unloading never strips a material still used elsewhere.
- For imported animation clips, verify rig type (`Humanoid` vs `Generic`), root motion vs. in-place curves, foot sliding, and shadow alignment inside Play Mode captures before integrating into `MainWorld`.

# Built-in Render Pipeline (BIRP) Standards & URP Coexistence

## 1. Active Pipeline Detection Matrix

| `GraphicsSettings.defaultRenderPipeline` | `QualitySettings.renderPipeline` | Active Pipeline | Valid Default Material Shader | Compatible Post-Processing |
| --- | --- | --- | --- | --- |
| `null` | `null` | **BIRP** | `Standard` (BIRP), `Nature/Terrain/Standard`, custom BIRP shaders | `com.unity.postprocessing` (PPv2) |
| URP Asset | `null` or URP Asset | **URP** | `Universal Render Pipeline/Lit`, `Universal Render Pipeline/Terrain/Lit`, Shader Graph | `UnityEngine.Rendering.Volume` |
| `null` | URP Asset | **URP (Quality Override)** | `Universal Render Pipeline/Lit` | `UnityEngine.Rendering.Volume` |

Always check active pipeline programmatically inside Editor builders and `AuditMobileBudget.cs` before assigning shaders or flagging Built-in `Standard` materials as errors!

## 2. BIRP Material Optimization Checklist (Applied Only to Clones in `Assets/_AI_Generated/Optimized/Materials/`)

1. **Enable GPU Instancing:** `mat.enableInstancing = true` (fixes batching on repeated walls, tiles, rocks, trees, and props).
2. **Audit Accidental Cutout Mode:** Tools like `AutoExtractAndAssignMaterials.cs` may switch solid opaque architecture/rock materials to `TransparentCutout` (`_Mode = 1`, `_ALPHATEST_ON`) if even a single corner pixel has alpha <= 5. On cloned opaque materials (stone walls, rocks, roofs without cutout eaves), restore Opaque mode (`_Mode = 0`, `RenderType = Opaque`, `renderQueue = -1`) to preserve Early-Z performance.
3. **Keep Normal & Metallic/Smoothness Intact:** Preserve `_BumpMap`, `_MetallicGlossMap`, `_Glossiness`, `_Metallic` bindings when cloning original artist materials via `new Material(srcMat)`.
4. **Terrain Materials:**
   - Default BIRP 1-pass Terrain: keep `terrain.materialTemplate = null` (uses Unity's instanced `Nature/Terrain/Standard`) with `terrain.drawInstanced = true` and `<= 4` `TerrainLayer`s.
   - Multi-layer anti-tiling PC Terrain: `Custom/TerrainMacroNoise` (up to 8 layers, 2 passes) or GTS/MicroSplat profiles — store generated per-terrain materials strictly inside `Assets/_AI_Generated/Terrain/<MapName>/`, NEVER inside global `Assets/Materials/`.

## 3. Lighting & Water in BIRP Map Scenes

- **Sun & Ambient:** One Directional Light (`Shadows = Soft`, warm sunlight ~`#FFF2DC`, intensity `1.0–1.25`), Trilight Ambient (`Sky #9DB8D6`, `Equator #869386`, `Ground #4A443B`) so shadows stay readable without pitch-black undersides.
- **Water:** Prefer lightweight planar reflective/stylized BIRP water (or project's existing water shader/material cloned into `Assets/_AI_Generated/Optimized/Materials/`) paired with a smooth terrain seabed gradient (`-1.8 m` to `+0.1 m` shoreline) so shallow water transitions organically instead of hard clipping.
- **Preview vs. Production Rig:** Parent temporary camera/sun/scale-ref objects under `QA_PreviewRig` so downstream runtime game controllers can either disable or replace the rig cleanly in one click.

---
name: u3d-birp-rendering
description: "Pure Render Pipeline skill for Unity 6 Built-in Render Pipeline (BIRP, platform-agnostic: Desktop or Mobile): Standard/Cutout materials, GPU Instancing, BIRP Terrain shaders (Nature/Terrain/Standard, TerrainMacroNoise, GTS/MicroSplat), Post-Processing Stack v2, lighting/water, and non-destructive BIRP-to-URP cloned material adaptation. Pair with u3d-mobile-optimization when targeting Android/iOS."
---

# Unity Built-in Render Pipeline (BIRP) Rendering

Use this skill for Unity 6 projects whose active pipeline is **Built-in Render Pipeline (BIRP)** — i.e., `GraphicsSettings.defaultRenderPipeline == null` and `QualitySettings.renderPipeline == null` (even if a URP package is also installed in `Packages/manifest.json`). For active URP projects, use [u3d-urp-rendering](../u3d-urp-rendering/SKILL.md) instead. **Render pipeline is independent of target platform:** pair this skill with [u3d-mobile-optimization](../u3d-mobile-optimization/SKILL.md) whenever the BIRP project targets Mobile Android/iOS!

Read [BIRP standards and migration guide](references/birp-standards-and-migration.md), [project structure rules](../../docs/PROJECT_STRUCTURE_RULES.md), and [u3d-asset-library-ops](../u3d-asset-library-ops/SKILL.md) before modifying materials, terrain shaders, lighting, or post-processing.

## 1. Detect Active Pipeline Before Authoring Anything

Never assume URP just because `com.unity.render-pipelines.universal` appears in `Packages/manifest.json`:
- Check `GraphicsSettings.defaultRenderPipeline` and `QualitySettings.renderPipeline`.
- When BOTH are `null`, the project renders in **BIRP**:
  - Use `Standard` (Opaque / Cutout `_ALPHATEST_ON`) or verified custom BIRP shaders (`TreeLeafWind`, `DoubleSided`, `TerrainMacroNoise`, `AQUAS-Lite`).
  - Do **NOT** assign `Universal Render Pipeline/Lit` in a BIRP project (it renders magenta!).
  - Use `com.unity.postprocessing` (`PostProcessVolume` / `PostProcessLayer`) if installed, rather than URP `Volume` overrides.

## 2. BIRP Scene Lighting, Terrain & Deferred Material Optimization

- **Design-First Policy (Active Default):** During Level Design (`Stage 1–3`), **DO NOT** clone or optimize source artist materials into `Optimized/Materials/` — use source materials read-only as-is on placed library prefabs! Apply the material/texture optimization items (#1, #4) **ONLY** when the user explicitly requests an Optimization Pass (cloning into `Assets/_AI_Generated/Shared/Optimized/Materials/` first, never mutating originals).
1. **GPU Instancing *(Opt-In Optimization Pass only)*:** Enable `mat.enableInstancing = true` on cloned materials to cut SetPass calls/batches in Forward BIRP.
2. **BIRP Terrain Shaders, Shared UPM Package & Instancing (Always):**
   - Install `<kit>/packages/com.vanch.u3d-workflow.core` + `com.vanch.u3d-workflow.birp` via Unity Package Manager UI or `unity command package add --project-path <project> --name "file:<relPathToKit>/packages/com.vanch.u3d-workflow.birp" --confirm true --wait true` (never hand-edit `Packages/manifest.json`; see [packages/README.md](../../packages/README.md) — single source of truth, never duplicate shaders into `Assets/_AI_Generated/`).
   - Always set `terrain.drawInstanced = true` and assign BIRP-compatible terrain shaders (`Custom/BIRP_MobileTerrainAntiTile` for 1-pass `<= 4` layers with Hex-Grid Stochastic Anti-Tile + World Macro Tint + `_Layer2Tint` Contact AO, `Nature/Terrain/Standard`, or `Custom/TerrainMacroNoise`), and pair Slice 3D grass with `AI_Generated/BIRP_MobileTerrainGrassBlended`.
3. **Lighting & Camera Rig for Headless/Map-Only Scenes (Always):**
   - Many BIRP level-art scenes omit Cameras and Directional Lights. Mount a clean, clearly named removable `QA_PreviewRig` (Directional Sun Light with crisp contrast & soft cascaded shadows, Ambient Trilight / Skybox, calibrated Isometric/Perspective Cameras, optional Fog) so lighting and captures are deterministic and reproducible without polluting downstream runtime scenes.
4. **Texture & Shader Hygiene *(Opt-In Optimization Pass only)*:**
   - Keep `Read/Write = false` and `Mipmaps = ON` on copied world textures; avoid accidental Cutout (`_ALPHATEST_ON`) on solid opaque rocks/walls.

## 3. Safe BIRP → URP Migration Pathway (When Requested)

If a BIRP project later targets URP Mobile:
- **Never** run destructive in-place "Upgrade Project Materials" over original artist folders unless explicitly approved by the user.
- Clone needed materials into `Assets/_AI_Generated/Optimized/Materials/` and remap `_MainTex → _BaseMap`, `_Color → _BaseColor`, `_BumpMap`, `_MetallicGlossMap`, `_Cutoff → _AlphaClip` onto `Universal Render Pipeline/Lit`, then log every cloned material in `artifacts/ai-asset-report.md`.

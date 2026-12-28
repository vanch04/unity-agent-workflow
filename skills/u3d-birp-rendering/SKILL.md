---
name: u3d-birp-rendering
description: "Pure Render Pipeline skill for Unity 6 Built-in Render Pipeline (BIRP, platform-agnostic: Desktop or Mobile): Standard/Cutout materials, GPU Instancing, BIRP Terrain shaders (Nature/Terrain/Standard, TerrainMacroNoise, GTS/MicroSplat), Post-Processing Stack v2, lighting/water, and non-destructive BIRP-to-URP cloned material adaptation. Pair with u3d-mobile-optimization when targeting Android/iOS."
---

# Unity Built-in Render Pipeline (BIRP) Rendering

Use when `GraphicsSettings.defaultRenderPipeline == null` and `QualitySettings.renderPipeline == null` (even if URP is installed in `Packages/manifest.json`). Pair with [u3d-mobile-optimization](../u3d-mobile-optimization/SKILL.md) when targeting Android/iOS.

Read [BIRP standards and migration guide](references/birp-standards-and-migration.md) before modifying shaders, post-processing, or adapting materials to URP.

## 1. Pipeline Detection & Shared BIRP UPM Package

- Confirm BOTH `GraphicsSettings.defaultRenderPipeline` and `QualitySettings.renderPipeline` are `null`. Use `Standard` (Opaque / Cutout `_ALPHATEST_ON`) or verified BIRP shaders (`TreeLeafWind`, `DoubleSided`, `TerrainMacroNoise`, `AQUAS-Lite`) and `com.unity.postprocessing` (Post-Processing Stack v2) — never assign `Universal Render Pipeline/Lit` (renders magenta).
- **Shared UPM Package (`packages/com.vanch.u3d-workflow.birp`):** Install `com.vanch.u3d-workflow.core` + `com.vanch.u3d-workflow.birp` via Package Manager UI or `unity command package add --project-path <project> --name "file:<relPathToKit>/packages/com.vanch.u3d-workflow.birp" --confirm true --wait true` ([packages/README.md](../../packages/README.md)) — single source of truth; do not duplicate shaders into `Assets/_AI_Generated/`.

## 2. Terrain, Lighting & Opt-In Material Hygiene

- **Terrain (`drawInstanced = true`):** Assign `Custom/BIRP_MobileTerrainAntiTile` (1-pass `<= 4` layers, Hex-Grid Stochastic Anti-Tile + World Macro Tint + `_Layer2Tint` Contact AO), `Nature/Terrain/Standard`, or `Custom/TerrainMacroNoise`; pair Slice 3D grass with `AI_Generated/BIRP_MobileTerrainGrassBlended`.
- **Headless/Map-Only Lighting Rig:** When scenes omit lights/cameras, mount a clean removable `QA_PreviewRig` (Directional Sun, Ambient Trilight/Skybox, calibrated cameras, optional Fog) for deterministic captures.
- **Opt-In Optimization Pass Only (Deferred During Design-First):** On cloned materials in `Assets/_AI_Generated/Shared/Optimized/Materials/` (never originals), enable `mat.enableInstancing = true`, set `isReadable = false` + Mipmaps ON on copied textures, and fix accidental Cutout on opaque rocks/walls.

## 3. Non-Destructive BIRP → URP Migration (When Requested)

Do not run in-place "Upgrade Project Materials" over original artist folders. Delegate URP conversion rules and shader caveats to Unity's official `migrate-birp-to-urp` skill (via `using-unity`), clone needed materials into `Assets/_AI_Generated/Shared/Optimized/Materials/`, remap `_MainTex → _BaseMap`, `_Color → _BaseColor`, `_BumpMap`, `_MetallicGlossMap`, `_Cutoff → _AlphaClip` onto `Universal Render Pipeline/Lit`, and run `ExportAiAssetReport.cs`.

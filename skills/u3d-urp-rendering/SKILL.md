---
name: u3d-urp-rendering
description: "Pure Render Pipeline skill for Unity 6 URP (platform-agnostic: Desktop, Mobile, or Web): Render Graph passes, Shader Graph materials, Rendering Layer Masks, lighting, Volumes, and URP quality tiers. Pair with u3d-mobile-optimization when targeting Android/iOS."
---

# Unity URP 6 Rendering

Author explicit, leak-free URP 6 rendering and verify results against real frames and console status.

Read [Render Graph checklist](references/render-graph-checklist.md) before writing or modifying any `ScriptableRendererFeature`. Read [textures and profiling](references/textures-and-profiling.md) for texture compression, color spaces, and GPU/CPU measurement discipline. Check [project context](../../docs/templates/PROJECT_CONTEXT.template.md) for the project's Rendering Layer Masks and quality tier definitions.

## Shared URP UPM Package (`packages/com.vanch.u3d-workflow.urp`)

Install the reusable URP shaders (`URP_MobileTerrainAntiTile`, `URP_MobileTerrainGrassBlended`, `URP_MobileFoliageCutout`, `URP_MobileWeatheredArch`, `URP_MobileOrthoSafeMist`) and pipeline-agnostic core (`com.vanch.u3d-workflow.core`) via Unity Package Manager UI or `unity command package add` (never hand-edit `Packages/manifest.json`; see [packages/README.md](../../packages/README.md)):
- Local relative/disk path: `unity command package add --project-path <project> --name "file:<relPathToKit>/packages/com.vanch.u3d-workflow.core" --confirm true --wait true` and `.../com.vanch.u3d-workflow.urp` (or Git URL `?path=/packages/com.vanch.u3d-workflow.urp`). Single Source of Truth — never copy duplicate shaders into `Assets/_AI_Generated/` once the UPM package is installed.

## Keep rendering contracts explicit

- Use **URP Rendering Layer Masks**, Shader Graph keywords, and explicit material assets — never traverse the scene matching `GameObject.name` regexes to assign materials, weather, or reflections.
- Keep `MainWorld` and `Studies` lighting/Volume profiles deliberately separated so studio calibration never alters village grading (and vice versa). Avoid double tone-mapping or double color-space conversions.
- Synchronize vertex wind/deformation across both the main pass and the `ShadowCaster` pass so foliage shadows never detach from visible crowns.
- Route every quality tier change through **Unity Quality Settings + URP Pipeline Assets** (`URP-High`, `URP-Medium`, `URP-Low`) paired with a shared `QualityProfile` ScriptableObject so shadows, MSAA, SSAO, render scale, planar reflection cadence, and weather particles update atomically without leaking temporary render targets.

## Validate Render Graph and profile systematically

Before signing off any custom Render Graph pass (such as static rain height catchment or planar puddle reflections), verify all 8 Render Graph rules (static render function, fresh `PassData` per recording, explicit `UseTexture` / `SetRenderAttachment`, graph-derived descriptors, simplified blit/copy passes, minimal global exposure, `ConfigureInput`). Delegate deep URP audits, custom nodes, and BIRP upgrades to Unity's official `validate-urp-render-graph-renderer-feature`, `urp-postprocessing`, `shader-graph-create-custom-node`, and `migrate-birp-to-urp` skills (via `using-unity`).

Diagnose rendering failures in order: static lint (`scripts/python/lint_shaders.py <dir> --out shader-audit.json` verifying `unity_OrthoParams.w` Ortho-safety & SRP Batcher), zero console/shader errors (`console status`), direct scene view vs. Volume/Feature isolation, Rendering Layer mask verification, then profiling (CPU main thread, SRP Batcher compatibility, alpha overdraw, shadow cost, render target memory). Never guess bottlenecks from triangle count alone.

Use [u3d-mobile-optimization](../u3d-mobile-optimization/SKILL.md) when enforcing Android/iOS Mobile hardware budgets (ASTC, triangle/batch caps, Early-Z overdraw), [u3d-foliage-craft](../u3d-foliage-craft/SKILL.md) for foliage wind/cutouts, and [u3d-qa-release](../u3d-qa-release/SKILL.md) for capture proof.

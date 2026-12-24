---
name: u3d-urp-rendering
description: "Implement, validate, and optimize Unity 6 URP Render Graph passes, Shader Graph materials, lighting, Volumes, and quality tiers. Use for shader failures, weather render passes, color pipeline issues, and measured CPU/GPU profiling."
---

# Unity URP 6 Rendering

Author explicit, leak-free URP 6 rendering and verify results against real frames and console status.

Read [Render Graph checklist](references/render-graph-checklist.md) before writing or modifying any `ScriptableRendererFeature`. Read [textures and profiling](references/textures-and-profiling.md) for texture compression, color spaces, and GPU/CPU measurement discipline. Check [project context](../../docs/templates/PROJECT_CONTEXT.template.md) for the project's Rendering Layer Masks and quality tier definitions.

## Keep rendering contracts explicit

- Use **URP Rendering Layer Masks**, Shader Graph keywords, and explicit material assets — never traverse the scene matching `GameObject.name` regexes to assign materials, weather, or reflections.
- Keep `MainWorld` and `Studies` lighting/Volume profiles deliberately separated so studio calibration never alters village grading (and vice versa). Avoid double tone-mapping or double color-space conversions.
- Synchronize vertex wind/deformation across both the main pass and the `ShadowCaster` pass so foliage shadows never detach from visible crowns.
- Route every quality tier change through **Unity Quality Settings + URP Pipeline Assets** (`URP-High`, `URP-Medium`, `URP-Low`) paired with a shared `QualityProfile` ScriptableObject so shadows, MSAA, SSAO, render scale, planar reflection cadence, and weather particles update atomically without leaking temporary render targets.

## Validate Render Graph and profile systematically

Before signing off any custom Render Graph pass (such as static rain height catchment or planar puddle reflections), verify all 8 Render Graph rules (static render function, fresh `PassData` per recording, explicit `UseTexture` / `SetRenderAttachment`, graph-derived descriptors, simplified blit/copy passes, minimal global exposure, `ConfigureInput`). Also delegate deep audits to Unity's `validate-urp-render-graph-renderer-feature` and `urp-postprocessing` skills.

Diagnose rendering failures in order: zero console/shader errors (`console status`), direct scene view vs. Volume/Feature isolation, Rendering Layer mask verification, then profiling (CPU main thread, SRP Batcher compatibility, alpha overdraw, shadow cost, render target memory). Never guess bottlenecks from triangle count alone.

Use [u3d-environment-life](../u3d-environment-life/SKILL.md) for foliage/weather behavior and [u3d-qa-release](../u3d-qa-release/SKILL.md) for capture proof.

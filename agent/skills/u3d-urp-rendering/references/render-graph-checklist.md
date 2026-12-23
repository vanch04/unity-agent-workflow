# URP 6 Render Graph checklist

Apply this checklist whenever creating or modifying a URP `ScriptableRendererFeature` (such as static rain height catchment, planar puddle reflections, or custom screen-space effects). Delegate deep code reviews to Unity's `validate-urp-render-graph-renderer-feature` skill.

## Eight mandatory checks

1. **Material binding:** Verify serialized materials are non-null, actually used, and have both primary input textures and auxiliary masks bound explicitly with exact shader property IDs (`Shader.PropertyToID`).
2. **Texture resource wiring:** Clearly distinguish read inputs (`builder.UseTexture(...)`) from write targets (`builder.SetRenderAttachment(...)`). Render Graph relies on these declarations to schedule passes and manage transient memory.
3. **Static render function & clean `PassData`:** Declare every render lambda `static` so it cannot capture mutable instance state. Assign **every** field of `PassData` explicitly inside `RecordRenderGraph(...)` each frame — Render Graph pools and reuses `PassData` instances across frames.
4. **Graph-derived descriptors:** Derive temporary render texture descriptors from existing graph resources (`resourceData.activeColorTexture.GetDescriptor(renderGraph)`) and override only the fields that must change (depth bits, format, MSAA, name), rather than constructing fresh descriptors from scratch.
5. **Simplify manual copies:** Replace hand-written copy raster passes with `AddCopyPass` / `AddBlitPass` where supported.
6. **Simplify fullscreen blits:** Use `renderGraph.AddBlitPass(...)` instead of boilerplate manual fullscreen raster passes.
7. **Minimal global exposure:** Avoid unnecessary global textures. When downstream shaders genuinely require a global texture (e.g., `_PlanarReflectionTex` or `_RainCatchmentMap`), publish it with `builder.SetGlobalTextureAfterPass(...)` instead of mutating `cmd.SetGlobalTexture` directly outside graph tracking.
8. **Input declarations:** Declare pipeline inputs explicitly via `ConfigureInput(...)` (e.g., `ScriptableRenderPassInput.Depth | ScriptableRenderPassInput.Normal`) only when needed, avoiding redundant depth/normal prepasses.

## Weather & reflection pass boundaries

- **No feedback loops:** Exclude `WetGround` surfaces from the `ReflectionCasters` Rendering Layer so planar reflection never renders surfaces that sample the reflection texture.
- **Throttled updates:** Update the planar reflection pass on camera movement and at a capped idle cadence (from `QualityProfile`, e.g., 4 Hz on High/Medium, reduced or disabled on Low). Bake static `RainCatchment` height maps once per region load rather than every frame.
- **Zero render-target leaks:** Manage persistent cross-frame `RTHandle` allocations inside `ScriptableRendererFeature` and release them cleanly in `Dispose(bool disposing)`.

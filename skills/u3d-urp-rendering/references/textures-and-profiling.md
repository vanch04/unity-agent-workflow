# Textures, shaders, and profiling (Unity 6 URP)

## Texture hygiene and memory

- **Color space:** Albedo/UI/botanical atlases use sRGB; Normal, Mask, Roughness, Height, and Flow maps use Linear (`sRGB = false`).
- **Mipmaps & atlases:** Enable mipmaps on 3D world textures and leave generous pixel padding around foliage/character atlas islands to prevent edge bleed at distance.
- **Texel density & Trim Sheets (Mobile Android):** Maintain `256 px/m` for Terrain/distant walls and `512 px/m` for Hero buildings/props. Consolidate architecture onto shared **Trim Sheets** (`1024²–2048²`) and props/foliage onto shared Atlases so mid-range Android stays within **50–100 SetPass/Batches** and **180–280 MB** texture VRAM. Keep Albedo maps delighted (flat even light, zero baked directional sun shadows) and seamless 2×2.
- **Compression:** Use **ASTC 6×6** (Albedo/MaskMap) and **ASTC 4×4 / 5×5** (Normal) on Android Mobile, **KTX2 / Basis Universal** (`com.unity.cloud.ktx`) for Web builds, and `BC7` for Desktop. Keep `Read/Write Enabled = false` on all world textures to avoid doubling RAM. Never ship uncompressed RGBA32 textures unless required for exact float/data lookup.
- **No base64 bloat:** Never inline multi-megabyte texture libraries into startup bundles; stream non-critical textures (e.g., distant regions or optional viewers) via Addressables.

## Shader and material discipline

- Keep custom weathering, moss/lichen streaks, wet roughness darkening, snow slope/wear accumulation, and wind sway in reusable **Shader Graph Subgraphs** or `.hlsl` include files.
- Ensure every animated foliage shader applies identical vertex displacement in both `UniversalForward` and `ShadowCaster` passes (and `DepthOnly` / `DepthNormals` passes so SSAO matches!).
- Check SRP Batcher compatibility in the Shader Inspector (`SRP Batcher: compatible`) by keeping per-material properties inside `CBUFFER_START(UnityPerMaterial)`.

## Comparable profiling protocol

Always record identical measurement conditions before and after an optimization:
- **Context:** Unity version, Graphics API (`Direct3D12` / `Vulkan` / `Metal` / `WebGPU` / `WebGL2`), GPU, viewport resolution, render scale, Quality Tier (`High` / `Medium` / `Low`), camera preset, weather mode, and `WorldClock` state.
- **Metrics:** Frame time (median / p95 ms), CPU main thread vs. render thread vs. GPU time (Unity Profiler — do not treat capped VSync FPS as GPU cost), SetPass calls, Batches, Triangles, and Texture/Mesh memory.
- **One-variable isolation order** (change only ONE variable per measurement on the exact same camera preset, `WorldClock`, and tier):
  1. Probe fill-rate/overdraw by temporarily halving render scale (check alpha-tested foliage overdraw first).
  2. Toggle shadows or planar reflection pass individually to quantify exact pass cost.
  3. Capture away-facing camera views to verify Frustum & Occlusion Culling + `LODGroup` transitions.
  4. Profile CPU allocations (GC.Alloc must be near zero per frame in steady state for wildlife/NPC loops).
  5. Restore diagnostic toggles before final visual verification.

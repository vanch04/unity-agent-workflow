---
name: u3d-mobile-optimization
description: "Platform-axis Unity 6 Mobile optimization skill (pipeline-agnostic: works with BOTH URP and BIRP): enforces Mid-Range Android/iOS 60/30 FPS triangle & batch budgets, 50-85% LOD0 detail rule, Tier A-D LODGroups, ASTC 6x6/5x5/4x4 & mipmaps, 1-pass <=4 TerrainLayers, Early-Z/overdraw/shadow/thermal caps, primitive Colliders, and AuditMobileBudget profiles."
---

# Unity 6 Mobile Platform Standards & Optimization (URP + BIRP Agnostic)

> **⏸ STATUS — DEFERRED / OPT-IN DURING DESIGN-FIRST LEVEL DESIGN:** When building Type B (Existing Library) scenes in **Design-First Mode**, **DO NOT** run Copy-Before-Optimize, LOD welding, material cloning, or `AuditMobileBudget` hard blocks until the Level Design looks great and the user explicitly enables an Optimization Pass! Apply these budgets strictly on **Type A scratch assets** or when the user explicitly requests **Mobile Optimization**.

Enforce **Android / iOS Mobile hardware budgets** completely independently of the Render Pipeline (**applies equally to Mobile URP AND Mobile BIRP**!). Render pipeline mechanics live in [u3d-urp-rendering](../u3d-urp-rendering/SKILL.md) or [u3d-birp-rendering](../u3d-birp-rendering/SKILL.md); non-Mobile PC/Console projects simply exclude `u3d-mobile-optimization` in `.agents/skills.json`.

Read [MOBILE_ASSET_STANDARDS.md](../../docs/MOBILE_ASSET_STANDARDS.md) for the full triangle-budget formula and [mobile hardware checklist](references/mobile-hardware-checklist.md) for platform-specific ASTC, fill-rate, and thermal rules.

## 1. Mid-Range Mobile Frame & Memory Ceilings (60 FPS Target)

| Budget Metric (In Camera Frustum) | 60 FPS Target | 30 FPS Hard Cap | Enforcement Rule |
| :--- | :---: | :---: | :--- |
| **Visible Triangles (Main Pass)** | `80k – 150k` | `<= 220k` | Apply `50%–85%` LOD0 detail-vs-budget rule + `LODGroup` |
| **SetPass Calls / Batches** | `50 – 100` | `<= 140` | Shared Trim Sheets/Atlases + `enableInstancing = true` (BIRP & URP) / SRP Batcher (URP) |
| **Resident Texture VRAM** | `180 – 280 MB` | `<= 350 MB` | Mandatory **ASTC**, `maxTextureSize <= 1024` (props/terrain) / `<= 2048` (Hero/Trim), `isReadable = false` |
| **Terrain Layers / Tile** | `<= 4` (1-pass) | `<= 4` | Exceeding 4 doubles Terrain fragment bandwidth! Always set `drawInstanced = true`, `pixelError = 8..12` |
| **Alpha Overdraw & Cutout** | `<= 2–3` layers | `<= 4` layers | Tight cutout meshes; **FORBID** Cutout (`_ALPHATEST_ON`) on solid opaque rock/walls (breaks Early-Z on tiled GPUs!) |
| **Realtime Point/Spot Lights** | `0 – 2` | `<= 4` | Bake static lighting into Lightmaps + Light Probes; 1 Directional Sun with soft shadows |

## 2. Six Pipeline-Agnostic Mobile Engineering Laws

1. **LOD0 Smart Detail + Complexity-Driven `LODGroup`s:** Spend `50%–85%` of each asset's fixed LOD0 ceiling on real 3D silhouette craft and offload flat repeating surface grain to Normal/Trim maps. Author LODs by complexity: **Tier A (`< 150`):** 1 tier → Culled; **Tier B (`150–1,200`):** 2 tiers (`LOD1 ~45%`); **Tier C (`> 1,200`):** 3 tiers (`LOD1 ~40%`, `LOD2 ~15%`); **Tier D (Foliage):** Dual-Tier `Hero` + `Grove` (`L-FOL-06`) with `LOD2` `ShadowCastingMode.Off`.
2. **Android / iOS ASTC Compression & Mipmaps:** Configure `TextureImporter` Android/iOS overrides: `_D` sRGB **ASTC `6×6`**, `_N` Linear NormalMap **ASTC `5×5`/`4×4`**, `_M` Linear **ASTC `6×6`**, `mipmapEnabled = true`, `isReadable = false`, plus `mipMapsPreserveCoverage = true` on alpha-cutout foliage (`L-FOL-01`).
3. **Primitive Physics Colliders Only:** Replace high-poly `MeshCollider`s (`> 500` tris) with primitive `BoxCollider` / `CapsuleCollider` proxies; disable colliders completely on small grass/flowers/non-blocking props.
4. **Tiled-GPU Fill-Rate & Early-Z Hygiene:** Avoid full-screen overdraw stacks (transparent clouds/water/foliage). Never leave accidental `TransparentCutout` on solid opaque materials (common in BIRP `AutoExtractAndAssignMaterials` imports — restore Opaque on clones in `Assets/_AI_Generated/Optimized/Materials/`!).
5. **Near-Zero Steady-State `GC.Alloc`:** Keep wildlife/NPC/weather runtime loops allocation-free (`Jobs/Burst` or pooled buffers) to prevent mobile GC spikes and thermal throttling.
6. **Mobile Audit Gate (`AuditMobileBudget.cs` — Type A Scratch or Opt-In Optimization Pass):** When authoring Type A scratch assets OR when the user explicitly activates a Mobile Optimization Pass, run `<kit>/scripts/unity/Checks/AuditMobileBudget.cs` with **`URP_Mobile`** or **`BIRP_Mobile`** and pass with `passed: true`, `0` errors, `0` warnings before sign-off (deferred during Type B Design-First prototyping).

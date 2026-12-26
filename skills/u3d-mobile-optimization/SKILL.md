---
name: u3d-mobile-optimization
description: "Platform-axis Unity 6 Mobile optimization skill (pipeline-agnostic: works with BOTH URP and BIRP): enforces Mid-Range Android/iOS 60/30 FPS triangle & batch budgets, 50-85% LOD0 detail rule, Tier A-D LODGroups, ASTC 6x6/5x5/4x4 & mipmaps, 1-pass <=4 TerrainLayers, Early-Z/overdraw/shadow/thermal caps, primitive Colliders, and AuditMobileBudget profiles."
---

# Unity 6 Mobile Platform Budgets & Optimization (URP + BIRP Agnostic)

> **Status:** Active on **Type A scratch assets** or when the user explicitly enables a **Mobile Optimization Pass**. Deferred during Type B Design-First prototyping ([rules/AGENTS.md](../../rules/AGENTS.md)). Exclude this skill in `.agents/skills.json` on PC Desktop repos.

Read [MOBILE_ASSET_STANDARDS.md](../../docs/MOBILE_ASSET_STANDARDS.md) (triangle formulas) and [mobile hardware checklist](references/mobile-hardware-checklist.md) for ASTC, fill-rate, and thermal rules.

## 1. Mid-Range Android/iOS Frame & Memory Targets

| Metric (In Frustum) | 60 FPS Target | 30 FPS Cap | Rule |
| :--- | :---: | :---: | :--- |
| **Visible Triangles (Main)** | `80k – 150k` | `<= 220k` | `50%–85%` LOD0 silhouette rule + `LODGroup` |
| **SetPass Calls / Batches** | `50 – 100` | `<= 140` | Shared Trim/Atlas + `enableInstancing = true` / SRP Batcher |
| **Texture VRAM** | `180 – 280 MB` | `<= 350 MB` | ASTC, `<= 1024` props/terrain, `<= 2048` Hero/Trim, `isReadable = false` |
| **Terrain Layers / Tile** | `<= 4` (1-pass) | `<= 4` | `drawInstanced = true`, `pixelError = 8..12` |
| **Alpha Overdraw** | `<= 2–3` layers | `<= 4` layers | Tight cutout meshes; no accidental Cutout on opaque walls/rocks (Early-Z) |
| **Realtime Point/Spot Lights** | `0 – 2` | `<= 4` | Bake static lightmaps + Light Probes; 1 Directional Sun |

## 2. Pipeline-Agnostic Engineering Rules & Audit Gate

1. **Complexity-Driven LODs:** Tier A (`< 150`): 1 tier; Tier B (`150–1,200`): 2 tiers (`LOD1 ~45%`); Tier C (`> 1,200`): 3 tiers (`LOD1 ~40%`, `LOD2 ~15%`); Tier D (Foliage): Dual-Tier `Hero` + `Grove` with `LOD2` shadows OFF.
2. **ASTC & Mipmaps:** Run `AssetStudyTools.ConfigurePbrTextureSetJson` (Android/iOS ASTC `6×6` `_D`/`_M`, `5×5`/`4×4` `_N`, `mipmapEnabled = true`, `isReadable = false`, `mipMapsPreserveCoverage = true` on cutouts).
3. **Physics & Early-Z:** Replace `> 500`-tri `MeshCollider`s with `BoxCollider`/`CapsuleCollider` proxies; disable colliders on small ground flora; restore Opaque shaders on cloned solid materials (`Assets/_AI_Generated/Shared/Optimized/Materials/`).
4. **Zero-Alloc Loops & Automated Audit:** Keep simulation loops allocation-free (`Jobs/Burst`). Verify with `<kit>/scripts/unity/Checks/AuditMobileBudget.cs` (`URP_Mobile` / `BIRP_Mobile`, `passed: true`, `0` errors/warnings).

# Mobile Hardware Checklist & Profiling Profiles (URP & BIRP)

Companion reference for [u3d-mobile-optimization](../SKILL.md).

## 1. Three-Axis Project Matrix (Pipeline ≠ Platform!)

Decouple **Render Pipeline** from **Target Platform** in every project's `.agents/skills.json`:

| Project Target | Render Pipeline Skill | Platform Skill | Recommended `.agents/skills.json` `exclude` | `AuditMobileBudget` Profile |
| :--- | :--- | :--- | :--- | :--- |
| **Mobile URP** (Android / iOS) | `u3d-urp-rendering` | `u3d-mobile-optimization` | `["u3d-birp-rendering"]` | `URP_Mobile` (`150k` tris, `<= 4` TerrainLayers) |
| **Mobile BIRP** (Android / iOS) | `u3d-birp-rendering` | `u3d-mobile-optimization` | `["u3d-urp-rendering"]` | `BIRP_Mobile` (`150k` tris, `<= 4` TerrainLayers, instancing mandatory) |
| **PC / Console URP** | `u3d-urp-rendering` | *(excluded)* | `["u3d-birp-rendering", "u3d-mobile-optimization"]` | `URP_PC` (`500k` tris, `<= 8` TerrainLayers) |
| **PC / Console BIRP** | `u3d-birp-rendering` | *(excluded)* | `["u3d-urp-rendering", "u3d-mobile-optimization"]` | `BIRP_PC` (`500k` tris, `<= 8` TerrainLayers) |

## 2. Mobile Texture Size & ASTC Reference Table

| Asset Category | Max Texture Size (Android/iOS) | Format (`_D` / `_M`) | Format (`_N`) | Extra Flags |
| :--- | :---: | :---: | :---: | :--- |
| **Hero Trim Sheet / Foliage Atlas** | `1024²` (max `2048²`) | `ASTC 6×6` | `ASTC 5×5` / `4×4` | `mipMapsPreserveCoverage=true` for Cutout |
| **Tileable Architecture / Cliff / TerrainLayer** | `512²` (max `1024²`) | `ASTC 6×6` | `ASTC 5×5` | `Repeat`, `anisoLevel=4`, `isReadable=false` |
| **Small / Medium Prop Texture** | `256² – 512²` | `ASTC 6×6` / `8×8` | `ASTC 5×5` | Pack into shared Prop Atlas whenever possible |
| **Raw Artist Source Bloat (`.psd`, `4096²`, `16-bit`)** | **Never ship!** | Convert/copy into `Assets/_AI_Generated/Optimized/Textures/` at `512²–1024²` 8-bit | — | Cuts VRAM & package size by `75%–85%` |

## 3. Pipeline-Specific Mobile Notes

- **Mobile URP:** Render Scale `0.75–0.85`, Forward+ or Forward path, disable unnecessary Depth/Opaque textures unless required by water/refraction, SRP Batcher compatible shaders (`CBUFFER_START(UnityPerMaterial)`), `URP_MobileTerrainAntiTile.shader` & `URP_MobileFoliageCutout.shader`.
- **Mobile BIRP:** Forward Rendering path (`m_DefaultRenderingPath: 1`), `mat.enableInstancing = true` on **100%** of repeated materials, `Nature/Terrain/Standard` (`<= 4` layers, `drawInstanced = true`), keep Post-Processing lightweight (avoid heavy Bloom+AO+SSR stacks on mid-range GPUs), and strip accidental `_ALPHATEST_ON` Cutout from solid rocks/walls on clones.

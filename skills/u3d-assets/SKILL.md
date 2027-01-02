---
name: u3d-assets
description: Step 3 Hybrid 3-Track Asset Factory + Type B Read-Only Library Reuse for Unity 6: Track 1 ARCH_MODULAR (Blender clean sub-meshes + SharedPlates, zero cage bake), Track 2 ORGANIC_SCULPT (Image-to-3D + clean retopo), Track 3 FOLIAGE_CARDS (#FFFFFF cutouts, <=120t Grove). Verified strictly on real Unity renders via AssetStudyTools.
---

# 3-Track Hybrid Asset Factory & Library Reuse (`u3d-assets`)

Executes **Step 3 (`step-03a/b/c-assets-*`)**. Always choose the physical track that matches the asset — NEVER force blind Python high-poly cage baking onto buildings or low-poly cards.

## 0. Type B Priority: Read-Only Library Reuse First
- On existing-library repos (`Assets/ArtResources/`), run `scripts/unity/Checks/IndexAssetLibrary.cs` → query offline via `scripts/python/query_asset_catalog.py`.
- Any source asset with `>= 60%` silhouette/scale match is placed **directly read-only** in Step 4 (zero cloning). Build ONLY verified missing gap assets inside `Assets/_AI_Generated/Maps/<sceneId>/`.

## 1. Track 1 — `ARCH_MODULAR` (Buildings, Gates, Walls, Bridges, Plazas)
- **Method:** Clean Blender 5.2 headless Python modular geometry (`scripts/blender/u3d_blender_lib/{arch_primitives,mesh_ops,lod_export}.py`).
- **Semantic Sub-Mesh Decomposition:** Separate distinct architectural parts (`Plinth`, `Walls`, `Roof`, `Trim/Eaves`, `Doors/Lattice`, `RoofCrest/Plaque`) so each part binds cleanly to its locked **`SharedPlates` Unity material** (`MAT_*`).
- **80/20 SharedPlates + Hero Focal Accents:**
  - `~80%` repeating surfaces (masonry, smooth monolithic curbs, roof tiles, timber lacquer, plaster) use locked `SharedPlates` (`_UseWorldSpaceUV = 1` where stretched). **ZERO blind high-poly cage baking on architecture!**
  - `~20%` Hero Landmark focal accents (`> 8 m` halls/gates) get dedicated crisp `4B/4C` decal/ornament plates (inscribed calligraphy plaque, signature carved lattice/finials, warm gable timber contrast).
- **Export:** 3-LOD FBX (`_LOD0`, `_LOD1`, `_LOD2`) with applied transforms (`+Y` up Unity convention), `<= 6,500t` Hero / `<= 3,800t` Secondary / `<= 250t` modular kit piece.

## 2. Track 2 — `ORGANIC_SCULPT` (Statues, Dragons, Lotus Centerpieces, Ornate Rocks)
- **Method:** **Image-to-3D (`Hunyuan3D` / 3D generator)** from a clean `#FFFFFF` 3/4 concept view → import raw `.glb` into Blender → `highpoly_bake.py` curvature-weighted retopo (`<= 2,600t` LOD0) + clean UV unwrap + `uv_bake.py` texture transfer (white-gutter AO padding, `ao >= 0.38`, tight `cage_extrusion <= 0.025 m`, `nz >= 0.38` normal clamp).
- **Export:** 3-LOD FBX (`_LOD0/_LOD1/_LOD2`). `U3DAssetImportGuard` automatically locks `ModelImporterNormals.Import` + `CalculateMikk` tangents in Unity.

## 3. Track 3 — `FOLIAGE_CARDS` (Trees, Bamboo, Shrubs, Water Lilies, Grass)
- **Cutout Atlases:** Generate botanical clusters on pure `#FFFFFF` (0% wood twigs!) and convert via `image_to_pbr.py --alpha-cutout --chroma-mode white`.
- **Dual-Tier Forest Budget (Mandatory for 350–500+ trees inside 150k mobile tris!):**
  - **Grove Trees (`>= 85%` of forest):** Graceful S-curve trunk + multi-axis spherical-normal crown cards, **`<= 120–240` tris LOD0** (`3` LODs).
  - **Hero Focal Trees (`<= 15%` of forest):** Rich multi-branch landmark trees beside gates/halls (`<= 1,800` tris LOD0).
- **Shader:** Always bind `URP_MobileFoliageCutout` / `BIRP_MobileFoliageCutout` (`VFACE` + sky ambient floor, zero pitch-black clumps).

## 4. Mandatory Real-Unity Study Verification (NEVER Grade on Cycles!)
- Every exported FBX MUST be verified inside Unity via `AssetStudyTools.ImportAndCaptureUnityStudyJson` (invoked automatically by `runner.py` Unity Study Hook using the map's real Sun, ACES Volume & Shared Materials!):
  - Produces `unity-hero-3q.png` (`1280×720` beside `1.70 m` human ref), `unity-turnaround.png` (`1920×1080` 2×2), `unity-lods.png`, and `asset-audit.json` (`passed: true`, `0` errors).
- `qa-asset` Blind QA grades ONLY those real Unity renders (max `2` retries).

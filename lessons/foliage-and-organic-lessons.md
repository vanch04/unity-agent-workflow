# Tier 3 Lessons — Botanical Foliage & Organic Asset Craft (`L-FOL-01..08`)

> On-demand reference for `u3d-foliage-craft` (Stage 2: `L-FOL-01..06`) and `u3d-environment-life` (Slice 3D: `L-FOL-07..08`).

## `L-FOL-01` — Pure-White `#FFFFFF` Cutout De-Matting, Style Anchors & `mipMapsPreserveCoverage`
- **Cause:** Saturated `#0848D8` blue screens bounce cyan ambient spill onto green/warm leaves; omitting real project Style Anchor textures causes cartoon style drift; forgetting white un-premultiplication leaves 1 px pale rims; and `mipMapsPreserveCoverage = false` thins canopies at mid-distance.
- **Fix:** Attach 1–2 project Style Anchor textures from `art-direction.md` and generate 2×2 foliage/grass cutouts (`Template 4D`) on **solid flat `#FFFFFF`** (`>= 6%` margin; reserve `#0848D8` strictly for pure-white snow/cloud sprites). Bake via `image_to_pbr.py --alpha-cutout --chroma-mode white --bg-tolerance 24 --dilate-px 18 [--seat-bottom]` (shifts `_D`, `_N`, and `_M` together), verify zero halo on 3 dark/warm backgrounds, inset quadrant UVs `2.5%`, and lock `mipMapsPreserveCoverage = true` + ASTC `6×6` via `AssetStudyTools.ConfigurePbrTextureSetJson(..., isCutout: true)`.
- **Check:** 3-background audit shows zero halo even on dark charcoal, and `OverviewIso` retains crisp canopy density.

## `L-FOL-02` — Continuous Leader Trunk, Tapered Closed Tips & Core-Embedded Roots
- **Cause:** Chopping the main trunk flat at the primary fork, leaving open branch pipe ends, or offsetting root spurs outside the trunk exterior.
- **Fix:** Continue the main trunk smoothly to the crown apex, cap every branch tip to a closed `4–6 mm` point, originate root spurs inside the trunk core, and extend a `-0.45 m` subterranean skirt.
- **Check:** Root and fork close-ups show flared grounded roots and zero blunt open cylinders.

## `L-FOL-03` — Volumetric Multi-Axis Canopy Clusters Over Tangential Shell Slivers
- **Cause:** Orienting all foliage cards tangentially outward with deep bowl curvature turns equatorial cards edge-on into curved slivers in `TopDown` and side views.
- **Fix:** Place mutually-angled clusters at branch tips: 1 upward horizontal crown cap (`pitch ~62°`) + 2 crossed upright-tilted sprays (`pitch ~22°`, `110°–130°` apart) with gentle pillow curvature (`~0.07`).
- **Check:** `TopDown` and crown close-ups read as airy volumetric foliage clouds with zero curved slivers.

## `L-FOL-04` — Spherical Crown Normals (`85–90%`) & UPM Foliage Shader
- **Cause:** Stock Lit shaders use flat per-card face normals (creating dark intersecting X-seams), ignore Vertex AO, lack backlit translucency, and miss wind-synced `ShadowCaster`.
- **Fix:** Bake `85%–90%` outward ellipsoidal crown normals (`recalcNormals: false`) + Vertex Color (`RGB` inner-crown AO → sunlit tips; `A` wind flutter `0..1`). Bind `URP_MobileFoliageCutout.shader` or `BIRP_MobileFoliageCutout.shader` from `com.vanch.u3d-workflow.{urp,birp}`.
- **Check:** Crown close-ups show smooth light wrap with zero dark X-card seams or detached shadows.

## `L-FOL-05` — Expressive S-Curve Boughs Over Rigid Broomstick V-Sticks
- **Cause:** Straight boughs shooting up at identical `45°` angles from a single fork height read as mechanical.
- **Fix:** Stagger primary bough heights along the trunk (`t ≈ 0.40..0.68`) and sweep each bough outward horizontally with perpendicular 3D S-bend curvature before rising toward the crown edge.
- **Check:** `Front`, `Side`, and `Iso` turnarounds show natural expressive silhouettes from 360°.

## `L-FOL-06` — Dual-Tier `Hero` + `Grove` Forest Prefabs Sharing ONE Atlas
- **Cause:** Spawning 300–500 copies of a `2,000`-tri Hero tree blows past the `150,000`-tri Mobile scene budget even though the isolated Study Scene passed.
- **Fix:** Emit two weight tiers sharing the exact same PBR atlas & material (`0` extra draw calls/VRAM): `PF_<Tree>_Hero` (`1,200–2,600` LOD0 for `5–25` focal landmarks) and `PF_<Tree>_Grove` (`260–420` LOD0, `120–180` LOD1, `28–48` LOD2 shadows OFF for `300–500` forest trees).
- **Check:** `AuditMobileBudget.RunJson` passes on both the Study Scene and full-forest Region Scene.

## `L-FOL-07` — Multi-Hue Forest Silhouettes, 3-Tier Scale/Tilt & Ecological Ground Dressing
- **Cause:** Repeating one tree prefab at `0°` vertical tilt with one flat canopy tint makes forests look synthetic, while uniform ground scattering looks like salt-and-pepper noise.
- **Fix:** Combine 4–6 silhouettes (including `~35%` lightweight saplings) across 2–4 subtle hue-shifted leaf materials, spread scales across **Mother (`1.15–1.45×`) → Mid (`0.82–1.18×`) → Young (`0.60–0.90×`)** with organic trunk lean (`±4–5.5°`), and anchor lightweight shrubs/ferns/flowers/stepping stones strictly around tree root skirts, wall/fence footings, walkway rims, and sunlit clearing pockets.
- **Check:** Overview shows varied canopy rhythm and natural grounded clusters along roots, walls, and edges.

## `L-FOL-08` — Anchor-Driven Grass Composition, `_TerrainColorMap` Blending & Blend Self-QA
- **Cause:** Unity 6 defaults `detailScatterMode` to `CoverageMode` (hiding low densities); ortho cameras exceed default `detailObjectDistance = 80 m`; legacy BIRP `GrassBillboard` doubles brightness (`× 2.0`) and shears monotonically; and Perlin-only grass placement ignores walls, roots, shorelines, and walkways.
- **Fix:**
  1. **3-Tier Sourcing + GPU-Instanced 3D Blended Tufts:** Prioritize read-only library 3D flora (`useInstancing = true`) paired with white-BG de-matted 3-crossed 3D tufts (`~24` tris) using `URP_MobileTerrainGrassBlended.shader` (`com.vanch.u3d-workflow.urp`) or `BIRP_MobileTerrainGrassBlended.shader` (`com.vanch.u3d-workflow.birp`) bound to the baked `_TerrainColorMap`.
  2. **Biome-Agnostic Ecological Anchoring (`anchoredPct >= 85%`):** Scan live scene anchors and assign each flora type a clear ecological niche matched to the project's biome — e.g., **shade/crevice flora** tucked against wall/building footings, boulders, and canopy trunks; **littoral/bank reeds** along shorelines strictly above water datum; **verge meadow grass** framing groves, fences, and plaza curbs while keeping active paths/yards open; **accent blossoms/groundcover** in curated courtyard/garden vignettes; and **untamed scrub** outside perimeter boundaries. Keep `>= 0.7 m` clearance around props/woodpiles.
  3. **Unity 6 Settings & Quantitative Self-QA:** Set `DetailScatterMode.InstanceCountMode`, raise `detailObjectDistance = QualitySettings.terrainDetailDistance > orthoCamDist`, and pass `verify_terrain_grass_blend.py` (`OFF vs ON` close-ups: `|meanLumaDelta| <= 18`, `meanHueDeltaDeg <= 18°`, `clashPixelPct <= 8%`).
- **Check:** `verify_terrain_grass_blend.py` passes with `anchoredPct >= 85%` and seamless root-to-terrain shading.

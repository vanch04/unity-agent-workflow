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

## `L-FOL-08` — Domain-Warped Ecological Grass Clumping, Unity 6 URP `DetailRenderMode.Grass` & Self-QA
- **Cause:** Unity 6 defaults `detailScatterMode` to `CoverageMode`; custom URP grass with `useInstancing = true` explodes radially around world `(0,0,0)`; setting `useInstancing = false` while keeping `DetailRenderMode.VertexLit` makes Unity `6000.7.1f1` URP substitute opaque `Hidden/TerrainEngine/Details/UniversalPipeline/Vertexlit` (solid white cutout cards); and radial painting creates artificial circular trunk "donuts" and uniform shoreline ribbons.
- **Fix:**
  1. **Unity 6.x URP vs. BIRP Grass Contract:** Author 3-crossed 3D grass tufts in **Blender** (`~24` tris FBX, white-BG de-matted). On **Unity 6.x URP Terrain Details**, ALWAYS set **`DetailPrototype.renderMode = DetailRenderMode.Grass`** AND **`DetailPrototype.useInstancing = false`** (URP's built-in `WavingDoublePass` drives `_MainTex` + calibrated `healthyColor`/`dryColor` cleanly; never `VertexLit` with `useInstancing = false`, never `useInstancing = true` without procedural instancing). Use `URP/BIRP_MobileTerrainGrassBlended.shader` + baked `_TerrainColorMap` on **BIRP Terrain Details** or **placed/instanced URP grass prefabs**. Pad boardwalk/bridge exclusions `>= 0.55 m` and live decks `>= 0.45 m`.
  2. **Domain-Warped Multi-Octave FBM Ecological Clumping (`anchoredPct >= 85%`):** Modulate live scene anchors (roots, boulders, boardwalk/building footings, water banks) with domain-warped FBM noise (`macro patch × micro cluster × edge feather`) so patches drift organically from dense tall cores -> medium skirts -> sparse stray blades. Break littoral reeds into alternating tussock pockets (`1.1–1.65 m`) with open sightline gaps; scatter wildflowers in loose sunlit drifts (`0.65×–1.45×` scale variance).
  3. **Unity 6 Settings & Quantitative Self-QA:** Set `DetailScatterMode.InstanceCountMode`, raise `detailObjectDistance = QualitySettings.terrainDetailDistance > orthoCamDist`, and pass `verify_terrain_grass_blend.py` (`|meanLumaDelta| <= 18`, `meanHueDeltaDeg <= 18°`, `clashPixelPct <= 8%`).
- **Check:** Stress camera `(0,0,0)` + under-bridge + heatmap show zero starburst, zero white opaque cards, zero pierced planks, organic FBM clusters (`anchoredPct >= 85%`), and `verify_terrain_grass_blend.py` PASS.

## `L-FOL-09` — Pure-Leaf Cutout Purity & Archetype Silhouette Integrity
- **Cause:** Baking woody brown twigs onto foliage cards causes twigs to point upside-down when cards flip for weeping/drooping drapes; straight-cut sprite tops turn weeping trees into flat-topped mops; flat separated horizontal discs turn conifers into stacked pancakes; and blunt cylinder trunks look pasted onto terrain.
- **Fix:** Keep canopy cutout atlases **100% pure foliage (`0%` baked woody twigs)** — model structural branches in 3D wood geometry only. Enforce silhouette rules per archetype: weeping drapes use **rounded organic dome tops (`flatTopBand <= 4%`)**; conifers use **overlapping downward-sloping conical bough tiers** (no empty disc gaps) clustered organically (`0.78×–1.45×`, never evenly spaced chess pawns); bamboo culms use **gentle outward parabolic arch** with muted jade harmony; and every tree/cluster has a **flared root base** seated cleanly into terrain.
- **Check:** Studio 5-species lineup and 3-background cutout audit confirm `0%` twigs, `0%` halo, rounded weeping crowns, continuous conifer cones, and grounded flared roots.

# Tier 3 Lessons — Botanical Foliage & Organic Asset Craft

> Read before authoring trees, blossoms, shrubs, or organic flora (`u3d-foliage-craft` / `u3d-asset-generation`). Keep entries crisp (`<= 12 KB` total).

---

## `L-FOL-01` — Pure-White `#FFFFFF` Cutout De-Matting, Style Anchors & `mipMapsPreserveCoverage`
- **Symptom:** Foliage/grass cards show cyan/blue ambient color spill, pale halo rims around fine blades/ferns, cartoon style mismatch vs `ArtResources`, floating grass roots, or crowns thinning out at mid-distance mipmaps.
- **Root Cause:** Generating green/warm botanical cutouts on saturated `#0848D8` blue screen causes AI generators to bounce cyan-blue ambient light onto every leaf and bleed blue into semi-transparent tips; omitting project Style Anchor reference images causes style drift; forgetting white un-premultiplication (`C_fg = (C_obs - (1-a)*255)/a`) leaves 1px pale rims; and leaving `mipMapsPreserveCoverage = false` fades alpha-tested silhouettes.
- **Proven Fix:** Attach **1–2 real project `ArtResources` Style Anchor textures** from `art-direction.md` and generate 2×2 botanical sprays/grass cards (`Template 4D`) on **PURE SOLID FLAT WHITE `#FFFFFF`** (`>= 6%` margin; reserve `#0848D8` strictly for rare pure-white snow/cloud sprites). Extract RGBA via `image_to_pbr.py --alpha-cutout --chroma-mode white --bg-tolerance 24 --alpha-feather 108 --dilate-px 18` (+ `--seat-bottom` for Terrain Detail grass so bases sit flush at `V = 0`!). Verify zero halo on **3 backgrounds** (dark forest green, warm dirt brown, dark charcoal slate); inset quadrant UVs `2.5%`; set `ti.alphaIsTransparency = true`, **`ti.mipMapsPreserveCoverage = true`**, `ti.alphaTestReferenceValue = 0.42f`, and ASTC `6×6` in Unity.
- **Regression Check:** 3-background audit sheet shows `0` white/blue rim halo even on dark slate `#2A2E32`, blades match project texture DNA 1:1, and `OverviewIso` retains full crisp foliage volume.

## `L-FOL-02` — Continuous Leader Trunk, Tapered Closed Branch Tips & Core-Embedded Root Spurs
- **Symptom:** Close-ups of branch forks reveal a flat chopped-off main trunk cylinder dead-ending between boughs, open blunt branch pipes poking out of foliage, or root spurs looking pasted onto the trunk exterior.
- **Root Cause:** Ending the trunk spline at the primary fork (`Y = 2.2 m`), leaving cylindrical branch tips open (`rEnd = 0.04 m`), and offsetting root spur origins outside the trunk cylinder.
- **Proven Fix:** Continue the main trunk spline seamlessly all the way to the crown apex (`Y = 4.6 m`, tapering to `0.006 m`), append a closed pointed tip cap (`0.004–0.006 m`) to **every** branch tube, originate buttress root spurs deep inside the trunk center (`(0, 0.40, 0)`), and extend a `-0.45 m` underground terrain skirt.
- **Regression Check:** `JunctionA_Roots` shows smoothly flared grounded roots; `JunctionB_Forks` & `JunctionC_Blossoms` show zero blunt chopped cylinder ends anywhere.

## `L-FOL-03` — Volumetric Multi-Axis Canopy Clusters vs. Tangential Shell Banana Slivers
- **Symptom:** Trees look fine from one oblique angle, but `TopDown` and outer crown edges show ugly curved ribbon/banana-sliver cards viewed edge-on.
- **Root Cause:** Orienting all foliage cards tangentially outward (`LookRotation(radialOut)`) with deep bowl curvature (`0.14`) turns equatorial cards strictly edge-on from above and from grazing side views.
- **Proven Fix:** At every branch tip, place a mutually-angled volumetric cluster: **1 upward-facing horizontal crown cap (`pitch ~62°`, radial rosette quadrant)** + **2 crossed upright-tilted sprays (`pitch ~22°`, `110°–130°` yaw apart)** with gentle pillow curvature (`0.07`).
- **Regression Check:** `TopDown` and `JunctionD_Crown` show lush, full, airy volumetric blossom/leaf clouds with ZERO curved edge-on slivers.

## `L-FOL-04` — Spherical Crown Normals (`85%`) & Custom URP Foliage Shader (AO + Translucency + Synced Wind)
- **Symptom:** Intersecting foliage cards show harsh dark-vs-bright X-seams, shadows look muddy black/purple, or wind shadows detach from swaying leaves.
- **Root Cause:** Stock `Universal Render Pipeline/Lit` uses flat per-card face normals, ignores `Mesh.colors` vertex AO, lacks soft backlit translucency, and has no wind-synced `ShadowCaster`.
- **Proven Fix:** Blend `85%` outward ellipsoidal crown normals (`recalcNormals: false` during mesh bake!) with Vertex Color (`RGB` = warm inner-crown AO → bright sunlit tips, `A` = `0` at stem → `1` at petal tips). Bind `URP/BIRP_MobileFoliageCutout.shader` from `com.vanch.u3d-workflow.{urp,birp}` (SRP Batcher + GPU Instancing + soft half-Lambert wrap + backlit translucency + deterministic `WorldClock` wind synchronized identically across main & shadow passes).
- **Regression Check:** `JunctionD_Crown` shows buttery-smooth volumetric light wrap across the entire canopy with `0` dark X-card seams and `0` console/shader errors.

## `L-FOL-05` — Expressive S-Curve Boughs Over Rigid Broomstick V-Sticks
- **Symptom:** Trees look stiff, mechanical, and "broom-like" compared to hand-crafted reference art.
- **Root Cause:** Straight linear boughs shooting up at identical `45°` V-angles from one height.
- **Proven Fix:** Stagger primary bough attachment heights along the trunk (`t = 0.40..0.68`), sweep each bough outward horizontally first (`rise * 0.22`) with perpendicular lateral S-bend offset before curving upward toward the outer crown.
- **Regression Check:** `Front`, `Side`, and `Iso` turnaround lineup reads as an organic, expressive natural silhouette from all 360°.

## `L-FOL-06` — Dual-Tier `Hero` vs. `Grove` Forest Prefabs Sharing ONE Atlas & Material
- **Symptom:** A `2,500`-tri Hero Tree passes its isolated Study Scene (`2.5k / 150k`), but spawning `300–500` copies across a mountain forest pushes `AuditMobileBudget` static LOD0 sum past `800k > 150k`!
- **Root Cause:** Using the Hero close-up tree prefab (`1,500–2,600 tris`) for hundreds of mass-instanced background forest trees.
- **Proven Fix:** Always emit **2 Prefab weight tiers sharing the EXACT SAME botanical PBR atlas & material (`0` extra Draw Calls / VRAM)**:
  - **`PF_<Tree>_Hero` (`1,400–2,500 tris` LOD0):** `10–25` focal landmark trees beside gates, plazas, bridges.
  - **`PF_<Tree>_Grove` (`260–380 tris` LOD0, `120–160` LOD1, `28–48` LOD2 shadows OFF):** Lean 1-level forked trunk (`~90–110 tris`) + `24–32` volumetric crossed V-folded cards (`~170–240 tris`) — `500` forest trees fit cleanly inside `<= 150,000` total scene LOD0 tris while looking cohesive with Hero trees!
- **Regression Check:** `AuditMobileBudget.RunJson` returns **`passed: true`** on BOTH the isolated Study Scene AND the full 500-tree Region Scene!

## `L-FOL-07` — Multi-Hue Forest Silhouettes, 3-Tier Scale/Tilt & 4-Zone Ecological Ground Dressing
- **Symptom:** Forests look monotonous and plastic (one repeating tree prefab, one flat green canopy hue, identical vertical `0°` trunks like soldiers), while ground meadows/walls/fences feel bare with zero grass tufts, flowers, shrubs, or stepping stones.
- **Root Cause:** Instancing 70%+ of woodland trees from a single grove prefab in a narrow scale band (`0.85–1.15`) at `pitch=roll=0°` with one leaf material, and skipping lightweight `38–237`-tri ground details (`GrassFlowers`, low shrubs) or scattering them uniformly like random noise.
- **Proven Fix:**
  1. **5-Hue Multi-Silhouette Canopy Palette:** Clone 2–3 subtle hue-shifted leaf materials (`SpringLime` `-0.020` hue sunlit lime-green, `DeepJade` shaded emerald, plus biome accents like `Autumn` orange / `Peach` pink) across 4–6 distinct silhouettes (towering Mother umbrella, wide Spreading, mid Grove, and `~35%` lightweight `450–500`-tri Saplings — freeing `30k+` tris for ground details!).
  2. **3-Tier Scale Hierarchy & Organic Lean:** Spread scales across **Mother (`1.15–1.45×`) → Mid (`0.82–1.18×`) → Young (`0.60–0.90×`)**, vary crown aspect slightly (`±12%` XZ vs Y), and apply organic trunk lean (`±4–5.5°` X/Z pitch/roll + `0–360°` yaw).
  3. **4-Zone Ecological Ground Dressing ("Mother → Child"):** Anchor `300–450` GPU-instanced `38–237`-tri shrubs, ferns, plantains, dandelions, flowering clover & flat stepping stones strictly to **(1) Tree root skirts, (2) Stone wall & bamboo fence footings (both sides), (3) Cottage gate walkways & plaza grass rims, and (4) Sunlit meadow wildflower pockets** — never uniform salt-and-pepper noise!
- **Regression Check:** Overview shows rich multi-tone canopy rhythm with zero stiff identical trees; close-ups show wildflowers/ferns/shrubs hugging roots, walls, and fences while staying inside `AuditMobileBudget` (`0` uninstanced materials).

## `L-FOL-08` — Anchor-Driven Intentional Grass Composition, Terrain-Color Blending & Blend Self-QA
- **Symptom:** Terrain Detail grass is invisible in Unity 6 (`CoverageMode`), glows bright neon-cream in BIRP (`BillboardWavingDoublePass` `× 2.0 DOUBLE`), feels pasted onto terrain with mismatched hue/value, or scatters like random Perlin polka-dots with no ecological intent per species.
- **Root Cause:** (1) Unity 6 defaults `detailScatterMode` to `CoverageMode` (`0..255`); (2) Ortho isometric cameras (`140–260 m`) exceed default `detailObjectDistance = 80 m`; (3) Legacy BIRP `GrassBillboard` doubles brightness (`× 2.0`) and shears monotonically `+X` under wind; (4) Painting pure Perlin noise ignores actual walls, fences, trees, cherry groves, boulders, and shoreline; (5) Skipping automated Terrain-to-Grass chromatic blend verification.
- **Proven Fix:**
  1. **3-Tier Sourcing + GPU-Instanced 3D Terrain-Blended Meshes:** Prioritize ALL read-only `ArtResources` 3D flora (`Clover`, `Dandelion`, `Lactuca`, `Plantain`, `VertexLit` + `useInstancing = true`) paired with Tier-2 white-BG de-matted grass/sedge/fern cards mounted on **3-crossed 3D tufts (`24` tris)** using `URP_MobileTerrainGrassBlended.shader` (`com.vanch.u3d-workflow.urp`, `UniversalFragmentPBR` + `DepthNormals`) or `BIRP_MobileTerrainGrassBlended.shader` (`com.vanch.u3d-workflow.birp`, `surf Standard fullforwardshadows`) + Photometric Ratio Transfer from `_TerrainColorMap` (zero BIRP `× 2.0` glow, 1:1 root blend!).
  2. **Anchor-Driven Intentional Composition (`anchoredPct >= 85%`, ZERO Random Perlin Polka-Dots!):** Scan live scene anchors and give EVERY species one clear storytelling role: **(a) Ferns & Plantain** strictly in structural crevices/shade (`< 1.9 m` of stone walls, building backs, boulders, mother trees, shrine gardens); **(b) Dry Sedge/Reeds** strictly along littoral shoreline banks (`wy >= waterY + 0.56 m`) & dry wall-road pinches; **(c) Meadow Grass & Clover** as transitional framing skirts around groves, walls, fences & plaza curbs (keeping village paths/yards `55–65%` clean); **(d) Wildflowers/Dandelions/Pink Clover** strictly in curated vignettes (cottage bamboo fences, beneath pink cherry-blossom groves, focal gardens); **(e) Wild `Lactuca`** strictly outside village walls in untamed wilderness! Keep `>= 0.7 m` core clearance around woodpiles/props.
  3. **Unity 6 Settings & Quantitative Blend Self-QA (`L-TER-08`):** Set `DetailScatterMode.InstanceCountMode`, raise `ter.detailObjectDistance = QualitySettings.terrainDetailDistance > orthoCamDist`, save `qa-grass-species-intent-map.png`, and PASS `<kit>/scripts/python/verify_terrain_grass_blend.py` on paired `OFF vs ON` close-ups (`|meanLumaDelta| <= 18`, `meanHueDeltaDeg <= 18°`, `clashPixelPct <= 8%`)!
- **Regression Check:** `verify_terrain_grass_blend.py` returns **`passed: true`** + `anchoredPct >= 90%`; close-ups show zero root seams, zero random blobs in walkways, and clear storytelling intent per species.

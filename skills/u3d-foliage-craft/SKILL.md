---
name: u3d-foliage-craft
description: "Specialized Stage 2 organic & foliage asset skill (paired with u3d-asset-generation): style-aware trees/shrubs, pure-white #FFFFFF de-matted botanical cutout atlases (Template 4D + image_to_pbr --alpha-cutout --chroma-mode white), S-curve continuous-leader trunks, volumetric multi-axis crown cards, spherical crown normals, URP/BIRP foliage shaders, and Hero vs. Grove mobile budgets."
---

# Botanical Foliage & Organic Tree Craft (Stage 2 Specialized Skill)

Author AAA-mobile trees, blossoms, shrubs, and organic flora inside [u3d-asset-generation](../u3d-asset-generation/SKILL.md) with **ZERO procedural dot-blob placeholders**, **ZERO mipmap halos**, **ZERO Top-Down banana-sliver cards**, and **strict full-forest Mobile budgets**.

Read `<project>/docs/art-direction.md`, [foliage-and-organic-lessons.md](../../lessons/foliage-and-organic-lessons.md) (`L-FOL-01..06` for Stage 2 asset craft; `L-FOL-07..08` run in `Slice 3D` via `u3d-environment-life`), and `Template 4D` in [AI_REF_PROMPT_TEMPLATES.md](../../docs/AI_REF_PROMPT_TEMPLATES.md) before authoring any tree/grass asset.

## 1. Style-Aware Foliage Mode (Driven by `art-direction.md`)

- **`semi_realistic_pbr` / `wuxia_jx3d_signature` / `handpainted_stylized`:** 2×2 **Botanical Cutout Atlas** on **pure solid flat white `#FFFFFF`** (`Template 4D`, style-anchored to real project textures from `art-direction.md`) + tileable fissured bark PBR + `URP_MobileFoliageCutout.shader` / `BIRP_MobileFoliageCutout.shader` (`Spherical Normals + Vertex AO + Translucency + Wind`).
- **`anime_cel_toon`:** Soft cloud-puff leaf clusters (`Template 4D` painted clumps) + `95%` Spherical Crown Normals + 2–3 band Cel shader.
- **`lowpoly_flat_minimal`:** Faceted icosahedron/polyhedral canopy volumes (`60–220 tris` Hero, `24–80 tris` Grove) with Vertex Color vertical gradients — zero alpha-cutout overdraw.

## 2. Six Mandatory Organic & Botanical Craft Laws (`L-FOL-01..06`)

1. **Zero-Halo White-BG De-Matting & Mip Coverage (`L-FOL-01`):** Generate 2×2 botanical sprays/grass cards (`Template 4D`) on **PURE SOLID FLAT WHITE `#FFFFFF`** (zero cyan/blue ambient bounce light! Attach 1–2 project Style Anchor textures from `art-direction.md`; reserve `#0848D8` strictly for rare pure-white snow/cloud sprites). Keep `>= 6%` margin between quadrants; extract RGBA via `image_to_pbr.py --alpha-cutout --chroma-mode white --bg-tolerance 24 --alpha-feather 108 --dilate-px 18` (+ `--seat-bottom` for Terrain Detail grass); inset card UVs `2.5%` (`0.025..0.475`); verify `0` halo on dark green, brown, AND dark slate audit rows; enable **`ti.mipMapsPreserveCoverage = true`** + ASTC `6×6` in Unity!
2. **Continuous Leader Trunk, Tapered Closed Tips & Embedded Roots (`L-FOL-02`):** Never terminate the main trunk as a flat cut cylinder between boughs, and never leave open pipe ends on branches! Continue the main trunk as one continuous sinuous leader to the crown apex, cap every branch tip to a `0.004–0.006 m` point, start buttress root spurs **deep inside the trunk core** (`origin = (0, 0.4, 0)`), and extend a `-0.45 m` underground root skirt.
3. **Volumetric Multi-Axis Clusters — Zero Edge-On Slivers (`L-FOL-03`):** Never orient all canopy cards tangentially to a sphere (creates thin curved banana slivers in `TopDown` and side silhouettes!). At every branch tip, place a **mutually-angled cluster** combining **1 upward-facing horizontal cap (`pitch ~62°`, radial rosette quadrant)** + **2 crossed upright-tilted sprays (`pitch ~22°`, `110°–130°` apart)** using gentle pillow curvature (`0.07`, not `0.14`).
4. **Spherical Crown Normals & Custom URP/BIRP Foliage Shader (`L-FOL-04`):** Bake **`85%–90%` outward ellipsoidal crown normals** (`recalcNormals: false`!) and Vertex Color (`RGB` = inner-crown AO to sunlit crown tip, `A` = `0` at stem to `1` at petal tip). Bind `URP_MobileFoliageCutout.shader` (URP) or `BIRP_MobileFoliageCutout.shader` (BIRP) from `<kit>/packages/` or `<kit>/scripts/unity/Templates/` (GPU Instancing + soft wrap lighting + backlit translucency + wind sway synced across main & shadow passes).
5. **Organic S-Curve Boughs — Never Broomstick V-Sticks (`L-FOL-05`):** Arch primary boughs outward horizontally first before curving gracefully upward in two perpendicular planes, matching the `Front/Side/TopDown` turnaround silhouette.
6. **Dual-Tier `Hero` vs. `Grove` Prefabs Sharing ONE Atlas (`L-FOL-06`):** Always evaluate full-scene tree count BEFORE choosing one single LOD0 mesh! Share the **exact same PBR atlas & material (`0` extra draw calls/VRAM)** across two Prefab weight tiers:
   - **`PF_<Tree>_Hero` (`1,200–2,600 tris` LOD0):** Full 3-level branch skeleton + dense bent cards — place `5–25` focal trees near gates, bridges, courtyards.
   - **`PF_<Tree>_Grove` (`260–420 tris` LOD0, `120–180` LOD1, `28–48` LOD2 shadows OFF):** Lean 1-level forked trunk (`~90–120 tris`) + `24–34` volumetric crossed 4-tri V-folded cards (`~170–260 tris`) — supports `300–500` forest trees comfortably inside the `150,000` Mobile scene LOD0 budget!

## 3. Organic 4-Junction Self-Audit (`Step 8` Before `HC-2`)

In `<Name>_Study.unity` beside `PF_Ref_Human170`, capture `1280×720 (16:9)` `Front / Side / Iso / TopDown` + **4 zoomed organic junctions**: **(A)** Root Flare & `Y=0` Grounding, **(B)** Trunk-to-Bough Forks & Continuous Leader, **(C)** Blossom/Leaf Cutout Edge & Halo Check, **(D)** Upper Crown Silhouette & Lighting Wrap — plus `AuditMobileBudget` on BOTH the Study Scene AND the live full-forest Region Scene!

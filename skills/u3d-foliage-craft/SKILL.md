---
name: u3d-foliage-craft
description: "Specialized Stage 2 organic & foliage asset skill (paired with u3d-asset-generation): style-aware trees/shrubs, pure-white #FFFFFF de-matted botanical cutout atlases (Template 4D + image_to_pbr --alpha-cutout --chroma-mode white), S-curve continuous-leader trunks, volumetric multi-axis crown cards, spherical crown normals, URP/BIRP foliage shaders, and Hero vs. Grove mobile budgets."
---

# Botanical Foliage & Organic Tree Craft (`Stage 2`)

Author mobile-ready trees, blossoms, shrubs, and grass cards inside [u3d-asset-generation](../u3d-asset-generation/SKILL.md) with crisp mipmap-safe silhouettes, volumetric crowns, and scene-scale budgets.

Read `<project>/docs/art-direction.md`, `Template 4D` in [AI_REF_PROMPT_TEMPLATES.md](../../docs/AI_REF_PROMPT_TEMPLATES.md), and consult [foliage-and-organic-lessons.md](../../lessons/foliage-and-organic-lessons.md) (`L-FOL-01..06`; `Slice 3D` scattering uses `u3d-environment-life`).

## 1. Style-Aware Foliage Mode

- **PBR / Wuxia / Hand-Painted / Ink-Wash:** 2×2 pure-white `#FFFFFF` botanical cutout atlas (`Template 4D`, style-anchored to project textures) + tileable bark PBR + `URP/BIRP_MobileFoliageCutout.shader` (`com.vanch.u3d-workflow.{urp,birp}`).
- **`anime_cel_toon`:** Soft painted leaf clusters + `95%` spherical crown normals + 2–3 band Cel shading.
- **`lowpoly_flat_minimal`:** Faceted polyhedral canopy volumes (`60–220` Hero / `24–80` Grove) with Vertex Color vertical gradients (zero alpha overdraw).

## 2. Six Botanical Craft Principles (`L-FOL-01..06`)

1. **Zero-Halo White-BG Cutout (`L-FOL-01`):** Generate `Template 4D` on solid flat `#FFFFFF` (`>= 6%` quadrant margin), bake via `image_to_pbr.py --alpha-cutout --chroma-mode white --bg-tolerance 24 --dilate-px 18 [--seat-bottom]`, inset card UVs `2.5%`, audit on 3 dark/warm backgrounds, and lock `mipMapsPreserveCoverage = true` + ASTC `6×6` via `AssetStudyTools.ConfigurePbrTextureSetJson(..., isCutout: true)`.
2. **Continuous Leader Trunk & Embedded Roots (`L-FOL-02`):** Continue the main trunk smoothly to the crown apex, taper/cap every branch tip to a closed point (`4–6 mm`), embed root spurs inside the trunk core, and extend a `-0.45 m` underground skirt.
3. **Volumetric Multi-Axis Clusters (`L-FOL-03`):** Avoid all-tangential spherical shells (which create edge-on slivers in `TopDown`). Combine an upward horizontal crown cap (`pitch ~62°`) with 2 crossed upright-tilted sprays (`pitch ~22°`, `110°–130°` apart) and gentle pillow curvature (`~0.07`).
4. **Spherical Crown Normals & UPM Foliage Shader (`L-FOL-04`):** Bake `85%–90%` outward ellipsoidal crown normals (`recalcNormals: false`) + Vertex Color (`RGB` inner-crown AO → bright tips; `A` wind flutter `0` stem → `1` tip). Bind `URP/BIRP_MobileFoliageCutout.shader` from `com.vanch.u3d-workflow.{urp,birp}`.
5. **Expressive S-Curve Boughs (`L-FOL-05`):** Stagger bough heights along the trunk and sweep branches outward horizontally before curving upward in 3D, matching the turnaround silhouette.
6. **Dual-Tier `Hero` + `Grove` Sharing ONE Atlas (`L-FOL-06`):** Emit two weight tiers sharing the exact same PBR atlas & material (`0` extra draw calls): **`PF_<Tree>_Hero`** (`1,200–2,600 tris` LOD0 for `5–25` focal spots) and **`PF_<Tree>_Grove`** (`260–420` LOD0, `120–180` LOD1, `28–48` LOD2 shadows OFF for `300–500` forest instances).

## 3. Step 8 Verification

Run `AssetStudyTools.AuditPrefabGeometryJson` + `CaptureStudySheetJson` (checking roots, trunk forks, cutout halo, crown wrap, and `-low` underside) plus `AuditMobileBudget` on both the Study Scene and full-forest Region Scene before `HC-2`.

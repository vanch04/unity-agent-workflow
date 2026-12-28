---
name: u3d-foliage-craft
description: "Specialized Stage 2 organic & foliage asset skill (paired with u3d-asset-generation): style-aware trees/shrubs, pure-white #FFFFFF de-matted botanical cutout atlases (Template 4D + image_to_pbr --alpha-cutout --chroma-mode white), S-curve continuous-leader trunks, volumetric multi-axis crown cards, spherical crown normals, URP/BIRP foliage shaders, and Hero vs. Grove mobile budgets."
---

# Botanical Foliage & Organic Tree Craft (`Stage 2`)

Author mobile-ready trees, blossoms, shrubs, and grass cards inside [u3d-asset-generation](../u3d-asset-generation/SKILL.md) with crisp mipmap-safe silhouettes, volumetric crowns, and scene-scale budgets.

Read `<project>/docs/art-direction.md`, `Template 4D` in [AI_REF_PROMPT_TEMPLATES.md](../../docs/AI_REF_PROMPT_TEMPLATES.md), and consult [foliage-and-organic-lessons.md](../../lessons/foliage-and-organic-lessons.md) (`L-FOL-01..09`; `L-FOL-07..08` cover `Slice 3D` multi-hue forest scattering, `FloraAndTerrainTools.cs` Domain-Warped grass, and `ShadowCaster`-synced wind).

## 1. Blender-Only Foliage & Style Mode

- **100% Blender-Only Meshes:** Author all tree trunks, flared roots, S-curve boughs, volumetric canopy card clusters, shrubs, and 3-crossed grass tufts in **Blender 5.2 headless Python** and export 3-LOD `.fbx` (with baked spherical crown normals & vertex-color AO/wind weights). Do NOT generate foliage meshes in C#.
- **PBR / Wuxia / Hand-Painted / Ink-Wash:** 2×2 pure-white `#FFFFFF` **pure-leaf (`0%` woody twigs)** botanical cutout atlas (`Template 4D`, style-anchored to project textures) + tileable bark PBR + `URP/BIRP_MobileFoliageCutout.shader` (`com.vanch.u3d-workflow.{urp,birp}`).
- **`anime_cel_toon` / `lowpoly_flat_minimal`:** Soft painted clusters (`95%` spherical normals) or faceted polyhedral volumes (`60–220` Hero / `24–80` Grove) with Vertex Color vertical gradients.

## 2. Botanical Craft Principles (`L-FOL-01..06`, `L-FOL-09`)

1. **Zero-Halo & `0%`-Twig Cutout Purity (`L-FOL-01`, `L-FOL-09`):** Generate `Template 4D` on solid flat `#FFFFFF` (`>= 6%` margin) with **100% pure foliage (`0%` baked woody twigs)** — model branches in 3D wood only. Bake via `image_to_pbr.py --alpha-cutout --chroma-mode white --bg-tolerance 24 --dilate-px 18 [--seat-bottom]`, inset UVs `2.5%`, audit on 3 backgrounds, and lock `mipMapsPreserveCoverage = true` + ASTC `6×6`.
2. **Continuous Leader Trunk, S-Curve Boughs & Flared Roots (`L-FOL-02`, `L-FOL-05`):** Continue trunk smoothly to crown apex, stagger expressive 3D S-curve boughs, cap every tip closed (`4–6 mm`), embed flared roots into trunk core with a `-0.45 m` underground skirt.
3. **Archetype Silhouettes & Volumetric Multi-Axis Clusters (`L-FOL-03`, `L-FOL-09`):** Combine upward crown cap (`pitch ~62°`) + 2 crossed upright-tilted sprays (`pitch ~22°`). Weeping crowns use rounded organic domes (`flatTopBand <= 4%`, no flat mops); conifers use overlapping downward-sloping conical tiers (no flat pancake discs).
4. **Spherical Crown Normals & UPM Foliage Shader (`L-FOL-04`):** Bake `85%–90%` outward ellipsoidal normals in Blender (`Import Normals` in Unity) + Vertex Color (`RGB` inner AO → bright tips; `A` wind flutter `0..1`). Bind `URP/BIRP_MobileFoliageCutout.shader`.
5. **Dual-Tier `Hero` + `Grove` Sharing ONE Atlas (`L-FOL-06`):** Emit **`PF_<Tree>_Hero`** (`1,200–2,600` LOD0) and **`PF_<Tree>_Grove`** (`260–420` LOD0, `120–180` LOD1, `28–48` LOD2 shadows OFF) sharing one PBR material.

## 3. Fail-Fast Studio Gate (`qa-flora`)

Before planting a single tree in a Region Scene, capture the **5-Species Studio Lineup** + **3-BG Cutout Halo Audit** + `AuditPrefabGeometryJson` + `AuditMobileBudget` and pass isolated Blind QA (`qa-flora`).

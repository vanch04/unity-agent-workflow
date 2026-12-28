---
name: u3d-mesh-architecture
description: "Specialized Stage 2/3 Blender-only 3D asset modeling & sculpt skill (Steps 5-7 of u3d-asset-generation): Blender 5.2 headless Python modeling/sculpting, Cycles PBR baking (_D/_N/_M/_E), 3-LOD FBX export, Mobile 50-85% LOD0 budgets, roof/UV/topology hygiene, and Unity prefab/collider wiring (ZERO C# mesh generation)."
---

# Blender-Only 3D Mesh Craft, Sculpting, PBR Bake & LODs (`Steps 5–7`)

Execute Steps 5–7 of [u3d-asset-generation](../u3d-asset-generation/SKILL.md) (and external FBX/glTF imports via [external asset integration](references/external-asset-integration.md)). Consult [mesh-and-roof-lessons](../../lessons/mesh-and-roof-lessons.md) (`L-MESH-01..13`) and the active `lessons/arch-styles/<style>.md` when solving geometry defects.

## 1. Blender-Only Mesh Policy & Export Contract

- **100% Blender-Only (`ZERO` C# Mesh Generation):** Author **all** 3D geometry (architecture, roofs, bridges, props, statues, rocks, reliefs) via **Blender 5.2 headless Python (`blender --background --python ...`)** scripts stored under `<project>/AgentBuilders/Blender/` (reusable template: [blender_asset_template.py](../../scripts/blender/blender_asset_template.py), emits FBX + `lod-stats.json`). Unity C# is strictly limited to FBX import settings, material/weathering shader binding, `LODGroup` wiring, primitive Colliders, and Prefab packaging.
- **High-Poly -> Cycles PBR Bake -> 3-LOD FBX:** For sculpted/organic heroes, rocks, and carved trims, sculpt/subdivide high-poly detail in Blender, decimate/retopo clean game-ready `LOD0` + `LOD1` + `LOD2` with non-overlapping UVs, bake `_D/_N/_M/_E` maps in Cycles, and export a single multi-LOD `.fbx` (`apply_scale_options='FBX_SCALE_ALL'`, `axis_forward='-Z'`, `axis_up='Y'`, `use_mesh_modifiers=True`, `mesh_smooth_type='FACE'`).
- **Mobile Budget (`50%–85%` LOD0 Ceiling):** Spend tris ([MOBILE_ASSET_STANDARDS.md](../../docs/MOBILE_ASSET_STANDARDS.md)) on real 3D silhouettes (roof curves, eaves, brackets, portals, plinths, sculpted silhouettes); bake micro-grain/tiles/carvings into `_N/_M`.

## 2. Structural, Roof & UV Hygiene Principles (`L-MESH-01..13`)

1. **Continuous Topology & Clean Pivots (`L-MESH-10`, `L-MESH-11`, `L-MESH-12`):** Reuse `u3d_blender_lib.arch_primitives` (`PartBuilder`, parametric slope roofs, Bishop tubes, framed panels) instead of rewriting boilerplate geometry; split into semantic single-material sub-meshes (`_LOD0/_LOD1/_LOD2`), apply transforms (`scale = 1,1,1`), recalculate outward normals, interpenetrate adjoining parts `5–15 mm` (`>= 2 cm` non-coplanar seam clearance), add `-0.35..-0.50 m` terrain skirts, keep walls `>= 0.10 m` thick, and anchor pivot at base center `Y = 0`.
2. **Compound Roofs (`L-MESH-01..04`, `L-MESH-09`):** Lock elevations/rear masses from Sheet `2A+2B`; keep paired gable slopes symmetric; remove buried interior fascia; run hip ridges/verge ribs `100%` into valleys; keep attic volumes `< minValleyY - 0.15 m`; align rafters/brackets cleanly along eaves.
3. **Pre-UV Texture Inspection & Pixel-Measured `H/W` Lock (`L-MESH-13`, Fail-Closed):** Inspect every bound `_BaseMap` PNG BEFORE writing UV code (classify `Tileable` vs `TrimSheet v_band` vs `FramedCutout 0..1` vs `BakedAtlas`), bind real `_D.png` textures to Blender preview materials, use parametric eave→ridge slope UVs on all roofs (never world `y+z`), keep uniform world-meter masonry UVs, and lock 3D `H/W` within `<= 5%` of Sheet 2A. Never approximate statues/reliefs with crude stacked boxes.

## 3. Complexity-Driven LODs, Weathering & Prefab Packaging

| Tier | LOD0 Tris | LOD Setup & Screen Thresholds |
| :--- | :---: | :--- |
| **A (Simple)** | `< 150` | 1 tier: `LOD0 >= 2–3%` → Culled |
| **B (Medium)** | `150 – 1,200` | 2 tiers: `LOD0 >= 22%`, `LOD1 (~45%) >= 3%` → Culled |
| **C (Hero)** | `> 1,200` | 3 tiers: `LOD0 >= 28%`, `LOD1 (~25–40%) >= 10%`, `LOD2 (~10–18%) >= 2%` → Culled |
| **D (Foliage)** | `200 – 2,800` | 3 tiers: `LOD0 >= 28%`, `LOD1 (~45%) >= 10%`, `LOD2 (cross-cards, shadows OFF) >= 2%` |

Import FBX cleanly in Unity, bind the locked `art-direction.md` weathering shader (`enableInstancing = true`), attach primitive Colliders on root, set `BatchingStatic | ReflectionProbeStatic | ContributeGI` (omit `OccluderStatic`), verify via `AuditPrefabGeometryJson`, and pass Blind QA (`qa-blender-asset`).

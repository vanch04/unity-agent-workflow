# Compound Roof Mesh Hygiene, 2.5D Ornaments & Complexity-Driven LOD Matrix

## 1. Mobile-Smart Detail Utilization (Spend `50%–85%` LOD0 Ceiling Wisely)

| Spend 3D Geometry (LOD0) Here | Push to `image_to_pbr.py` Normal / Trim Maps Here |
| :--- | :--- |
| Concave/pitched roof curvature, upturned/overhanging eaves, continuous hip/ridge ribs & 2.5D Ear-Clipped finials/ornaments | Individual mid-roof tile/shingle/slate rows across the slope |
| Multi-tier eave brackets/corbels, exposed rafter tails & structural beams | Shallow carved bas-reliefs, plaques & lattice fine grooves |
| Molded stone plinth tiers, column bases, 6-step stairs & sloped kerbs | Stone ashlar joints, lichen patches, chisel pitting & moss weathering |
| Recessed doorways/vestibules, angled open doors, real frame/column depth | Wood plank seams, grain fibers, minor plaster weathering |

## 2. Ten Anti-Artifact Laws for Compound Meshes & Ornaments

| # | Recurring Defect | Root Cause in Procedural Mesh Code | Mandatory Engineering Fix |
| :--- | :--- | :--- | :--- |
| **1. Lopsided Gable** | Left/right slopes of one ridge have unequal spans or pitch | Breaking bilateral symmetry to dodge a neighbor roof | Keep pitch & curve **100% symmetric**; resolve junctions cleanly along the valley |
| **2. Missing Rear Roof / Courtyard** | Back side omits rear hall range or inner lightwell | Modeling from 3-view front-biased ref only | Lock all roof masses from **5-View Turnaround (`2A + 2B`)** & Roof Topology Table |
| **3. Wrong Porch / Slicing Fascia** | Boxy porch wings or brown fascia bar slicing neighbor tiles | Linear corner extrusion or emitting fascia on buried edges | Match `90° Top-Down Plan` typology; suppress fascia on buried interior edges (`L-MESH-01`) |
| **4. Severed Hip / Verge Ridges** | Hip ridge or gable verge stops 1 segment short of valley | Truncating loops early (`if (j < vSegs - 1)`) | Run EVERY hip/verge ridge **100% (`j = 0..vSegs - 1`)** into the intersecting valley (`L-MESH-09`) |
| **5. Torn Soffits & Floating Rafters** | Dark torn corner triangles; rafters/brackets floating in mid-air | 1-quad soffit bridging `t=1 -> t=0`; constant-`Y` rafters | **Sample `Pt(u, t)` everywhere:** step soffits across ALL `vSegs`; anchor rafters/brackets to `Pt(u, t)` (`L-MESH-03`) |
| **6. Attic Poke-Through / Wing Sky Slit** | Attic box pokes through roof, OR side wall leaves sky slit under eave | Attic taller than valley OR shorter than eave soffit at wall `X` | Keep attic `yTop < minValleyY - 0.15 m` AND verify side wall `yTop` seats `3–6 cm` INSIDE roof slab |
| **7. Trapezoidal Tile Waviness & Gable Gap** | Roof tiles pinch & bend into S-waves; gap under concave gable verge | Uniform `(u0..u1)` on trapezoidal quads; straight pediment triangle | Map tile `U` from **real-world X/Z**; build multi-segment curve-matched pediments (`gableEndLift = 0`, `L-MESH-07`) |
| **8. Stretched Masonry UVs** | Bricks stretched `3–5×` horizontally on stairs/kerbs/plinths | Reusing narrow facade strip or skewed planar UVs | Map plinth/steps/kerbs in uniform world meters `(X/Z * s, Y * s)` on a square stone map (`L-MESH-05`) |
| **9. 2.5D Ornament Barcode Rim & Grey Halo** | Cut side edge shows horizontal stripes (`kẻ kẻ`) or `#808080` grey crescent | Stretching border UVs `(ua, ua, ub, ub)` across thickness; skipping reflex vertices | Route rims to dedicated tileable trim material with **arc-length × thickness UVs**, inset face UV `3–5%`, and **NEVER drop reflex (concave) vertices** (`image_to_pbr.py --contour-out`, `L-MESH-08`) |
| **10. Monoliths, Inverted Winding & Z-Fighting** | Uneditable fused meshes, invisible undersides, flickering deck seams, broken GUIDs | Merging unrelated parts, negative scale, inverted LH tris, flush 0 mm quads, `DeleteAsset` | Split into single-material semantic children (`rot Y=180°`, zero negative scale), enforce LH outward winding + `>= 2 cm` deck clearance, verify via `AssetStudyTools.AuditPrefabGeometryJson` + bake in-place (`L-MESH-06/10/11`) |

## 3. Complexity-Driven LOD Matrix

| Complexity Tier | LOD0 Triangle Range | Required LOD Setup | Screen-Height Thresholds (`LODGroup`) | Notes |
| :--- | :---: | :--- | :--- | :--- |
| **Tier A — Micro / Simple** | `< 150 tris` | **1 Tier:** `LOD0` → Culled | `LOD0: >= 2–3%` → `Culled` | Zero extra LOD meshes; rely on small-object culling + GPU Instancing |
| **Tier B — Medium Asset** | `150 – 1,200 tris` | **2 Tiers:** `LOD0` → `LOD1` (~45%) → Culled | `LOD0: >= 22%`, `LOD1: >= 3%` → `Culled` | `LOD1` removes small trims/mullions and simplifies cylinders to 4–5 sides |
| **Tier C — Large / Hero / Complex** | `> 1,200 tris` | **3 Tiers:** `LOD0` → `LOD1` (~15–40%) → `LOD2` (~6–18%) → Culled | `LOD0: >= 28–30%`, `LOD1: >= 10–12%`, `LOD2: >= 1.5–2%` → `Culled` | Preserve multi-roof silhouette cleanly across LOD1/LOD2 |
| **Tier D — Trees & Dense Foliage** | `200 – 2,800 tris` | **3 Tiers:** `LOD0` → `LOD1` (~45% cards) → `LOD2` (4–8 cross-cards, shadows off) → Culled | `LOD0: >= 28%`, `LOD1: >= 10%`, `LOD2: >= 2%` → `Culled` | Disable `ShadowCastingMode` on LOD2 to save Mobile shadow pass cost |

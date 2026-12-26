# Six-Axis Review & 4-Junction Reject/Redo Audit Matrix

## 1. Six Independent Visual Evaluation Axes

| Axis | What to Verify |
| :--- | :--- |
| **1. Massing & Footprint** | Plan proportions, bay footprint, Plinth-Anchored 50/50 sub-band overlays (`<= 2–3%` across Front/Side/Rear), `1.70 m` scale alignment |
| **2. Roof Character & Topology** | Every roof mass/courtyard from `2A+2B` present, bilateral gable symmetry, `100%` continuous hip/verge ridges into valleys, authentic corner finials |
| **3. Facade Rhythm** | Column/pilaster spacing, solid-to-void ratio, real portal/window recess depth, bracket/corbel, valance & style-specific ornament hierarchy (`lessons/arch-styles/<style>.md`) |
| **4. Material & UV Fidelity** | Ref-extracted `image_to_pbr.py --weathering` `_D/_N/_M`, `256–512 px/m` texel density, world-parallel roof tile UVs, planar masonry UVs, stripe-free trim-beveled 2.5D ornament rims |
| **5. Grounding & Contact** | Plinth `Y=0` contact, crisp step risers/treads, `-0.35..-0.50 m` skirt hidden cleanly below Study `Y=0` slab |
| **6. Function & Circulation** | Usable doorways (`>= 2.0 m` clearance), unobstructed stairs, clean `360°` silhouette & shadow attachment |

## 2. Mandatory Reject/Redo Gate Table (Pass ALL 6 Before `HC-2`)

| Check Gate | Pass Condition | If Failed → Route Back To |
| :--- | :--- | :--- |
| **1. Plinth-Anchored 50/50 Sub-Band Overlay & 4-View Plan (`<= 2–3%`)** | `AssetStudyTools.CaptureStudySheetJson` (`16:9` `Front/Side/Rear/TopDown/Iso/Low`) + `overlay_compare.py --mode plinth` confirms EVERY sub-band (plinth, main facade, secondary eaves/porch, wings, main roof, rear range/courtyard, sky gaps) matches within `<= 2–3%` | `u3d-ref-blueprint` (missing `Rear`/`Top-Down` view) or `u3d-mesh-architecture` (sub-band pixel-ruler metrics) |
| **2. High-Res Zoomed 4-Junction Audit** | Close-ups of **(A) Corner Eave Underside**, **(B) Front Entrance/Porch Roof Valley**, **(C) Rear Roof Ranges & Valleys**, **(D) Gable Symmetry, Low Underside (`-low`) & Plinth `Y=0`** show **ZERO** torn soffits, floating rafters/brackets, wing sky slits, severed hip/verge ridges, barcode-striped 2.5D rims, `#808080` grey crescents, wavy trapezoidal tile UVs, crude primitive ornaments, or exposed attic boxes | `u3d-mesh-architecture` (apply the 10 anti-artifact laws `L-MESH-01..11`, rebuild, re-zoom) |
| **3. Mobile Detail vs. Budget** | Hero/Medium assets spend `50%–85%` of fixed LOD0 ceiling on real 3D craft and stay strictly under ceiling | `u3d-mesh-architecture` |
| **4. Mesh Hygiene, Modularity & Winding** | `AssetStudyTools.AuditPrefabGeometryJson` returns `passed: true` (`invertedTriangles == 0`, `coplanarOverlaps == 0`, `negativeScaleNodes == 0`, `bakedStudyHelpers == 0`), modular single-material semantic children (`L-MESH-10`), clean `study-Low.png` underside | `u3d-mesh-architecture` |
| **5. Style-Matched Material Fidelity** | Delighted + style-matched `image_to_pbr.py` maps (`art-direction.md`), ASTC `6×6`/`5×5`, Mipmaps ON, `isReadable = false`, zero `Mathf.Sin` carvings | `u3d-material-textures` |
| **6. `AuditMobileBudget` & LODs** | `AuditMobileBudget.RunJson` returns `passed: true`, `errors: []`, `warnings: []`; Tier A–D LODs + primitive Colliders | `u3d-mesh-architecture` |

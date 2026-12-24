# Six-Axis Review & 4-Junction Reject/Redo Audit Matrix

## 1. Six Independent Visual Evaluation Axes

| Axis | What to Verify |
| :--- | :--- |
| **1. Massing & Footprint** | Plan proportions, bay footprint, Plinth-Anchored 50/50 sub-band overlays (`<= 2–3%` across Front/Side/Rear), `1.70 m` scale alignment |
| **2. Roof Character & Topology** | Every roof mass/courtyard from `2A+2B` present, bilateral gable symmetry, `100%` continuous hip/verge ridges into valleys, authentic corner finials |
| **3. Facade Rhythm** | Column spacing, solid-to-void ratio, real portal/window recess depth, `dougong`, valance & carved apex pendant hierarchy |
| **4. Material & UV Fidelity** | Ref-extracted `image_to_pbr.py --weathering` `_D/_N/_M`, `256–512 px/m` texel density, world-parallel roof tile UVs, planar masonry UVs, stripe-free trim-beveled 2.5D ornament rims |
| **5. Grounding & Contact** | Plinth `Y=0` contact, crisp step risers/treads, `-0.35..-0.50 m` skirt hidden cleanly below Study `Y=0` slab |
| **6. Function & Circulation** | Usable doorways (`>= 2.0 m` clearance), unobstructed stairs, clean `360°` silhouette & shadow attachment |

## 2. Mandatory Reject/Redo Gate Table (Pass ALL 6 Before `HC-2`)

| Check Gate | Pass Condition | If Failed → Route Back To |
| :--- | :--- | :--- |
| **1. Plinth-Anchored 50/50 Sub-Band Overlay & 4-View Plan (`<= 2–3%`)** | Distortion-free `16:9` `Front/Side/Rear/Top-Down` Lineup + **Plinth-Anchored 50/50 alpha overlay** (`Front + Side + Rear` with metric grid) confirms EVERY sub-band (`Plinth`, `Colonnade`, `LowerRoof`, `Plaque`, `Porch`, `Wings`, `MainRoof`, `RearRange/Lightwell`, sky gaps) matches within `<= 2–3%` | `u3d-ref-material-prep` (missing `Rear`/`Top-Down` view) or `u3d-mesh-architecture` (sub-band pixel-ruler metrics) |
| **2. High-Res Zoomed 4-Junction Audit** | Close-ups of **(A) Corner Eave Underside**, **(B) Front Porch/Roof Valley**, **(C) Rear Roof Ranges & Valleys**, **(D) Gable Symmetry & Plinth `Y=0`** show **ZERO** torn soffits, floating `Chuan`, wing sky slits, severed hip/verge ridges, barcode-striped 2.5D rims, `#808080` grey crescents, wavy trapezoidal tile UVs, crude pyramid ornaments, or exposed attic boxes | `u3d-mesh-architecture` (apply the 10 anti-artifact laws `L-MESH-01..09`, rebuild, re-zoom) |
| **3. Mobile Detail vs. Budget** | Hero/Medium assets spend `50%–85%` of fixed LOD0 ceiling on real 3D craft and stay strictly under ceiling | `u3d-mesh-architecture` |
| **4. Mesh Hygiene & Winding** | Zero inverted faces, zero holes/Z-fighting, clean Reverse 3/4, `StudyOnly_Y0_GroundBaseline` excluded from Prefab | `u3d-mesh-architecture` |
| **5. Style-Matched Material Fidelity** | Delighted + style-matched `image_to_pbr.py` maps (`art-direction.md`), ASTC `6×6`/`5×5`, Mipmaps ON, `isReadable = false`, zero `Mathf.Sin` carvings | `u3d-ref-material-prep` |
| **6. `AuditMobileBudget` & LODs** | `AuditMobileBudget.RunJson` returns `passed: true`, `errors: []`, `warnings: []`; Tier A–D LODs + primitive Colliders | `u3d-mesh-architecture` |

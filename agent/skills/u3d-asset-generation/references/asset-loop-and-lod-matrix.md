# Asset Generation Loop, Detail Utilization & Complexity-Driven LOD Matrix

## 1. Mobile-Smart Detail Utilization Rule (Avoid Both Extremes)

A fixed Mobile triangle ceiling is a **budget to spend wisely on visual quality**, not a race to make everything look like an empty cube:

| Failure Mode | Symptom | Root Cause | Remedy |
| :--- | :--- | :--- | :--- |
| **Over-tessellated Waste** | Hero gate takes 43k tris; flat flagstones take 93k tris; 15k 3D straw rods | Modeling flat repeating micro-details as 3D meshes; leaving hidden ground/interior faces | Offload mid-roof tiles, stone joints, straw strands, and mortar to Normal/Trim Maps; delete hidden faces |
| **Under-detailed / Starved** | Hero Main Hall uses only 600 tris when budget is 6,000; blocky flat eaves, missing brackets/carvings | Treating mobile budget as "minimal boxes only" instead of spending budget on real silhouette craft | Target **50%–85% of the assigned LOD0 budget** on Hero & Secondary assets for real 3D silhouette/architectural craft |

### Where to Spend Triangles vs. Normal Maps

| Spend 3D Geometry (LOD0) Here | Push to Normal / Trim / Mask Maps Here |
| :--- | :--- |
| Concave roof curvature, upturned corner eaves, hip/ridge ribs & finials | Individual mid-roof barrel/pan tile rows across the slope |
| Multi-tier `dougong` brackets, stepped lintels, overhanging beam tails | Shallow carved scroll bas-reliefs on flat lintel plaques |
| Carved drum-stone plinth scrolls, chamfered pier bases, real stepped kerbs | Fine stone grain, lichen patches, chisel pitting |
| Recessed doorways/windows, real frame depth, shutters, wooden mullions | Wood plank seams, grain fibers, minor plaster cracks |
| Structural columns, cross-bracing, balcony railings, hanging lantern silhouettes | Surface mortar lines between coursed wall stone blocks |

---

## 2. Anti-Drift Sub-Part Locking & Visual Element Blueprint

### A. Preventing Sub-Part Drift from Master Turnaround
1. **Single Master Turnaround Truth:** Once `artifacts/references/isolated/<slug>-turnaround.jpg` is approved, it is the sole geometric reference. Do not silently mix conflicting ornaments from other images.
2. **Crop First (`agent/scripts/python/crop_ref.py`), Never Text-Only:** Physically crop each sub-part region from the approved Master Turnaround (`--box x0,y0,x1,y1`) and pass that exact crop as the input image when generating or sharpening any Sub-Part Detail Sheet.
3. **Sub-Ref Gate Before 3D:** Visually inspect the crop side-by-side against the generated Sub-Part Sheet. Reject and regenerate immediately if ANY ornament (finial, drum scroll, bracket tier) contradicts the Master Turnaround.

### B. Mandatory Visual Element Blueprint (Counting Checklist Before Coding)
Before writing any C# builder, record a numbered element count directly from the approved turnaround/sub-part sheets in `docs/studies/<slug>.md` so micro-architectural rhythm is never skipped:
- Roof anatomy (gable-vs-hip ridge dividers, flying wing count, `wa dang` eave drip-tile count, `chuan` dentil rafter count)
- Bracket anatomy (cluster count, tier count, trapezoidal `dou` blocks vs. upward-curved `gong` cross-arms)
- Plaque / Facade anatomy (tier count, compartment count, recessed depth, specific motif mapped to Trim Band UV rect)
- Sculpted Ornaments (`Chiwen`, `Lotus/Pearl Crest`, `Que Ti`, `Bao Gu Shi` — generated via `image_to_pbr.py --contour-out` 2.5D beveled relief extrusion + planar UV projection, or optional external Image-to-3D + Retopo/Bake for 360° round statues!)

### C. Recursive Sub-Part Decomposition Criteria

When deciding whether Step 2 (one Asset Turnaround Sheet) is enough or Step 3 (Recursive Sub-Part Detail Sheets) is required:

| Asset Complexity | Example | Ref Strategy |
| :--- | :--- | :--- |
| **Simple / Compact** (`< 2.5 m`, 1–2 materials, `< 800 tris`) | Table, ceramic jar, barrel, stone lantern, boulder, simple fence bay | Single 3-view Turnaround Sheet (Template 2) is sufficient |
| **Medium Modular Structure** (`3 – 8 m`, 3–4 parts, `800 – 3,500 tris`) | Thatched cottage, watch tower, side house, market stall | 1 Asset Turnaround Sheet + optional 1 Sub-Part Sheet for any intricate focal element (e.g. roof eaves or shopfront counter) |
| **Hero Landmark / Large Multi-Bay Building** (`> 8 m` or focal landmark, `3,500 – 12,000 tris`) | Paifang Stone Gate, Main Hall (Chính Điện), L-Shaped Market with interior, Ornate Bridge | **Mandatory Recursive Split:** 1 Asset Turnaround Sheet (locks global proportions) **+** 2–4 Sub-Part Detail Sheets (Template 3) for distinct high-detail assemblies (e.g. Roof+Brackets, Piers+Base Scrolls, Doorway+Lions, Interior Workshop) |

---

## 3. Complexity-Driven LOD Matrix (Tùy độ phức tạp để gen LOD)

Do **not** blindly generate identical 3-tier LOD hierarchies for tiny props, and do **not** skip LODs for complex structures or foliage:

| Complexity Tier | LOD0 Triangle Range | Required LOD Setup | Screen-Height Thresholds (`LODGroup`) | Notes |
| :--- | :---: | :--- | :--- | :--- |
| **Tier A — Micro / Simple** | `< 150 tris` | **1 Tier:** `LOD0` → Culled | `LOD0: >= 2–3%` → `Culled` | Zero extra LOD meshes needed; rely on small-object culling + GPU Instancing |
| **Tier B — Medium Asset** | `150 – 1,200 tris` | **2 Tiers:** `LOD0` → `LOD1` (~45% tris) → Culled | `LOD0: >= 22%`, `LOD1: >= 3%` → `Culled` | `LOD1` removes small trims, window mullions, tiny interior props, and simplifies cylinders to 4–5 sides |
| **Tier C — Large / Hero / Complex** | `> 1,200 tris` | **3 Tiers:** `LOD0` → `LOD1` (~45%) → `LOD2` (~18–25%) → Culled | `LOD0: >= 30%`, `LOD1: >= 12%`, `LOD2: >= 2%` → `Culled` | `LOD1` simplifies brackets/carvings & keeps curved roof; `LOD2` collapses to clean baked shell + low-poly roof mass |
| **Tier D — Trees & Dense Foliage** | `200 – 2,800 tris` | **3 Tiers:** `LOD0` → `LOD1` (~45% cards) → `LOD2` (4–8 cross-cards, shadows off) → Culled | `LOD0: >= 28%`, `LOD1: >= 10%`, `LOD2: >= 2%` → `Culled` | `LOD2` disables `ShadowCastingMode` to save Mobile shadow pass cost |

---

## 4. Image-to-PBR Relief & Trim Sheet Pipeline (NEVER `Mathf.Sin` for Carved Motifs!)

Procedural C# math (`Sin`/`Cos`) cannot produce authentic carved cultural ornaments (hexagonal cartouches, lotus scrolls, Greek-key `hui wen` borders, drum rosettes). Always extract real PBR maps from flat ref-anchored artwork:

1. **Generate Flat Orthographic Trim & Ornament Sheets (Templates 4B & 4C):** Conditioned strictly on the approved turnaround/sub-part ref.
2. **Run `agent/scripts/python/image_to_pbr.py`:** Deterministically extracts:
   - `_D.png` — Delighted sRGB Albedo (low-frequency gradient flattened, carved crevice contrast preserved)
   - `_N.png` — Multi-Scale Scharr Tangent-Space Normal Map (Unity +Y up) giving sharp grazing light on every carved groove
   - `_M.png` — URP MaskMap (`R=0, G=CavityAO, B=0, A=Smoothness`) grounding crevices without painting fake black shadows into Albedo
   - Optional `--contour-out <part>.json` — Douglas-Peucker simplified 2.5D silhouette polygon + planar `(u, v)` coordinates for Unity C# beveled ornament extrusion!
3. **Exact UV-to-Band Mapping:** Map every lintel plaque, drum face, roof tile slope, and eave drip band to its exact UV rectangle `(u0, v0, u1, v1)` on the Trim Sheet rather than blind world tiling.
4. **ASTC & Mipmap Discipline:** Import `_D` as sRGB ASTC `6×6`, `_N` as Linear Normal Map ASTC `5×5`/`4×4`, `_M` as Linear ASTC `6×6` (`mipmapEnabled = true`, `isReadable = false`, `anisoLevel = 4`).

---

## 5. Ref-Check Reject & Redo Gate (Step 8)

Never promote a Prefab out of `Scenes/Studies/` until every row passes on the captured **Ref-vs-3D Side-by-Side Contact Sheet**:

| Check Gate | Pass Condition | If Failed → Loop Back To |
| :--- | :--- | :--- |
| **1. Silhouette & Proportions** | Matches Front, Side, and 3/4 turnaround silhouette; clear scale alignment beside `1.70 m` human proxy | **Step 2/3** (if ref was ambiguous) or **Step 4** (fix mesh proportions/eave curve/overhangs) |
| **2. Detail Richness vs. Budget** | Hero/Medium assets show crisp 3D architectural craft (not blocky placeholders) AND stay under fixed LOD0 ceiling | **Step 4** (add missing silhouette parts or offload micro-spam to Normal Map) |
| **3. Mesh Hygiene & Winding** | Zero inverted backfaces, zero holes/gaps at roof valleys/gables, `-0.35..-0.50 m` skirt intact, clean Reverse view | **Step 4** (fix `QuadFacing`/`TriFacing` winding, add gable/soffit faces, verify `Mesh.Clear()` upload) |
| **4. Texture & Material Fidelity** | Colors, tile scale (`256–512 px/m`), roughness, and weathering visibly match original ref + isolated sheets | **Step 6** (adjust palette/height/normal scale/UV scale; verify `SmoothStepEdge`, not `Mathf.SmoothStep`) |
| **5. LOD & Collider Audit** | `AuditMobileBudget.RunJson` returns `passed: true`, `errors: []`, `warnings: []`; smooth LOD transitions | **Step 5** (fix LOD ratios/thresholds) or **Step 4** (replace MeshColliders with Box/CapsuleColliders) |

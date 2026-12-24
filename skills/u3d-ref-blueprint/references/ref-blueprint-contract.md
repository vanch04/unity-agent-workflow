# Reference Coverage, Sub-Part Lock & Architectural Blueprint Contract

Reference for [u3d-ref-blueprint](../SKILL.md) (Steps 1–3 of `u3d-asset-generation`). For textures, materials, `TerrainLayer`s, `image_to_pbr.py`, and cutouts, see [u3d-material-textures](../../u3d-material-textures/SKILL.md).

## 1. Blind-Spot Coverage Matrix (3-View vs. 5-View Full Coverage)

| Asset Complexity | Example | Mandatory Ref Coverage |
| :--- | :--- | :--- |
| **Simple / Compact / 2-Face Symmetric** (`< 2.5 m`, or shallow symmetric monument) | Table, ceramic jar, lantern, boulder, shallow archway | Single **3-View Turnaround Sheet** (Template 2A: `Front + 1.70 m` \| `Side` \| `3/4 Iso`) |
| **Medium Modular Structure** (`3–8 m`, `800–3,500 tris`) | Thatched cottage, watch tower, side hall, market stall | **4-View Turnaround** (`Front` \| `Rear` \| `Side` \| `3/4 Iso`) + optional 1 Sub-Part Sheet for intricate eaves/shopfront |
| **Hero Landmark / Multi-Roof Compound Building** (`> 8 m`, intersecting wings, porches, rear halls, courtyards; `3,500–12,000 tris`) | Grand Main Hall with twin wings + Bao Sha porch + rear range/lightwell, L-Shaped Market, Ornate Multi-Span Bridge | **MANDATORY 5-View Full Coverage (Templates 2A + 2B — ZERO Blind Spots!):**<br>1. **Sheet 2A:** `Front Ortho (+1.70 m)` \| `Side Ortho` \| `Front 3/4 Iso` (shared `Y=0` line).<br>2. **Sheet 2B:** **`Rear Ortho` \| `90° Top-Down Orthographic Roof Plan`** (locks every roof range, ridge axis, T/L valley & lightwell) **\| `Rear 3/4 Iso`**.<br>3. **Plinth-Anchored Pixel-Ruler:** Measure exact metres per sub-band anchored to Plinth Width & `Y=0` before coding.<br>4. **Crop-Locked Sub-Parts (Template 3):** Crop via `crop_ref.py` directly from Sheet 2A/2B. |

## 2. Anti-Drift Sub-Part Locking & Style Blueprint Rules

1. **Single Approved Truth:** Once the Master Turnaround (2A + 2B) is approved, never silently mix conflicting ornaments from other refs.
2. **Crop First (`crop_ref.py`), Never Text-Only:** Physically crop each sub-part region (`--box x0,y0,x1,y1`) and pass that exact crop as the image input when clarifying via Template 3. Reject immediately if ANY finial, scroll, or bracket contradicts the parent turnaround.
3. **Mandatory Roof Topology & Style Motif Count:** Consult the active style file (`lessons/arch-styles/<style>.md`) and record in `docs/studies/<slug>.md`:
   - Exact count of bays (front/side/rear), steps, columns, bracket clusters, eave drip discs, dentil rafters, and carved 2.5D ornaments.
   - Explicit **Roof Topology Table**: every roof mass, exact typology, ridge axis, bounds (`X, Z, Y`), free outer eaves vs. valley-clipped junctions, and rear-range/courtyard lightwell geometry verified against Sheet 2B.

---
name: u3d-ref-blueprint
description: "Specialized Stage 2 ref & proportion skill (Steps 1-3 of u3d-asset-generation): crop/clarify refs (Template 1), generate 3-view or 5-view full-coverage turnarounds (Front/Rear/Side + 90-deg Top-Down Roof Plan), lock sub-band elevations via 0.5 m Pixel-Ruler, and write Roof Topology & Style Motif blueprints."
---

# Ref Turnaround, Pixel-Ruler Lock & Blueprint (`Steps 1–3`)

Execute Steps 1–3 of [u3d-asset-generation](../u3d-asset-generation/SKILL.md) so downstream builders work with zero blind spots, plinth-locked metric elevations, and authentic style blueprints. (Delegate Step 4 textures/cutouts to [u3d-material-textures](../u3d-material-textures/SKILL.md).)

Read `<project>/docs/art-direction.md` (`STYLE_ANCHOR`), [AI ref prompt templates](../../docs/AI_REF_PROMPT_TEMPLATES.md) (Templates 1–3 via Quick Slice Index), the active `lessons/arch-styles/<style>.md`, and [proportion-and-ref-lessons](../../lessons/proportion-and-ref-lessons.md) as needed.

## Coverage Matrix (3-View vs. 5-View Full Coverage)

| Complexity | Examples | Required Turnaround Coverage (`#808080` studio BG) |
| :--- | :--- | :--- |
| **Simple / Symmetric (`< 2.5 m`)** | Prop, lantern, boulder, shallow archway, standalone tree | **3-View (`Template 2A`):** `Front (+1.70 m)` \| `Side` \| `3/4 Iso` (+ `Top-Down` for trees) |
| **Medium Modular (`3–8 m`)** | Cottage, watch tower, stall, small bridge | **4-View (`Template 2A`):** `Front` \| `Rear` \| `Side` \| `3/4 Iso` + optional Sub-Part crop |
| **Hero / Multi-Roof Compound (`> 8 m`)** | Main hall with wings/porch/rear range/courtyard, L-market | **5-View Full Coverage (`Template 2A + 2B` upfront):** `2A` (`Front +1.70 m` \| `Side` \| `Front 3/4 Iso`) + `2B` (`Rear Ortho` \| **`90° Top-Down Roof Plan`** \| `Rear 3/4 Iso`) |

## Three Execution Steps

1. **Step 1 — Crop & Clarify Source Ref:** Crop the asset via `<kit>/scripts/python/crop_ref.py`. If a local visual reference library (`ref-catalog.json`) exists, pull 2–4 style-matched anchors via `query_ref_catalog.py --style <style> --category <cat> --min-res 512 --top 4 --sheet-out <board.png>` (incremental re-indexing via `index_ref_catalog.py`). If blurry/occluded, clarify first with Template 1 + locked `STYLE_ANCHOR` (0% redesign).
2. **Step 2 — Turnaround + Plinth-Anchored Pixel-Ruler (`L-REF-01`, `L-REF-02`, `L-REF-06`):**
   - Generate the turnaround BEFORE modeling any UniqueAsset (including hero trees/flora!) and copy `01-source-crop.png`, `02-turnaround-sheet.jpg`, and raw texture plates permanently into git-tracked `<project>/artifacts/references/<sceneId>/turnarounds/<assetId>/`.
   - Measure exact widths and `Y` sub-band elevations anchored strictly to **Plinth Width & `Y = 0` base** (never outer roof eave tips) and record them in `docs/studies/<slug>.md` ([STUDIES_TEMPLATE.md](../../docs/templates/STUDIES_TEMPLATE.md)).
3. **Step 3 — Mandatory Sub-Part Decomposition, Crop-Locked Template 3 & Roof Topology (`L-REF-04`, Fail-Closed):**
   - **Decompose Before Modeling (Zero Bundling):** If a Hero Compound has **multiple parallel/linked halls** (e.g. Front + Rear twin pavilions) OR **complex organic/sculptural focal points** (dragons, serpents, toads, statues, ornate portals) that shrink to tiny pixels in a whole-building sheet or starve of tris in one builder, **SPLIT them into independent Nested Sub-Assets** (each with its own `turnarounds/<subAssetId>/`, LOD0 budget, and builder).
   - **Crop-Locked Sub-Part Turnarounds (`Template 3`):** Crop each intricate sub-part directly from `01-source-crop.png` or the approved turnaround via `crop_ref.py` and generate a dedicated 4-view (`Front | Side | Top-Down | 3/4 Iso`) turnaround — never model complex sculptures from tiny crops or text alone. Reject on **0% redesign drift** (never drop visible parallel/rear halls or invent unreferenced stairs/wings).
   - Record bay/step/column/bracket/ornament counts (matching `lessons/arch-styles/<style>.md`) and a **Roof Topology Table** (each roof mass, typology, ridge axis, bounds, free eaves vs. valleys, rear/courtyard coverage).

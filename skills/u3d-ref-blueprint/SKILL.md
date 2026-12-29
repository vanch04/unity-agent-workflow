---
name: u3d-ref-blueprint
description: "Specialized Stage 2 ref & proportion skill (Steps 1-3 of u3d-asset-generation): crop/clarify refs (Template 1), generate 3-view or 5-view full-coverage turnarounds (Front/Rear/Side + 90-deg Top-Down Roof Plan), lock sub-band elevations via 0.5 m Pixel-Ruler, and write Roof Topology & Style Motif blueprints."
---

# Ref Turnaround, Pixel-Ruler Lock & Blueprint (`Steps 1–3`)

Execute Steps 1–3 of [u3d-asset-generation](../u3d-asset-generation/SKILL.md) for zero blind spots, plinth-locked elevations, and authentic style blueprints. (Delegate Step 4 to [u3d-material-textures](../u3d-material-textures/SKILL.md).)

Read `<project>/docs/art-direction.md` (`STYLE_ANCHOR`), [AI ref prompt templates](../../docs/AI_REF_PROMPT_TEMPLATES.md) (Templates 1–3 via Quick Slice Index), active `lessons/arch-styles/<style>.md`, and [proportion-and-ref-lessons](../../lessons/proportion-and-ref-lessons.md).

## Coverage Matrix (3-View vs. 5-View Full Coverage)

| Complexity | Examples | Required Turnaround Coverage (`#808080` studio BG) |
| :--- | :--- | :--- |
| **Simple (`< 2.5 m`)** | Prop, lantern, boulder, shallow arch, standalone tree | **3-View (`2A`):** `Front (+1.70 m)` \| `Side` \| `3/4 Iso` (+ `Top-Down` for trees) |
| **Medium (`3–8 m`)** | Cottage, watch tower, stall, small bridge | **4-View (`2A`):** `Front` \| `Rear` \| `Side` \| `3/4 Iso` + optional Sub-Part crop |
| **Hero / Compound (`> 8 m`)** | Multi-roof hall, wings/porch/courtyard, L-market | **5-View (`2A + 2B` upfront):** `2A` (`Front +1.70 m` \| `Side` \| `Front 3/4`) + `2B` (`Rear Ortho` \| **`90° Top-Down Roof Plan`** \| `Rear 3/4`) |

## Three Execution Steps

1. **Step 1 — Crop & Clarify Source Ref:** Crop via `<kit>/scripts/python/crop_ref.py`. If `ref-catalog.json` exists, pull 2–4 style-matched anchors via `query_ref_catalog.py --style <style> --category <cat> --min-res 512 --top 4 --sheet-out <board.png>` (`index_ref_catalog.py` to re-index). If blurry/occluded, clarify via Template 1 + `STYLE_ANCHOR` (0% redesign).
2. **Step 2 — Turnaround + Plinth-Anchored Pixel-Ruler (`L-REF-01/02/06`):**
   - **Orchestrator-Supplied Image Handshake:** NEVER call external AI image APIs inside Builder CLI or improvise procedural stand-ins. If `02-turnaround-sheet.*` or sub-part turnarounds are missing under `artifacts/references/<sceneId>/turnarounds/<assetId>/`, STOP with `status: "blocked"` and list `{targetPath, type, resolution, bgColor: "#808080", promptSpec}` in `blockers`.
   - Once on disk, measure exact widths and `Y` sub-band elevations anchored strictly to **Plinth Width & `Y = 0` base** (never outer eave tips) and log in `docs/studies/<slug>.md` ([STUDIES_TEMPLATE.md](../../docs/templates/STUDIES_TEMPLATE.md)).
3. **Step 3 — Sub-Part Decomposition, Crop-Locked Template 3 & Roof Topology (`L-REF-04`, Fail-Closed):**
   - **Split Complex Compounds (Zero Bundling):** Split multi-hall compounds OR intricate organic/sculptural focal points (dragons, statues, ornate portals) into independent Nested Sub-Assets (own turnaround, LOD0 budget, builder).
   - **Crop-Locked Template 3:** Crop intricate sub-parts via `crop_ref.py` for dedicated 4-view (`Front | Side | Top-Down | 3/4 Iso`) turnarounds (0% redesign drift; never drop parallel/rear halls or invent unreferenced stairs/wings).
   - Record bay/step/column/bracket/ornament counts, a **Roof Topology Table** (mass, typology, ridge axis, bounds, free eaves vs. valleys, rear/courtyard coverage), and a **Component & Material Decomposition Table** separating every distinct material class (plinth masonry vs. monolithic carved stone vs. timber vs. snow roof tiles vs. dark ceramic ridges vs. bronze finial) so Step 4 & Steps 5–7 never bundle mismatched surfaces.

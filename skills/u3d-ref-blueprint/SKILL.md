---
name: u3d-ref-blueprint
description: "Specialized Stage 2 ref & proportion skill (Steps 1-3 of u3d-asset-generation): crop/clarify refs (Template 1), generate 3-view or 5-view full-coverage turnarounds (Front/Rear/Side + 90-deg Top-Down Roof Plan), lock sub-band elevations via 0.5 m Pixel-Ruler, and write Roof Topology & Style Motif blueprints."
---

# Ref Turnaround, Pixel-Ruler Lock & Architectural Blueprint (Steps 1–3)

Execute **Steps 1–3** of [u3d-asset-generation](../u3d-asset-generation/SKILL.md) so downstream material, mesh, and foliage builders receive **zero blind spots**, **plinth-locked metric elevations**, and **authentic style blueprints**. (For textures, materials, `TerrainLayer`s, `image_to_pbr.py`, and cutouts, delegate to [u3d-material-textures](../u3d-material-textures/SKILL.md).)

Read `<project>/docs/studies/art-direction.md` (`STYLE_ANCHOR` only), [ref blueprint contract](references/ref-blueprint-contract.md), [AI ref prompt templates](../../docs/AI_REF_PROMPT_TEMPLATES.md) (Templates 1–3 via Quick Slice Index), [proportion-and-ref-lessons](../../lessons/proportion-and-ref-lessons.md), and the active `lessons/arch-styles/<style>.md`.

## Mandatory 3-Step Execution

1. **Step 1 — Audit & Crop Source Ref:** Crop the target asset cleanly from the scene ref via `<kit>/scripts/python/crop_ref.py`. If blurry/occluded, clarify first with Template 1 + locked `STYLE_ANCHOR` from `art-direction.md` (`0%` redesign).
2. **Step 2 — Authoritative Turnaround (3-View vs. 5-View Full Coverage) + Plinth-Anchored Pixel-Ruler Lock:**
   - *Simple / 2-face-symmetric assets* (lantern, prop, shallow archway, standalone tree): **1 Sheet (`Template 2A` 3–4 View):** `Front Ortho (+1.70 m)` | `Side Ortho` | `3/4 Iso` (+ `Top-Down` for trees) on flat `#808080`.
   - **Complex / Multi-Roof / Asymmetric-Rear Buildings (MANDATORY 5-View — Zero Blind Spots, `L-REF-01`):** Produce **2 aligned sheets (`Template 2A + 2B`)** upfront — NEVER defer rear/top-down until after Pass #1:
     - **Sheet 2A:** `Front Ortho (+1.70 m)` | `Side Ortho` | `Front 3/4 Iso` (or `Rear Ortho`), locked to one `Y=0` line.
     - **Sheet 2B:** **`Rear Orthographic` | `90° Top-Down Orthographic Roof Plan`** (resolves every roof range, ridge axis, T/L valley & inner courtyard lightwell) **| `Rear 3/4 Iso`**.
   - **Plinth-Anchored Pixel-Ruler Lock (`L-REF-02`):** Measure exact pixel heights & widths anchored to **Plinth Width & `Y=0` base** (never outer upturned eave tips!), recording exact `Y` elevations for every sub-band in `docs/studies/<slug>.md` ([STUDIES_TEMPLATE.md](../../docs/templates/STUDIES_TEMPLATE.md)).
3. **Step 3 — Crop-Locked Sub-Parts & Roof Topology Table:**
   - Crop sub-part regions directly from the approved turnaround via `crop_ref.py` before running Template 3 (`L-REF-04`) — **never** generate sub-parts from text alone; reject on any drift vs. parent turnaround.
   - Write the **Visual Element Blueprint** (bay counts, bracket clusters, authentic style ornaments from `lessons/arch-styles/<style>.md`) AND the **Roof Topology Table** (every roof mass, exact typology, ridge axis, free outer eaves vs. valley junctions, and rear-range/courtyard coverage).
   - **Turnaround-First & Permanent Storage (`L-REF-06`):** NEVER model ANY UniqueAsset (including organic hero trees!) without generating its turnaround first, and ALWAYS copy `01-source-crop.png`, `02-turnaround-sheet.jpg`, and raw AI texture plates permanently into git-tracked `<project>/artifacts/references/<sceneId>/turnarounds/<assetId>/` (never leave only in ephemeral cache!).
   - Hand off to [u3d-material-textures](../u3d-material-textures/SKILL.md) for Step 4 texture/material/cutout baking.

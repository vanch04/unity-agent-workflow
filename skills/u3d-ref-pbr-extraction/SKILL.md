---
name: u3d-ref-pbr-extraction
description: "Specialized Stage 2 asset prep skill (Steps 1-4 of u3d-asset-generation): clarify refs, generate 3-view or 5-view full-coverage turnarounds (Front/Rear/Side + 90-deg Top-Down Roof Plan), lock proportions via 0.5 m Pixel-Ruler, write Roof Topology Plans, and bake naturally weathered PBR + 2.5D Contours via image_to_pbr.py."
---

# Ref Turnaround, Pixel-Ruler Lock & Weathered Image-to-PBR Extraction

Execute **Steps 1–4** of [u3d-asset-generation](../u3d-asset-generation/SKILL.md) so the downstream mesh builder receives **zero blind spots**, **plinth-locked metric elevations**, **authentic style motifs**, and **ref-extracted weathered PBR + 2.5D contours** (never `Mathf.Sin/Cos` fake carvings).

Read [ref & PBR contract](references/ref-and-pbr-contract.md), [AI ref prompt templates](../../docs/AI_REF_PROMPT_TEMPLATES.md), [proportion-and-ref-lessons](../../lessons/proportion-and-ref-lessons.md), [pbr-and-weathering-lessons](../../lessons/pbr-and-weathering-lessons.md), and the active style file in `lessons/styles/` before generating sheets.

## Mandatory 4-Step Execution

1. **Step 1 — Audit & Crop Source Ref:** Crop the target asset cleanly from the scene ref via `<kit>/scripts/python/crop_ref.py`. If blurry/occluded, clarify first with Template 1 + locked `STYLE_ANCHOR` (`0%` redesign).
2. **Step 2 — Authoritative Turnaround (3-View vs. 5-View Full Coverage) + Plinth-Anchored Pixel-Ruler Lock:**
   - *Simple / 2-face-symmetric assets* (lantern, prop, shallow archway): **1 Sheet (`Template 2A` 3-View):** `Front Ortho + 1.70 m` | `Side Ortho` | `3/4 Iso` on flat `#808080`.
   - **Complex / Multi-Roof / Asymmetric-Rear Buildings (MANDATORY 5-View — Zero Blind Spots, `L-REF-01`):** Produce **2 aligned sheets (`Template 2A + 2B`)** upfront — NEVER defer rear/top-down until after Pass #1:
     - **Sheet 2A:** `Front Ortho (+1.70 m)` | `Side Ortho` | `Front 3/4 Iso` (or `Rear Ortho`), locked to one `Y=0` line.
     - **Sheet 2B:** **`Rear Orthographic` | `90° Top-Down Orthographic Roof Plan`** (resolves every roof range, ridge axis, T/L valley & inner courtyard lightwell) **| `Rear 3/4 Iso`**.
   - **Plinth-Anchored Pixel-Ruler Lock (`L-REF-02`):** Measure exact pixel heights & widths on `Front`, `Side`, `Rear`, and `Top-Down` anchored to **Plinth Width & `Y=0` base** (never outer upturned eave tips!), recording exact `Y` elevations for every sub-band in `docs/studies/<slug>.md` ([STUDIES_TEMPLATE.md](../../docs/templates/STUDIES_TEMPLATE.md)).
3. **Step 3 — Crop-Locked Sub-Parts & Roof Topology Table:**
   - Crop sub-part regions directly from the approved turnaround via `crop_ref.py` before running Template 3 (`L-REF-04`) — **never** generate sub-parts from text alone; reject on any drift vs. parent turnaround.
   - Write the **Visual Element Blueprint** (bay counts, bracket clusters, authentic style ornaments from `lessons/styles/<style>.md`) AND the **Roof Topology Table** (every roof mass, exact typology, ridge axis, free outer eaves vs. valley junctions, and rear-range/courtyard coverage).
4. **Step 4 — Style-Driven Texture, PBR & Cutout Extraction (`art-direction.md` + `image_to_pbr.py`):**
   - **FORBID `Mathf.Sin/Cos` procedural noise for carved motifs or dot-blob foliage!**
   - **Read `<project>/docs/studies/art-direction.md` FIRST** to select the exact material branch:
     - `full_pbr` / `painted_pbr` (e.g., `semi_realistic_pbr`, `wuxia_jx3d_signature`, `handpainted_stylized`, `ink_wash_painterly`): Generate orthographic Trim Sheets (`Template 4B`), dedicated square masonry tiles (`L-PBR-02`), 2.5D Cutouts on `#808080` (`Template 4C`), or 2×2 Botanical Cutout Atlases on `#0848D8` (`Template 4D`), and run `image_to_pbr.py` using the **blended knobs** (`--weathering`, `--normal-strength`, `--delight`, plus `--alpha-cutout --chroma-mode blue --dilate-px 14` for foliage!).
     - `clean_toon` (`anime_cel_toon`): Bake clean smooth Albedo gradients (`--weathering 0`, `--normal-strength 0.0–0.8`, zero gritty dirt!).
     - `palette_lut` (`lowpoly_flat_minimal`): Skip `image_to_pbr.py` and author a compact shared `64²–256²` Palette Gradient LUT or Vertex Color swatches.

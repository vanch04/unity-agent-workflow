---
name: u3d-art-direction
description: "Phase 0 (HC-0) Art Direction & Layered Style-Mix skill: analyzes refs to lock a 2-axis contract (visualStyleMix 1 primary + 1-2 secondary infusions with Layer Ownership and numeric knob blending x architecturalStyle), bakes one self-contained art-direction.md so downstream stages never hardcode pure PBR."
---

# Art Direction & Layered Style-Mix Lock (`Phase 0 / HC-0`)

Run during `Phase 0 (HC-0)` alongside [u3d-scene-director](../u3d-scene-director/SKILL.md) to lock a unified visual identity before building any layout, turnaround, texture, mesh, or shader.

## 1. Two-Axis Style Contract (`visualStyleMix` × `architecturalStyle`)

Choose from [skill-router.json](../skill-router.json):
- **Axis A — `visualStyleMix`:** Pick **1 Primary (`50%–80%`)** + optionally **1–2 Secondaries (`10%–35%`)** summing to `100%` (avoid mixing 4+ styles): `semi_realistic_pbr`, `handpainted_stylized`, `anime_cel_toon`, `lowpoly_flat_minimal`, `ink_wash_painterly` (see `lessons/art-styles/*.md` and built-in presets in `skill-router.json`).
- **Axis B — `architecturalStyle`:** `east_asian_classical` | `wuxia_jiangnan_town` | `wuxia_frontier_desert` | `wuxia_nomad_tribal` | `european_medieval` | `modern_urban_scifi` (`lessons/arch-styles/`). If a local `ref-catalog.json` exists, query 2–4 exemplar anchors via `scripts/python/query_ref_catalog.py` (never read raw catalog JSON).

## 2. Layer Ownership & Knob Blending

1. **Primary owns the core shader/lighting model** so buildings, props, and terrain stay visually coherent.
2. **Each Secondary owns a distinct visual layer** (e.g., Primary = PBR material response, Secondary 1 = albedo brushwork & bevels, Secondary 2 = atmospheric depth & silhouettes).
3. **Blend the 6 numeric knobs** (`weathering`, `normalStrength`, `delight`, `bevelFactor`, `wrapLighting`, `polyBudgetFactor`) by weight `(w1, w2, w3)`:
   - If `lowpoly_flat_minimal >= 60%`, use Palette LUT + Vertex Colors instead of `image_to_pbr.py`.
   - If `anime_cel_toon >= 60%`, keep `weathering = 0.0` and subtle/flat normals.

## 3. Single-File Bake (`<project>/docs/art-direction.md`)

1. Read only the `1–3` selected `lessons/art-styles/*.md` files and inspect **2–4 actual project reference/artist textures** (e.g., `ArtResources` swatches on Type B or map ref crops on Type A).
2. Bake ONE compact `<project>/docs/art-direction.md` (`<= 3.5 KB`, from [art-direction.template.md](../../docs/templates/art-direction.template.md)) locking:
   - `visualStyleMix`, Layer Ownership, blended numeric knobs, palette/shadow swatches, and `STYLE_ANCHOR`.
   - **Visual Style Anchor Paths:** 2–4 real project textures/refs to attach to every `image-generator` call so outputs match project texture DNA.
   - **Surface/Cutout Bar & Negative Guardrails:** Detail bar, pure-white `#FFFFFF` botanical cutout backdrop contract, and forbidden traits (e.g., unwanted outlines, cyan bounce, painted dirt mounds under grass stems).
3. Confirm or remix with the user at `HC-0`. From Stage 1 onward, downstream skills read only `<project>/docs/art-direction.md`.

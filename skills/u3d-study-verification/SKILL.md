---
name: u3d-study-verification
description: "Specialized Stage 2 verification skill (Step 8 of u3d-asset-generation): isolated Study Scene beside PF_Ref_Human170, distortion-free 1280x720 (16:9) RenderTexture captures, Plinth-Anchored 50/50 Front/Side/Rear sub-band overlays, 4-view lineup, zoomed 4-junction mesh self-audit, AuditMobileBudget, and Reject/Redo loop BEFORE HC-2."
---

# Isolated Study Verification, 50/50 Sub-Band Overlay & 4-Junction Self-Audit

Execute **Step 8** of [u3d-asset-generation](../u3d-asset-generation/SKILL.md) to eliminate proportion, roof-junction, UV, rim-stripe, and material defects **BEFORE** presenting an asset at **`HC-2`**.

Read [6-axis & 4-junction audit matrix](references/six-axis-and-junction-audit.md), [proportion-and-ref-lessons](../../lessons/proportion-and-ref-lessons.md), and the active `lessons/arch-styles/<style>.md` for pass/fail criteria and style-specific motif checks.

## 1. Study Scene & Distortion-Free `16:9` Capture Contract

- Mount the Nested Prefab at `(0, 0, 0)` in `Assets/_AI_Generated/Maps/<sceneId>/Scenes/<Name>_Study.unity` (Type B — NEVER mutate original `Assets/Scenes/`!) or `Assets/Scenes/Studies/<Name>_Study.unity` (Type A) beside `PF_Ref_Human170` with neutral studio lighting (`#808080` clear color, no heavy Volume grading).
- **One-Call Shared Study Capture & Audit (`AssetStudyTools.cs`):** Run `<kit>/scripts/unity/Tools/AssetStudyTools.cs`:
  - `AuditPrefabGeometryJson("<prefabPath>")`: verifies `invertedTriangles == 0`, `coplanarOverlaps == 0`, `negativeScaleNodes == 0`, `bakedStudyHelpers == 0`, GPU Instancing, Colliders & skirt depth (`L-MESH-10/11`).
  - `CaptureStudySheetJson("<prefabPath>", "<outDir>", saveStudyScene, "<studyScenePath>")`: renders all 6 distortion-free **`1280×720` (`16:9`) `RenderTexture(RenderTextureReadWrite.sRGB)`** shots (`Front/Side/Rear/TopDown/Iso/Low`) beside `PF_Ref_Human170` and a camera-safe `#808080` Unlit `StudyOnly_Y0_GroundBaseline` slab (`L-REF-03`, `L-REF-05`) AND emits exact `--ren-plinth x0,x1,yBase` coords!

## 2. Mandatory Multi-Scale Inspection Sheets (Self-Audit EVERY Pixel!)

Build and inspect all proof sheets via `<kit>/scripts/python/build_contact_sheet.py` plus `<kit>/scripts/unity/Checks/AuditMobileBudget.cs` (`passed: true`, `0` errors/warnings):

1. **Plinth-Anchored 50/50 Elevation Overlay (`<slug>-elevation-overlay.png`, `L-REF-02`) + 4-View Lineup (`<slug>-turnaround-lineup.png`):**
   - Pair `Turnaround Front/Side/Rear/90° Top-Down` vs `3D` side-by-side.
   - **Never rely only on outer bbox `H/W <= 5%`!** Run `<kit>/scripts/python/overlay_compare.py <turnaroundPanel> <studyShot> --mode plinth --ren-plinth <coords> --out <overlay.png>` to composite a **Plinth-Anchored 50/50 overlay** (uniform 1:1 scale locked strictly by **Base/Plinth Width & `Y = 0`**, never outer overhangs!) across **`Front`, `Side`, AND `Rear`** with `10%` rulers — every vertical & horizontal sub-band must lock within **`<= 2–3%`**.
2. **Zoomed 4-Junction Close-Up Audit (`high`-res inspection; match motifs to active `lessons/arch-styles/<style>.md`):**
   - **Junction A — Eave Corner & Overhang Underside:** `0` torn dark soffit triangles, `0` floating rafters/brackets, `0` side-eave sky slits, authentic style corner motifs (zero bare pyramids or `#808080` grey crescents).
   - **Junction B — Front Roof / Entrance Porch Interlock:** Exact porch typology, parallel roof UVs (zero S-waviness), **100% continuous rear hip ridges** into the valley, unclipped entrance signage, stripe-free beveled crest rims.
   - **Junction C — Rear Roof Ranges, Courtyards & Valleys:** Every Sheet 2B rear mass/courtyard present, **100% continuous gable verge ribs**, stripe-free 3/4 ridge finial bevel rims, `0` poking attic decks.
   - **Junction D — Gable Symmetry, 90° Rim Edge, Low Underside (`-low`) & `Y = 0` Grounding (`L-MESH-11`):** Symmetric gables (`0.0 mm` pediment-to-soffit seam), stripe-free 90° finial edge, authentic gable/apex ornaments, uniform planar masonry UVs, **low underside `-low` capture (`0` inverted/hollow faces or coplanar Z-fighting)**, and `1.70 m` scale match.
3. **Ref-vs-3D Isometric Sheet + Live In-Scene Before-vs-After:** Verify surface/weathering density, lighting, hue, and grounding inside the target Region Scene (`0` layout drift).

## 3. Strict Reject/Redo Loop Before `HC-2`

If **ANY** check fails, **do not present to the user yet** — trace the failing step (`u3d-ref-blueprint`, `u3d-material-textures`, `u3d-foliage-craft`, or `u3d-mesh-architecture`), fix, rebuild, and re-run Step 8 until spotless, then stop at **`HC-2`**.

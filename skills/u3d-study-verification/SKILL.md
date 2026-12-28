---
name: u3d-study-verification
description: "Specialized Stage 2 verification skill (Step 8 of u3d-asset-generation): isolated Study Scene beside PF_Ref_Human170, distortion-free 1280x720 (16:9) RenderTexture captures, Plinth-Anchored 50/50 Front/Side/Rear sub-band overlays, 4-view lineup, zoomed 4-junction mesh self-audit, AuditMobileBudget, and Reject/Redo loop BEFORE HC-2."
---

# Study Verification, Plinth Overlay & 4-Junction Self-Audit (`Step 8`)

Execute Step 8 of [u3d-asset-generation](../u3d-asset-generation/SKILL.md) to catch and fix proportion, winding, roof-junction, UV, and material defects before presenting an asset at `HC-2`.

Consult [proportion-and-ref-lessons](../../lessons/proportion-and-ref-lessons.md) (`L-REF-02..05`) and the active `lessons/arch-styles/<style>.md` when diagnosing defects.

## 1. Automated Geometry Audit & Distortion-Free Study Capture (`AssetStudyTools.cs`)

Mount Study Scenes in `Assets/_AI_Generated/Maps/<sceneId>/Scenes/<Name>_Study.unity` (Type B — do not touch `Assets/Scenes/`) or `Assets/Scenes/Studies/<Name>_Study.unity` (Type A). Run `<kit>/scripts/unity/Tools/AssetStudyTools.cs`:

1. **`AuditPrefabGeometryJson("<prefabPath>")`:** Must return `passed: true` (`invertedTriangles == 0`, `coplanarOverlaps == 0`, `negativeScaleNodes == 0`, `bakedStudyHelpers == 0`, `lodGatePassed == true` for Tier A–D LOD tiers & reduction, valid shaders, instancing, Colliders & skirt).
2. **`CaptureStudySheetJson("<prefabPath>", "<outDir>", saveStudyScene, "<studyScenePath>")`:** Forces `LOD0` for 6 distortion-free `1280×720 (16:9)` sRGB views (`Front`, `Side`, `Rear`, `TopDown`, `Iso`, `Low`) beside `PF_Ref_Human170` + `#808080` `StudyOnly_Y0_GroundBaseline` (`L-REF-03/05`), outputs `--ren-plinth` coords, and auto-emits `study-LODs.png` (`LOD0|LOD1|LOD2` strip) when multi-tier LODs exist.
3. **`AuditMobileBudget.RunJson`:** Confirm `passed: true`, `0` errors, `0` warnings, Tier A–D LODs, and primitive Colliders.

## 2. Six-Axis Visual & 4-Junction Proof Sheets

Assemble proof sheets via `build_contact_sheet.py` and inspect every image before `HC-2`:

1. **Plinth-Anchored 50/50 Elevation Overlay (`<= 2–3%`, `L-REF-02`) + 4-View Lineup:** Run `<kit>/scripts/python/overlay_compare.py <turnaroundPanel> <studyShot> --mode plinth --ren-plinth <coords> --out <overlay.png>` across `Front`, `Side`, and `Rear`. Verify every vertical/horizontal sub-band (plinth, facade, eaves/porch, wings, main roof, rear massing, sky gaps) aligns within `<= 2–3%` (never rely only on outer bbox `H/W`).
2. **High-Res Zoomed 4-Junction Audit** (check motifs against active `lessons/arch-styles/<style>.md`):
   - **(A) Eave Corner & Overhang Underside:** Clean multi-segment soffits, grounded rafters/brackets, zero side-eave sky slits, authentic corner details.
   - **(B) Front Entrance / Porch Valley:** Matching porch typology, parallel roof UVs, 100% continuous rear hip ridges into valleys, stripe-free 2.5D crest rims.
   - **(C) Rear Roof Ranges, Courtyards & Valleys:** All Sheet 2B rear masses/courtyards present, continuous verge ribs, no poking attic boxes.
   - **(D) Gable Symmetry, `study-Low.png` Underside & `Y = 0` Grounding (`L-MESH-11`):** Symmetric gables, 0 mm pediment seam, uniform planar masonry UVs, solid undersides (`0` inverted faces/Z-fighting), `1.70 m` scale match.
3. **Six-Axis Check & In-Scene Ref-vs-3D:** Verify (1) Massing/Footprint, (2) Roof Topology, (3) Facade Rhythm, (4) Material/UV Fidelity (`256–512 px/m`), (5) Grounding/Skirt, and (6) Playable Circulation (`>= 2.0 m` doors/stairs) in the live Region Scene.

## 3. Reject / Redo Loop (Fail-Closed)

Visually inspect `overlay-plinth` (`<= 3%` sub-band & `H/W` error; auto-reject any `> 5%` height/width drift) and all 4 zoomed junctions before stopping at `HC-2`. Any boxy/box-stacked Hero Focal Point (mask, dragon head, skull, statue) or missing turnaround motif is an automatic **REJECT**—trace back to `u3d-ref-blueprint`, `u3d-material-textures`, `u3d-foliage-craft`, or `u3d-mesh-architecture`, fix, rebuild, and re-run Step 8 until spotless. For complex Heroes, split into **Part A (Steps 1–4 + 2.5D Cutout Plates)** and **Part B (Steps 5–8 + Self-Fix Loop)** so timeouts never skip visual QA—then **STOP at `HC-2`**.

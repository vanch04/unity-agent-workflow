---
name: u3d-study-verification
description: "Specialized Stage 2 verification skill (Step 8 of u3d-asset-generation): isolated Study Scene beside PF_Ref_Human170, distortion-free 1280x720 (16:9) RenderTexture captures, Plinth-Anchored 50/50 Front/Side/Rear sub-band overlays, 4-view lineup, zoomed 4-junction mesh self-audit, AuditMobileBudget, and Reject/Redo loop BEFORE HC-2."
---

# Isolated Study Verification, 50/50 Sub-Band Overlay & 4-Junction Self-Audit

Execute **Step 8** of [u3d-asset-generation](../u3d-asset-generation/SKILL.md) to catch and eliminate EVERY proportion, roof-junction, UV, rim-stripe, and material defect **BEFORE** presenting an asset to the user at **`HC-2`**.

Read [6-axis & 4-junction audit matrix](references/six-axis-and-junction-audit.md) and [proportion-and-ref-lessons](../../lessons/proportion-and-ref-lessons.md) for full pass/fail criteria and reject-loop routing.

## 1. Study Scene & Distortion-Free `16:9` Capture Contract

- Mount the Nested Prefab at `(0, 0, 0)` in `Assets/Scenes/Studies/<Name>_Study.unity` beside `PF_Ref_Human170` with neutral studio lighting (`#808080` clear color, zero heavy Volume grading).
- **Study-Only `Y = 0` Ground Baseline (`L-REF-05`):** Place a flat neutral `#808080` Unlit `StudyOnly_Y0_GroundBaseline` slab (`Y = -0.80..0.00 m`) sized strictly **INSIDE** the camera distance (e.g., `22×22 m` when ortho cameras sit at `26 m`) so cameras never enter the cube and back-face cull it — cleanly hiding the `-0.45 m` terrain skirt without ever baking the slab into the Prefab!
- **MANDATORY `RenderTexture` Capture (`1280×720`, `aspect = 16f / 9f`, `L-REF-03`):** **NEVER** rely on `unity command capture game_view` for orthographic proportion review when the Editor Game View tab is docked at a non-16:9 aspect. Render Study PNGs via `new RenderTexture(1280, 720, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB)` with explicit `cam.aspect = 16f / 9f`.

## 2. Mandatory Multi-Scale Inspection Sheets (Self-Audit EVERY Pixel!)

Build and visually inspect all proof sheets via `<kit>/scripts/python/build_contact_sheet.py` plus `<kit>/scripts/unity/Checks/AuditMobileBudget.cs` (`passed: true`, `0` errors, `0` warnings):

1. **Plinth-Anchored 50/50 Sub-Band Elevation Overlay (`<slug>-elevation-overlay.png`, `L-REF-02`) + 4-View Lineup (`<slug>-turnaround-lineup.png`):**
   - Pair `Turnaround Front` vs `3D Front`, `Side` vs `3D Side`, `Rear` vs `3D Rear`, and `90° Top-Down Roof Plan` vs `3D Top-Down` side-by-side.
   - **NEVER rely ONLY on outer bbox `H/W <= 5%`!** Composite a **Plinth-Anchored 50/50 alpha overlay** (scaled strictly by **Plinth Width & `Y = 0` Plinth Base**, NOT outer eave tips!) across **`Front`, `Side`, AND `Rear`** with `0.5 m / 1.0 m` metric rulers, confirming EVERY internal vertical & horizontal sub-band (`Plinth`, `Colonnade`, `LowerRoof`, `Plaque`, `Porch`, `SideWings`, `MainRoof`, `RearRange/Lightwell`, and sky gaps) locks within **`<= 2–3%`**!
2. **Zoomed 4-Junction Close-Up Audit (HIGH-RES INSPECTION MANDATORY!):**
   - **Junction A — Upturned Eave Corner Underside:** Verify `0` torn dark soffit triangles, `0` floating `Chuan`/`Dougong`, `0` side-eave wing sky slits, authentic carved corner motifs (zero crude pyramids or `#808080` grey crescents!).
   - **Junction B — Front Roof / Porch (`Bao Sha`) Interlock:** Verify exact porch typology, razor-straight parallel tile UVs (zero S-waviness!), **100% continuous golden rear hip ridges** into the valley, unclipped plaque, stripe-free gold-beveled Crest rim.
   - **Junction C — Rear Roof Ranges, Lightwell & Valleys:** Verify every rear roof mass/courtyard from Sheet 2B is present, **100% continuous gable verge ribs**, stripe-free `Chiwen` 3/4 bevel rims, and `0` poking attic decks.
   - **Junction D — Gable Symmetry, 90° Rim Edge, Low Underside (`-low`) & Plinth `Y = 0` Grounding (`L-MESH-11`):** Verify 100% symmetric gables (`0.0 mm` pediment-to-soffit seam), stripe-free 90° finial edge, carved apex pendant (`Xuan Yu`), uniform planar stone UVs on plinth/stairs/kerbs, **low underside `-low` capture (`0` inverted/hollow faces or stone-wood Z-fighting)**, and `1.70 m` scale match.
3. **Ref-vs-3D Isometric Sheet + Live In-Scene Before-vs-After:** Confirm weathered PBR density, lighting, hue, and grounding inside the target Region Scene (`0` layout drift).

## 3. Strict Reject/Redo Loop Before `HC-2`

If **ANY** check fails, **DO NOT present to the user yet** — trace the failing step (`u3d-ref-blueprint` for blind-spot ref/proportion defects, `u3d-material-textures` for texture/weathering/tiling defects, `u3d-foliage-craft` for botanical trunk/canopy defects, or `u3d-mesh-architecture` for geometry/UV/rim/LOD defects), fix it, rebuild, and re-run Step 8 until spotless, then stop at **`HC-2`**.

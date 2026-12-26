# Tier 3 Lessons — Proportions, Multi-View References & Study Verification (`L-REF-01..06`)

> On-demand reference for `u3d-ref-blueprint` and `u3d-study-verification`.

## `L-REF-01` — 5-View Full Coverage (`Template 2A + 2B`) Eliminates Blind-Spot Hallucinations
- **Cause:** Modeling complex multi-roof or asymmetric buildings from a front-only 3-view sheet forces guessing on rear ranges, valleys, and inner courtyards.
- **Fix:** Author both `Template 2A` (`Front + 1.70 m` | `Side` | `Front 3/4 Iso`) and `Template 2B` (`Rear Ortho` | `90° Top-Down Roof Plan` | `Rear 3/4 Iso`) upfront before modeling; lock every roof mass in a Roof Topology Table inside `docs/studies/<slug>.md`.
- **Check:** Turnaround lineup pairs all 4 ortho views (`Front`, `Side`, `Rear`, `TopDown90`) 1:1 against 3D.

## `L-REF-02` — Plinth-Anchored 50/50 Sub-Band Overlay Over Outer-BBox `H/W`
- **Cause:** Opposite internal errors (`-8%` wall + `+10%` roof) cancel out in outer bounding-box `H/W`, and scaling overlays by outer roof eave tips hides plinth/colonnade width drift.
- **Fix:** Align `Front`, `Side`, and `Rear` 50/50 overlays strictly by **Plinth Width & `Y = 0` baseline** using `AssetStudyTools.CaptureStudySheetJson` (`renPlinthForOverlayCompare`) + `overlay_compare.py --mode plinth` (`10%` sub-band rulers); verify every vertical/horizontal sub-band locks within `<= 2–3%`.
- **Check:** Plinth-anchored overlays show zero double-ghosted roofs, plaques, or shifted ridge peaks.

## `L-REF-03` — Distortion-Free `1280×720` (`16:9`) `RenderTexture` Captures
- **Cause:** `unity command capture game_view` inherits the docked Editor Game View aspect ratio and squishes orthographic studies horizontally.
- **Fix:** Capture Study views via `AssetStudyTools.CaptureStudySheetJson` (`new RenderTexture(1280, 720, 24, ARGB32, RenderTextureReadWrite.sRGB)`, explicit `cam.aspect = 16f / 9f`).
- **Check:** `PF_Ref_Human170` and plinth width show identical pixel-per-meter scaling horizontally and vertically.

## `L-REF-04` — Crop-Conditioned Sub-Part Lock (`crop_ref.py`)
- **Cause:** Generating sub-part sheets from text prompts alone or mixing conflicting scene refs invents ornaments absent from the Master Turnaround.
- **Fix:** Crop the target region from the single approved turnaround via `crop_ref.py`, pass that crop into `image-generator` (Template 3), and reject on any motif drift before modeling.
- **Check:** Every modeled ornament traces back directly to the single approved turnaround (`2A + 2B`).

## `L-REF-05` — Camera-Safe Study-Only `Y = 0` Baseline Slab
- **Cause:** Omitting a Study ground occlusion slab exposes `-0.45 m` subterranean skirts, while oversizing the slab past the ortho camera radius causes back-face culling from inside the box (or baking it into the Prefab pollutes live scenes).
- **Fix:** Use `AssetStudyTools.CaptureStudySheetJson`, which mounts a `#808080` Unlit `StudyOnly_Y0_GroundBaseline` strictly inside camera distance and never saves it inside the Prefab (`AuditMobileBudget` & `AssetStudyTools` fail if baked).
- **Check:** `study-Front.png` & `study-Side.png` show a crisp `Y = 0` ground line aligned with `PF_Ref_Human170`'s feet.

## `L-REF-06` — Turnaround-First for All UniqueAssets & Permanent Reference Archival
- **Cause:** Modeling custom props/docks/hero trees straight from blurry scene corners causes silhouette drift, and leaving `image-generator` outputs only in ephemeral session caches loses team provenance.
- **Fix:** Generate a multi-view turnaround before modeling ANY UniqueAsset (architecture, props, or hero foliage) and copy `01-source-crop.png`, `02-turnaround-sheet.jpg`, and raw texture plates into git-tracked `<project>/artifacts/references/<sceneId>/turnarounds/<assetId>/` (or `terrain-details/`).
- **Check:** Every custom asset under `UniqueAssets/` has a matching browsable turnaround folder under `artifacts/references/<sceneId>/`.

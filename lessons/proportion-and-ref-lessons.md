# Tier 3 Lessons — Proportions, Multi-View References & Study Verification

> Read before generating turnarounds (`u3d-ref-blueprint`) or verifying an asset in a Study Scene (`u3d-study-verification`). Keep entries crisp (`<= 12 KB` total).

---

## `L-REF-01` — Mandatory 5-View Turnaround (`Template 2A + 2B`) Eliminates Blind-Spot Hallucinations
- **Symptom:** Back roofs, rear courtyard ranges, or roof valley intersections are missing, invented, or contradictory compared to the game reference.
- **Root Cause:** Generating only a front-biased 3-view sheet (`Front | Side | Front-Iso`) leaves the entire rear facade and roof plan hidden, forcing the modeler to guess blind spots.
- **Proven Fix:** For every multi-roof or asymmetric-rear building, **ALWAYS** generate BOTH **Template 2A** (`Front + 1.70 m` | `Side` | `Front 3/4 Iso` or `Rear`) AND **Template 2B** (`Rear Orthographic` | **`90° Top-Down Orthographic Roof Plan`** | `Rear 3/4 Iso`) anchored to the approved ref before modeling. Never defer `Rear + TopDown90` until after Pass #1!
- **Regression Check:** `docs/studies/<slug>.md` contains a locked Roof Topology Table citing BOTH `2A` and `2B` sheets, and `turnaround-lineup.png` pairs **all 4 ortho views** (`Front`, `Side`, `Rear`, `TopDown90`) 1:1 against 3D!

## `L-REF-02` — Outer-BBox `H/W <= 5%` Trap → Mandatory Plinth-Anchored 50/50 Sub-Band Overlay
- **Symptom:** Numeric outer bounding-box `H/W` passes `<= 5%`, yet human eyes immediately see wrong proportions (short walls, overly tall/steep roofs, cramped spacing, high rear roof blocking sky gaps).
- **Root Cause:** Opposite internal errors (e.g., `-8%` wall height + `+10%` roof height) cancel out in outer `H/W`, AND scaling overlays by **outer upturned eave tips** hides plinth/colonnade width drift if eave overhang differs.
- **Proven Fix:** Always align 50/50 orthographic overlays (`Front`, `Side`, `Rear`) strictly by **Plinth Width & `Y = 0` Plinth Base** (not eave tips!) with `5%–10%` horizontal/vertical rulers, and verify EVERY individual architectural sub-band (`Plinth`, `Colonnade/Wall`, `LowerEave`, `LowerRoofTop`, `Plaque`, `PorchRoof`, `SideWingCenter/Span/Ridge`, `MainHallSpan/Ridge/Chiwen`, `RearRange`, and airy sky gaps) matches within **`<= 2–3%`** BEFORE `HC-2`!
- **Regression Check:** Inspect `<slug>-elevation-overlay.png` (`50/50 Front + Side + Rear` with 10% grid) — zero double-ghosted roofs, plaques, or shifted ridge peaks.

## `L-REF-03` — Distortion-Free `1280×720` (`16:9`) `RenderTexture` vs. Docked Game View Squish
- **Symptom:** All Study orthographic views look `20–30%` thinner/squished horizontally than the turnaround, causing false proportion fixes.
- **Root Cause:** `unity command capture game_view` renders at the docked Editor Game View tab's arbitrary aspect ratio (e.g., `1207×506 = 2.385:1`) and stretches/squishes into `1280×720`.
- **Proven Fix:** Never use `capture game_view` for orthographic Study verification. Render Study PNGs directly to `new RenderTexture(1280, 720, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB)` with explicit `cam.aspect = 16f / 9f` (remember `RenderTexture.sRGB` is read-only — pass `RenderTextureReadWrite.sRGB` to the constructor!).
- **Regression Check:** Measure a known square/cube or verify `1.70 m` human proportions on `study-Front.png` and `study-Side.png` — identical pixel-per-meter ratio horizontally and vertically.

## `L-REF-04` — Crop-Conditioned Sub-Part Lock (`crop_ref.py`) Prevents Motif Drift
- **Symptom:** Sub-part detail sheets invent ornaments (e.g., extra lotus finials on pier tops) that contradict the Master Turnaround.
- **Root Cause:** Generating sub-part sheets from text prompts alone or mixing multiple conflicting scene refs.
- **Proven Fix:** Always crop the exact region from the single approved Master Turnaround with `python -B <kit>/scripts/python/crop_ref.py` first, pass that exact crop into `image-generator` (Template 3), and visually compare the crop against the result before baking PBR or modeling.
- **Regression Check:** Every ornament/motif in the 3D mesh traces directly back to the single Master Turnaround (`2A + 2B`).

## `L-REF-05` — Study-Only `Y = 0` Ground Baseline Slab Sizing
- **Symptom:** The `-0.45 m` subterranean terrain skirt appears dangling below the plinth in `Front`/`Side` Study renders, making the plinth look 1.5× too tall.
- **Root Cause:** Either no Study `Y = 0` occlusion slab exists, OR the slab is `100×100 m` so the orthographic camera at `26 m` sits **inside** the cube and back-face culls it!
- **Proven Fix:** Place a flat `#808080` Unlit `StudyOnly_Y0_GroundBaseline` cube (`Y = -0.80..0.00 m`) sized strictly **inside** the camera orbit radius (e.g., `22 × 0.80 × 22 m` for a `26 m` ortho camera) inside the Study Scene only (never in the Prefab).
- **Regression Check:** `study-Front.png` & `study-Side.png` show a razor-clean `Y = 0` ground line aligned with `PF_Ref_Human170`'s feet.

## `L-REF-06` — Mandatory Turnaround-First for ALL UniqueAssets (Incl. Trees) & Permanent Reference Storage
- **Symptom:** Custom hero props or unique trees (e.g., gnarled courtyard fallen tree, stone quay) drift from the scene ref because modeling started straight from a blurry corner crop, OR generated turnarounds vanish into ephemeral session caches where humans cannot browse or version-control them.
- **Root Cause:** Skipping `Template 2A` turnarounds for "organic/simple" UniqueAssets and leaving `image-generator` outputs only in temporary agent artifact directories instead of the project repo.
- **Proven Fix:** Generate a multi-view turnaround **BEFORE modeling ANY UniqueAsset** (docks, landmarks, AND hero trees/flora!) and **permanently copy** `01-source-crop.png`, `02-turnaround-sheet.jpg`, and raw AI texture plates into git-tracked `<project>/artifacts/references/<sceneId>/turnarounds/<assetId>/` (or `terrain-details/` for ground cutouts; `!artifacts/references/` is whitelisted in `.gitignore`, outside `Assets/` = `0` Unity import overhead).
- **Regression Check:** Every UniqueAsset in `Assets/_AI_Generated/Maps/<sceneId>/UniqueAssets/` has a matching browsable turnaround folder under `artifacts/references/<sceneId>/turnarounds/<assetId>/` verified before `HC-2`.

# Tier 3 Lessons — Level Layout, Spatial Solving & Unity 6 CLI Hygiene

> Read during Stage 1 layout (`u3d-level-layout`, `u3d-camera-terrain-calib`, `u3d-spatial-architecture`) or Stage 4 QA (`u3d-qa-release`). Keep entries crisp (`<= 12 KB` total).

---

## `L-LAY-01` — Pure-Image Calibration & Relief Compensation (Zero Legacy 2D Tilemaps)
- **Symptom:** Level layouts drift 2–6 m from the reference, angles skew `3°–5°`, or upper-tier terraces shift off-target on hilly maps.
- **Root Cause:** Tracing coordinates off an AI-hallucinated 90° top-down image, reading legacy 2D `*_Tilemap` prefabs, or forgetting that an isometric/oblique camera projects elevated ground (`Δy > 0`) horizontally along the view ray.
- **Proven Fix:** Solve exact `ortho_3pt` / `perspective_4pt` homography via `rectify_ground_plane.py`, pick strict `Y = 0` ground-contact anchors (`anchor-check.png`), snap Manhattan structures (`0°/90°`), extract pure-image terrain splats via `rectified_to_terrain_mask.py`, and apply exact relief-projection compensation (`ΔX, ΔZ` along camera view ray for each elevation tier `Δy`) verified on Dual-Scale Macro + Micro 2× `overlay_compare.py`!
- **Regression Check:** Direct-Overlay 50/50 + Sobel edge gate locks buildings/roads/bridges within `<= 2 px` across all elevation tiers.

## `L-LAY-02` — Gate 2.5 Spatial Constraint Solving Catches Micro-Layout Flaws Early
- **Symptom:** Macro overlay looks right from far away, but close-ups reveal buildings clipping into lotus ponds, misaligned flanking pavilions, or dangling wall corners.
- **Root Cause:** Raw hand-picked pixel anchors carry `0.5–2.0 m` noise across blurry regions and lack architectural symmetry/clearance rules.
- **Proven Fix:** Always run `spatial_layout_solver.py` (Gate 2.5) with explicit axial symmetry, bilateral mirror pairs, equal flanking margins, `>= 1.70 m` circulation widths, and flush 90° wall/stair junctions until `audit.passed == true` (`0` errors, `0` warnings) BEFORE final assembly.
- **Regression Check:** Visual `spatial-audit-after.png` shows zero red overlap/gap boxes and green aligned symmetry axes.

## `L-CLI-01` — Unity `6000.7` API & PowerShell 5.1 CLI Gotchas
- **Symptom:** Script compile warnings/errors or exit code `2` when invoking `unity command` / Python helpers on Windows PowerShell 5.1.
- **Root Cause:** Legacy Unity APIs deprecated in `6000.7`, PowerShell 5.1 stripping inner double quotes in JSON `--args`, or wrong flag signatures.
- **Proven Fix:**
  1. Pass `--project-path <path> --caller plugin --skill <skill>` on every `unity command`.
  2. PowerShell 5.1 `--args` quoting: wrap JSON array in single quotes and backslash-escape inner double quotes, e.g. `--args '[\"artifacts/qa-runs/study\"]'`.
  3. `AuditMobileBudget.RunJson` takes **0 arguments** (audits the currently active open scene); `build_contact_sheet.py` takes **positional image paths** + `--cols N --tile WxH --out <path>`.
  4. In Unity `6000.7`, `FindObjectsByType<T>()` replaces `FindObjectsByType<T>(FindObjectsSortMode.None)` (`CS0618`); `RenderTexture.sRGB` is read-only (use `RenderTextureReadWrite.sRGB` constructor arg).
  5. Never chain PowerShell 5.1 commands with `&&` or `||` — use `;` and check `$LASTEXITCODE`.
- **Regression Check:** `0` console errors, `0` compile errors, and Editor cleanly left in `playMode: stopped`, `runInBackground: false`, `autoTick: false`, `sceneDirty: false`.

## `L-CLI-02` — Copy-Before-Optimize, Mandatory AI Asset Report & Worktree Refresh
- **Symptom:** Original team assets get mutated in place, or new sessions lose track of project folders/assets and rescan the entire tree.
- **Root Cause:** Editing library assets outside `Assets/_AI_Generated/` or skipping end-of-milestone exports.
- **Proven Fix:** Treat all team folders strictly read-only; copy into `Assets/_AI_Generated/Optimized/` before optimizing; run `<kit>/scripts/unity/Checks/ExportAiAssetReport.cs` after EVERY edit to `Assets/_AI_Generated/`; run `python -B <kit>/scripts/python/export_context_worktree.py --project <project>` and `python -B <kit>/scripts/python/validate_pack.py --self-test` before handoff.
- **Regression Check:** `artifacts/ai-asset-report.json` reports `allOriginalsIntact: true`, and `<project>/docs/PROJECT_WORKTREE.md` is fresh.

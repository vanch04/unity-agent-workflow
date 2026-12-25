# Tier 3 Lessons — Level Layout, Spatial Solving & Unity 6 CLI Hygiene

> Read during Stage 1 layout (`u3d-level-layout`, `u3d-camera-calib`, `u3d-spatial-architecture`) or Stage 4 QA (`u3d-qa-release`). Keep entries crisp (`<= 12 KB` total).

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

## `L-LAY-03` — Multi-Tier Elevation Parallax & Single-View Isometric Ray Ambiguity
- **Symptom:** On terraced maps (e.g., `ThuyYenMon` lower forecourt vs. upper `CrossPlaza`), lower-tier gates, plazas, and flanking walls shift sideways by `1–5 m` relative to the upper main axis in Top-Down/Play Mode, and continuous perimeter walls tear sideways across cliff steps — **even though `OverviewIso` `overlay_compare.py` looks `100%` pixel-aligned!**
- **Root Cause:** (1) `rectify_ground_plane.py` de-projected lower-tier pixels onto the flat `Y = 0` datum (`ΔX = -Δy · cot(φ) · sin(az)`: at `az=45°, el=30.65°`, a `-3.4 m` drop shifts `+4.06 m` in `+X`!), (2) `placement-catalog.json` stored distorted screen-projected `(x0, z0)` while the C# builder applied a partial runtime `ToWorldCompensated` using an underestimated `yOffset` (`-1.1 / -2.2 m` instead of `-3.4 m`), and (3) **Isometric Ray Ambiguity** — any point sliding along the viewing ray `(X + δy·sx, Y + δy, Z + δy·sz)` maps to the exact same 2D pixel in ONE reference camera!
- **Proven Fix:**
  1. Triangulate every terrace's `groundY` BEFORE picking anchors using **3 cross-checks**: stair step count (`N × 0.17 m`), vertical cliff pixel height (`Δv / (ppm·cos φ)`), and inverse architectural axis lock (`Δy = -ΔX_split / sx`).
  2. Declare `elevationTiers` + per-anchor `tierId`/`groundY` in `ground-anchors.json` so `rectify_ground_plane.py` outputs **True 3D World `(X, Z, groundY)`** (`"coordinateSpace": "world3d"`). Never store `Y=0` screen-projected coords in `placement-catalog.json` or hack `ToWorldCompensated` on buildings/walls in C#!
  3. Break ray ambiguity at Gate 4 with **3 independent views**: `OverviewIso` Overlay + True-3D `TopDown90` + a rotated close-up of every stair/cliff transition.
- **Regression Check:** `OverviewIso` overlay stays within `<= 2 px`, True-3D `TopDown90` shows ONE continuous ceremonial axis (`0` split axes), and rotated cliff close-up shows unbroken walls and flush stairs.

## `L-LAY-04` — Common-Sense Architectural Plausibility Beats Blind Pixel Trust
- **Symptom:** Solver reports `PASS (0 ERRORS, 0 WARNINGS)`, yet a human glances at `spatial-audit-after.png` and spots an obvious absurdity in 1 second (e.g., two parallel ceremonial axes `MainSectAxis = 8.7` and `LowerEntryAxis = 12.6` split by `3.9 m` across a staircase, or an off-center sect gate).
- **Root Cause:** Treating distorted raw pixel measurements as indisputable truth and "legalizing" the error by authoring a second split axis in `spatial-constraints.json`, without running independent architectural common-sense audits.
- **Proven Fix:** Always run `spatial_layout_solver.py` with `--calib` so built-in Plausibility Audits (`SUSPECT_SPLIT_AXIS` with `impliedDeltaY`, `WALL_STEP_JOG`, `CATALOG_MIXES_SCREEN_RELIEF`, `ENCLOSURE_ASYMMETRY`, `STAIR_SLOPE_IMPLAUSIBLE`) block absurd floor plans automatically — and complete the 5-question Pre-`HC-1` Human Sanity Review on the bare 90° blueprint before asking for approval.
- **Regression Check:** `0` unexcused `SUSPECT_SPLIT_AXIS` / `WALL_STEP_JOG` / `CATALOG_MIXES_SCREEN_RELIEF` errors, balanced gate enclosures, and verified stair slopes (`0.16–0.78`).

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
- **Proven Fix:** Treat all team folders strictly read-only; copy into `Assets/_AI_Generated/Optimized/` before optimizing; run `<kit>/scripts/unity/Checks/ExportAiAssetReport.cs` after EVERY edit to `Assets/_AI_Generated/`; run `python -B <kit>/scripts/python/export_context_worktree.py --project <project>` and `python -B <kit>/scripts/python/validate_pack.py --self-test` before handoff. When a project helper/builder proves reusable across projects and the user confirms the approach, promote a generalized copy out to `<kit>/scripts/` (see `scripts/README.md` §3) instead of rewriting it in every future project.
- **Regression Check:** `artifacts/ai-asset-report.json` reports `allOriginalsIntact: true`, and `<project>/docs/PROJECT_WORKTREE.md` is fresh.

## `L-CLI-03` — Anti-Context-Overflow Asset Indexing (2-Tier Summary + Offline Query + `Hash128` Cache)
- **Symptom:** Reading `asset-library-catalog.json` or `artifacts/ai-asset-report.json` directly floods LLM context (`~100K` tokens for just 500 assets; `~1M` tokens for 5,000 assets), burns quota, or re-instantiating thousands of FBXs slows re-indexing to minutes.
- **Root Cause:** Treating a full asset database JSON as a human-readable Markdown note instead of a structured database queried offline.
- **Proven Fix:**
  1. Run `IndexAssetLibrary.IndexToJson` (incremental by `GUID` + `AssetDatabase.GetAssetDependencyHash`, unloading unused assets every 100 fresh inspects) to emit BOTH `asset-library-summary.json` (`< 3 KB`) and `asset-library-catalog.json`.
  2. **NEVER `read_file` full `asset-library-catalog.json` or `artifacts/ai-asset-report.json`.** Read `asset-library-summary.json` / compact `artifacts/ai-asset-report.md` (`<= 8 KB`), then query Top-12..20 candidates via `python -B <kit>/scripts/python/query_asset_catalog.py` (`--target-size WxDxH`, `--category`, `--region`, `--format paths`), and visually confirm 1 contact sheet via `IndexAssetLibrary.RenderSpecificPathsJson`.
- **Regression Check:** Second consecutive `IndexToJson` run reports `reusedFromCacheCount == totalAssets` (`< 1 s`), `asset-library-summary.json < 4 KB`, and every catalog query returns `< 800 tokens`.

## `L-CLI-04` — Multi-Scene Production Isolation (`SCENES_INDEX.json` + Per-Scene Box)
- **Symptom:** On real projects with `10–100+` scenes, a single shared `game-progress.md` and flat `docs/studies/` / `Data/Layout/` folders bloat to tens of thousands of tokens and cause agents to read or mix up unrelated maps.
- **Root Cause:** Storing per-scene logs, calibrations, builders, and references in flat project-wide directories instead of scene-scoped boxes.
- **Proven Fix:** Bootstrap every project & map via `<kit>/scripts/unity/Checks/BootstrapAiSandbox.cs` (`InitProjectJson` + `InitSceneJson`), splitting `Assets/_AI_Generated/Shared/` (reusable assets) from `Assets/_AI_Generated/Maps/<sceneId>/` (map-only scenes/data/terrain/unique landmarks), with `docs/SCENES_INDEX.json` (`< 3 KB`) routing strictly to `docs/scenes/<sceneId>/{SCENE_CONTEXT.md,production-plan.md}` and `AgentBuilders/scenes/<sceneId>/`. Keep `export_context_worktree.py` collapsing `Maps/` and `scenes/` to 1 summary line per map.
- **Regression Check:** Starting a session on 1 scene out of 50+ loads only `PROJECT_CONTEXT.md` + `SCENES_INDEX.json` + that scene's `SCENE_CONTEXT.md` (`~2.5–3.5K` tokens total) with zero cross-scene reads.

# Production Plan & Stage Ledger — `<MAP_OR_SLICE_NAME>`

> **Rule (Interactive Stage-Gated Workflow):** Never execute an entire map/scene from raw reference to final QA in a single uninterrupted run. Complete each stage cleanly, update this checklist on disk (so context never decays across `/compact` or new sessions), and **STOP at each Human Checkpoint (`HC-0` → `HC-3`)** for explicit user confirmation!

## 0. Kickoff Scope & Locked Decisions (`HC-0`)

- **Project Path & Archetype:** `<project>` (Type A Greenfield URP Mobile | Type B Library-First BIRP/URP)
- **Active Render Pipeline & Unity Version:** `URP 17.x` / `BIRP` · `Unity 6000.x`
- **Source References:**
  - `<ref-1>` (`W × H` — overview / closeup / blurry zones needing Template 1 Ref Clarification)
- **Locked `STYLE_ANCHOR`:** `<Exact art direction, materials, lighting, palette copied verbatim into all image-generator prompts>`
- **Human Decisions Locked at `HC-0`:**
  - **Target Scope:** `<Stage 1 Layout Only | Stage 1 + 1st Hero Asset Benchmark | Full Stage-by-Stage Production>`
  - **Asset Strategy:** `<Type A: Full 8-step u3d-asset-generation (max 1-2 assets/batch) | Type B: Copy-Before-Optimize library + scratch only for missing gaps>`
  - **First Hero Benchmark Asset:** `<Asset ID, e.g. PF_TYM_GrandHall>`

---

## Stage 1 — Ref Clarification, Spatial Calibration, Constraint Solving & Graybox Gate (`HC-1`)

- [ ] **Gate 1 — Ref Clarification:** Clarify blurry zones via `crop_ref.py` + Template 1 (0% layout drift)
- [ ] **Gate 2 — Calibration & Mask:** Solve camera via `rectify_ground_plane.py` (`reprojectionErrorPx < 1.5 px`), extract pure-image terrain mask (`rectified_to_terrain_mask.py`, ZERO legacy 2D Tilemap), pick strict `Y=0` anchors (`anchor-check.png`)
- [ ] **Gate 2.5 — Spatial Architecture (`u3d-spatial-architecture`):** Run `spatial_layout_solver.py` (`--analyze` → `spatial-constraints.json` → `--solve` + `--audit`), pass `0` errors on `spatial-audit.png`
- [ ] **Gate 4 — Dual-Scale Graybox Gate:** Build Terrain + Graybox scene, verify Macro + Micro 2× `overlay_compare.py`
- [ ] **⏸ `HC-1` USER APPROVAL:** Layout Graybox & Spatial Audit approved before producing/swapping final assets

---

## Stage 2 — Asset Production Ledger (`u3d-asset-generation` / `u3d-asset-library-ops`) (`HC-2`)

> **NO SILENT DOWNGRADE RULE:** For Type A / scratch assets, EVERY Hero & Secondary asset MUST complete all 8 steps (`Turnaround -> Crop Sub-Part & Blueprint -> image_to_pbr.py Carved PBR & 2.5D Contours -> Part Mesh at 50–85% LOD0 budget -> Complexity-Driven LODs -> Nested Prefab -> Study Scene 6-view Ref-vs-3D -> AuditMobileBudget`). Produce **at most 1–2 assets per batch** and **STOP at `HC-2`** for user approval!

| Asset ID | Tier | Budget (LOD0) | Turnaround | Blueprint | Image-to-PBR / Contours | Part Mesh & LODs | Study Ref-vs-3D | `HC-2` Approved |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `<PF_Hero_Main>` | Hero | `<= 6,500` | `[ ]` | `[ ]` | `[ ]` | `[ ]` | `[ ]` | `[ ]` |
| `<PF_Sec_Wing>` | Secondary | `<= 3,000` | `[ ]` | `[ ]` | `[ ]` | `[ ]` | `[ ]` | `[ ]` |
| `<PF_Foliage_Hero>` | Hero Foliage | `<= 1,500` | `[ ]` | `[ ]` | `[ ]` | `[ ]` | `[ ]` | `[ ]` |

---

## Stage 3 — Final World Assembly, Lighting & Visual Comparison (`HC-3`)

- [ ] Mount ONLY approved Prefabs (ZERO post-gate `(x, z)` / `yawDeg` drift) onto sculpted/painted 4-layer Terrain
- [ ] Tune lighting, Volume profile, water/foliage, and capture Macro + Micro 2× + Ref-matched Closeup sheets
- [ ] **⏸ `HC-3` USER APPROVAL:** Visual look, lighting, and ref fidelity approved before final QA sign-off

---

## Stage 4 — Three-Tier QA, Play Mode, AI Asset Report & Worktree Handoff

- [ ] `AuditMobileBudget` PASS (`0` errors, pipeline-appropriate profile)
- [ ] Play Mode loop PASS (`job wait` `Time.frameCount`, `SampleSceneProbe`, `compare_captures.py`, flags & Play Mode reverted)
- [ ] `ExportAiAssetReport.cs` PASS (`artifacts/ai-asset-report.md` & `.json`, `allOriginalsIntact: true`)
- [ ] `0` new console errors, `validate_pack.py --self-test` PASS, `export_context_worktree.py --project "<project>"`, and `artifacts/game-progress.md` updated

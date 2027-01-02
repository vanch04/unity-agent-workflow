# Kit v6.0 Scripts Reference

All scripts are invoked directly from `<kit>/scripts/` without copying into target Unity projects.

## 1. Unified Python Orchestrator (`scripts/orchestrator/`)
| Script | Role |
| :--- | :--- |
| `runner.py` | Single pure-Python async DAG runner (`--mode cli / batch / status / --self-test`): parallel Blender workers + serialized Unity lock, 3-second **Unity Study Capture Hook**, isolated Blind QA Sandbox, 429 quota pause, `pauseAfter` checkpoints, and Dashboard live log/PID sync. |
| `dag.py` | Pure-stdlib DAG validator (cycle/duplicate/missing-dep detection) and async wave scheduler. |
| `precheck.py` | Lean 0-token hard technical invariant checker (enforces real Unity Study renders, `Normals=Import`, `Cascade 0 <= 60 m`, `0` geo/budget/console errors — zero Goodhart cosmetic traps). |
| `config/roles.json` | 5 roles (`director`, `layout`, `lookdev`, `assets`, `assembly`, `qa`) + 4 Unity-Render Blind QA critics (`qa-layout`, `qa-lookdev`, `qa-asset`, `qa-world`). |

## 2. Dashboard MCP App (`scripts/mcp/`)
| Script | Role |
| :--- | :--- |
| `u3d_workflow_mcp.py` | Pure-Python MCP stdio server powering the live Side Pane & Sidebar UI (polls `pipeline.json`, `runs/`, `presets/`, starts/stops `runner.py` & `intake_map_folder.py`, edits step config & 2-layer Art Direction). |
| `dashboard_app.html` | Interactive DAG + Evidence/Turnaround Gallery + Step Form Editor + Art Direction Picker UI. |

## 3. Deterministic Unity Engine Tools & Checks (`scripts/unity/`)
| Script | Role |
| :--- | :--- |
| `Tools/LookdevPresetEngine.cs` | Applies `lookdev-profile.json` + `material-library.json` deterministically (Sun/Ambient, URP `Cascade 0 <= 40 m`, SSAO, persistent ACES `VolumeProfile`, clean `SharedPlates` materials). |
| `Tools/AssetStudyTools.cs` | `ImportAndCaptureUnityStudyJson` (real Unity Lighting + ACES `1280×720` Hero 3/4, `1920×1080` Turnaround, `1440×480` LODs + `asset-audit.json`), `WireMultiLodPrefabsJson`, `AuditPrefabGeometryJson`. |
| `Tools/LevelAssemblyTools.cs` | Data-driven JSON scene assembly with grounded `Slot_*` wrappers and read-only source placement. |
| `Tools/FloraAndTerrainTools.cs` | Terrain splat, contact AO, grass detail (`DetailRenderMode.Grass`, `useInstancing = false`), and forest scatter. |
| `Tools/GenericLayoutBuilder.cs` | Calibrated Terrain + Graybox layout builder. |
| `Checks/VerifySceneGeometry.cs` | Hard geometry/grounding/dock/prefab/shader auditor (`geo.json`). |
| `Checks/AuditMobileBudget.cs` | Per-instance & scene-wide LOD0 triangle, TerrainLayer, collider, and `>= 85%` Grove forest budget auditor (`budget.json`). |
| `Checks/SampleSceneProbe.cs` | Play Mode & LookDev Integrity probe (`recalculatedNormalMapMeshes`, `cascade0RangeMeters`, ACES, console errors). |
| `Checks/BootstrapAiSandbox.cs` | Scaffolds isolated `Assets/_AI_Generated/Maps/<sceneId>/` and `docs/SCENES_INDEX.json`. |
| `Checks/ExportAiAssetReport.cs` | Audits `Assets/_AI_Generated/` and proves `allOriginalsIntact == true`. |
| `Checks/IndexAssetLibrary.cs` | Incremental Hash128 indexer for Type B artist libraries. |

## 4. Blender & Python Utilities (`scripts/blender/`, `scripts/python/`)
- **Blender (`u3d_blender_lib/`):** Modular architecture primitives (`arch_primitives.py`), mesh/LOD export (`mesh_ops.py`, `lod_export.py`), organic retopo & clean white-gutter Cycles transfer (`highpoly_bake.py`, `uv_bake.py`), plus golden templates (`golden_arch_hero.py`, `golden_organic_sculpt.py`).
- **Python Utilities (`scripts/python/`):** `validate_pack.py`, `lint_shaders.py`, `image_to_pbr.py`, `rectify_ground_plane.py`, `rectified_to_terrain_mask.py`, `spatial_layout_solver.py`, `overlay_compare.py`, `crop_ref.py`, `build_contact_sheet.py`, `compare_captures.py`, `query_asset_catalog.py`, `intake_map_folder.py`, `export_context_worktree.py`, `u3d_pretool_guard.py`.

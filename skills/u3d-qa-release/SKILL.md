---
name: u3d-qa-release
description: "Verify Unity 6 changes through three-tier testing (console/compile, EditMode/PlayMode tests, and CLI Play-mode captures), Web/Desktop builds, Git hygiene, and authorized releases."
---

# Unity QA and Release

Verify scene and runtime behavior with real Unity Editor/Player evidence and report exact build, Git, and deployment status.

Read [Play-mode QA loop](references/playmode-qa-loop.md) before live visual captures, [build, Web, and release](references/build-web-and-release.md) before builds/handoff, and [VERIFICATION_CONTRACTS.md](../../docs/VERIFICATION_CONTRACTS.md) for numeric tolerances.

## Four-Tier Verification

1. **Tier 0 (Static & Tooling):** Run `validate_pack.py --self-test` on kit edits, script `--self-test`s, and `script run --dry-run` on `<project>/AgentBuilders/`.
2. **Tier 1 (Per-Stage Isolated Blind QA — Before `HC-1`/`HC-2`/`HC-3`):**
   - **Geometry, Shader & Console Hygiene:** Run `VerifySceneGeometry.cs` (`passed: true`, `errorCount: 0`), check `console get --since <cursor> --level error` (`0` new errors/warnings), verify Ortho-safety on all depth-faded transparent/mist shaders (`unity_OrthoParams.w` branch), and run `ExportAiAssetReport.cs` after `Assets/_AI_Generated/` changes.
   - **Mandatory Stress & Blind QA Evidence:** Capture `OverviewIso`, `TopDown90`, **Eye-Level 1:1 close-ups per zone**, **Stress Cameras** (world origin `(0,0,0)`, under-bridge, waterline via `QaCaptureAndInspectTools.cs`), quick HUD/Inspector checks via `unity command capture game_view|scene_view|editor_window`, and `verify_terrain_grass_blend.py` (`OFF vs ON` in `Slice 3D`). Stage into `qa-sandbox/` so 0-token `qa_precheck.py` runs first, then hand visual proof ONLY to the isolated Blind QA Critic (`scripts/orchestrator/qa-skills/qa-*.md`).
   - Run targeted EditMode / PlayMode NUnit tests (`unity command test run`) whenever runtime C# changes.
3. **Tier 2 (Play Mode Captures & Probes):** Check `editor status` first (stop if `blocked_by_dialog`), enable `set_auto_tick` and `set_run_in_background`, enter Play Mode, inspect live state via `script eval --auto-import` or `SampleSceneProbe.cs`, capture into gitignored `artifacts/qa-runs/<run>/`, stop Play Mode, and revert both temporary flags. Verify reversible resets (`--max-mean-delta 2.0`) and active transitions (`--min-changed`) via `compare_captures.py`, assemble grids with `build_contact_sheet.py`, and inspect (including [compare.html](../../docs/templates/compare.html)).
4. **Tier 3 (Milestones & Builds):** Audit the Build Report, apply `optimize-web` checks for WebGL/WebGPU (`Content-Encoding`, Chrome + Safari), and complete the `craft-game-floors` Visual Scorecard for playable releases.

## Handoff Discipline

- Protect `artifacts/qa-baseline/`; keep verification probes in `<kit>/scripts/unity/Checks/` (zero temp debug logs left in `Assets/`).
- Refresh `<project>/docs/PROJECT_WORKTREE.md` (`export_context_worktree.py`) and update `SCENE_CONTEXT.md` / `production-plan.md`.
- Confirm every added/moved Unity asset includes its `.meta` and gitignored folders (`Library/`, `Temp/`, `obj/`, `Build/`, `artifacts/qa-runs/`) stay excluded. Ask explicit user approval before pushing or publishing.

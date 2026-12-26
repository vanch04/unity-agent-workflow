---
name: u3d-qa-release
description: "Verify Unity 6 changes through three-tier testing (console/compile, EditMode/PlayMode tests, and CLI Play-mode captures), Web/Desktop builds, Git hygiene, and authorized releases."
---

# Unity QA and Release

Verify scene and runtime behavior with real Unity Editor/Player evidence and report exact build, Git, and deployment status.

Read [Play-mode QA loop](references/playmode-qa-loop.md) before live visual captures, [build, Web, and release](references/build-web-and-release.md) before builds/handoff, and [VERIFICATION_CONTRACTS.md](../../docs/VERIFICATION_CONTRACTS.md) for numeric tolerances.

## Four-Tier Verification

1. **Tier 0 (Static & Tooling):** Run `validate_pack.py --self-test` on kit edits, script `--self-test`s, and `script run --dry-run` on `<project>/AgentBuilders/`.
2. **Tier 1 (Pre-HC Self-QA — Before `HC-1`/`HC-2`/`HC-3`):**
   - **Geometry & Hygiene:** Run `VerifySceneGeometry.cs` (`passed: true`, `errorCount: 0`), check `console get -- --since <cursor>` (`0` new errors/warnings), and run `ExportAiAssetReport.cs` after `Assets/_AI_Generated/` changes. *(Run `AuditMobileBudget.cs` on Type A scratch or explicit Optimization Passes only.)*
   - **Visual Audit & Auto-Fix Loop:** Capture `OverviewIso`, `TopDown90`, zone `Ref ↔ 3D`, and seam/dock/shore close-ups (`LevelAssemblyTools.CaptureSelfQaViewsJson`), plus `verify_terrain_grass_blend.py` (`OFF vs ON` grass close-ups in `Slice 3D`). Inspect every PNG via `read_file` (coastline, water, ref silhouette, wall/fence seams, dock/boat contact, ecological foliage/grass blend, lighting contrast) and self-fix clear defects internally (2–3 passes) before user review.
   - Run targeted EditMode / PlayMode NUnit tests (`unity command test run`) whenever runtime C# changes.
3. **Tier 2 (Play Mode Captures & Probes):** Check `editor status` first, enable `set_auto_tick` and `set_run_in_background`, enter Play Mode, wait for frame advance (`Time.frameCount`), capture into gitignored `artifacts/qa-runs/<run>/`, run `SampleSceneProbe.cs`, stop Play Mode, and revert both temporary flags. Verify reversible resets (`--max-mean-delta 2.0`) and active transitions (`--min-changed`) via `compare_captures.py`, assemble grids with `build_contact_sheet.py`, and inspect (including [compare.html](../../docs/templates/compare.html)).
4. **Tier 3 (Milestones & Builds):** Audit the Build Report, apply `optimize-web` checks for WebGL/WebGPU (`Content-Encoding`, Chrome + Safari), and complete the `craft-game-floors` Visual Scorecard for playable releases.

## Handoff Discipline

- Protect `artifacts/qa-baseline/`; keep verification probes in `<kit>/scripts/unity/Checks/` (zero temp debug logs left in `Assets/`).
- Refresh `<project>/docs/PROJECT_WORKTREE.md` (`export_context_worktree.py`) and update `SCENE_CONTEXT.md` / `production-plan.md`.
- Confirm every added/moved Unity asset includes its `.meta` and gitignored folders (`Library/`, `Temp/`, `obj/`, `Build/`, `artifacts/qa-runs/`) stay excluded. Ask explicit user approval before pushing or publishing.

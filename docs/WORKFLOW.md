# Development, QA, and Release Workflow (Unity 6)

## 1. Environment bootstrap (new machine or new project)

1. Install **Unity CLI** (`unity --version`; check updates with `unity self-update --check --format json`) and **Unity 6** (URP 3D template; avoid `6000.5.0`–`6000.5.2`).
2. Confirm sign-in, license, and Editor Terms with explicit user approval (`unity auth status --format json`, `unity license status --format json`).
3. Install `com.unity.pipeline` into the project before opening the Editor:
   ```bash
   unity pipeline install --project-path <project>
   unity open <project>
   unity status --until-ready --project-path <project> --format json
   ```
4. Read `AGENTS.md`, `docs/WORKSPACE_WORKTREE.md`, `docs/PROJECT_STRUCTURE_RULES.md`, `projects/<name>/docs/PROJECT_CONTEXT.md`, `projects/<name>/docs/PROJECT_WORKTREE.md`, `docs/DECOMPOSITION_PLAYBOOK.md`, and `projects/<name>/artifacts/game-progress.md`. Check `git status` and create a feature branch before editing.
5. Validate the local skill pack and QA scripts whenever `agent/skills/` or `agent/scripts/` changes:
   ```bash
   python -B agent/scripts/python/validate_pack.py --self-test
   python -B agent/scripts/python/export_context_worktree.py --self-test
   python -B agent/scripts/python/rectify_ground_plane.py --self-test
   python -B agent/scripts/python/overlay_compare.py --self-test
   python -B agent/scripts/python/compare_captures.py --self-test
   python -B agent/scripts/python/build_contact_sheet.py --self-test
   ```

## 2. Fast local iteration loop (Decompose Before Editing)

Before touching code or scenes, identify which single slice you are delivering (see [DECOMPOSITION_PLAYBOOK.md](DECOMPOSITION_PLAYBOOK.md)) and separate Data Catalogs, Builders, Placement, and Probes. Always pass `--project-path <project>` and `--caller plugin --skill <skill-name>` on every `unity command` call.

### A. Procedural / bulk scene construction (NO domain reload)
Put project-specific builders outside `Assets/` under `projects/<name>/AgentBuilders/` (templates live at `agent/scripts/unity/Templates/`). Iterate in ~1–2 seconds without recompiling the whole Unity project:
```bash
unity command script run --project-path projects/<name> --caller plugin --skill u3d-reference-architecture -- \
  --file AgentBuilders/BuildAsset.cs --dry-run
unity command script run --project-path projects/<name> --caller plugin --skill u3d-reference-architecture -- \
  --file AgentBuilders/BuildAsset.cs --entry BuildAsset.Build
```
Builders update Mesh `.asset` files in-place inside `Assets/_AI_Generated/` (preserving GUIDs), bind URP Lit / Shader Graph materials, write Prefabs into `Assets/_AI_Generated/Prefabs/`, then save the active scene (`unity command scene save --project-path projects/<name> --caller plugin --skill u3d-reference-architecture`).

### B. Runtime C# / Shader changes (inside `Assets/`)
1. Record the console cursor first:
   ```bash
   unity command console status --project-path <project> --caller plugin --skill u3d-scene-director --format json
   ```
2. Edit C# scripts or shaders, then recompile:
   ```bash
   unity command script recompile --project-path <project> --caller plugin --skill u3d-scene-director
   unity command script recompile_status --project-path <project> --caller plugin --skill u3d-scene-director
   ```
3. For rapid live gameplay tweaking without leaving Play Mode, mark target methods `[MethodReload]` before entering Play Mode and patch with `unity command script.methodreload reload --project-path <project> --caller plugin --skill u3d-interaction --filename <file>`, or inspect/tune via `unity command script eval`.
4. Never edit `Packages/manifest.json` or `ProjectSettings/ProjectSettings.asset` by hand.

## 3. Multi-tier validation before handoff

See [VERIFICATION_CONTRACTS.md](VERIFICATION_CONTRACTS.md) for the exact `RuntimeMetrics` JSON schema, `ScenarioRunner` mappings, and quantitative tolerances.

### Tier 1 — Compile, console, and pure-logic / runtime tests (always run)
```bash
unity command console get --project-path <project> --caller plugin --skill u3d-qa-release -- --since <cursor> --level error
unity command test run --project-path <project> --caller plugin --skill u3d-qa-release --mode editor --filter Jx3d.EditMode
unity command test run --project-path <project> --caller plugin --skill u3d-qa-release --mode playmode --async-tests true --filter Jx3d.PlayMode
unity command test status --project-path <project> --caller plugin --skill u3d-qa-release --detail failures
```
Confirm zero console errors (`groundTruth.consoleErrors == 0`, `compilationFailed == false`) and all relevant tests green (EditMode covers pure-C# `CoordBridge` and deterministic 300s × 3-seed simulation replay; PlayMode covers physics/IK/camera invariants).

### Tier 2 — Play-mode verification & visual evidence (for scene, shader, camera, UI, or animation changes)
1. Check `unity command editor status --project-path <project> --caller plugin --skill u3d-qa-release --format json`. If the user is already in Play Mode, do not hijack their session.
2. Enable background ticking so an unfocused Editor does not stall at frame 1:
   ```bash
   unity command editor set_auto_tick --project-path <project> --caller plugin --skill u3d-qa-release
   unity command editor.playmode set_run_in_background --project-path <project> --caller plugin --skill u3d-qa-release
   ```
3. Enter Play Mode and wait until Pipeline reconnects:
   ```bash
   unity command editor.playmode start --project-path <project> --caller plugin --skill u3d-qa-release
   unity status --until-ready --project-path <project> --format json
   ```
4. Prove frames are genuinely advancing before capturing:
   ```bash
   unity command job wait --project-path <project> --caller plugin --skill u3d-qa-release -- \
     --condition '{"member":"UnityEngine.Time.frameCount","op":"changed"}' --timeout 10
   ```
5. Capture into a fresh gitignored run directory (`--source camera` when Windows desktop may be locked; `--source screen` when capturing Overlay UI on an unlocked desktop):
   ```bash
   unity command capture game_view --project-path <project> --caller plugin --skill u3d-qa-release -- \
     --source screen --output-path artifacts/qa-runs/<run>/hero.png
   ```
6. Read runtime metrics and grounding audits via shared out-of-Assets probes (`agent/scripts/unity/Checks/` — never copy into sub-projects!), and verify zero new runtime errors:
   ```bash
   unity command script run --project-path projects/<name> --caller plugin --skill u3d-qa-release -- \
     --file "..\..\agent\scripts\unity\Checks\SampleSceneProbe.cs" --entry SampleSceneProbe.SnapshotJson
   unity command console get --project-path projects/<name> --caller plugin --skill u3d-qa-release -- --since <cursor> --level error
   ```
7. Exit Play Mode and revert temporary flags:
   ```bash
   unity command editor.playmode stop --project-path <project> --caller plugin --skill u3d-qa-release
   unity command editor.playmode set_run_in_background --project-path <project> --caller plugin --skill u3d-qa-release -- --enabled false
   unity command editor set_auto_tick --project-path <project> --caller plugin --skill u3d-qa-release -- --enabled false
   ```
8. Run stateful visual assertions, assemble contact sheets (for multi-angle studies or NPC collections), and inspect visually using shared `agent/scripts/python/`:
   ```bash
   # Reversible / baseline check
   python -B agent/scripts/python/compare_captures.py projects/<name>/artifacts/qa-runs/<run>/hero.png projects/<name>/artifacts/qa-baseline/hero.png \
     --max-mean-delta 2.0 --diff-out projects/<name>/artifacts/qa-runs/<run>/hero-diff.png

   # Stateful toggle check (example: prove Rain meaningfully changed the frame)
   python -B agent/scripts/python/compare_captures.py projects/<name>/artifacts/qa-runs/<run>/rain.png projects/<name>/artifacts/qa-runs/<run>/hero.png \
     --min-changed 40.0

   # Multi-angle or multi-NPC contact sheet
   python -B agent/scripts/python/build_contact_sheet.py projects/<name>/artifacts/qa-runs/<run>/front.png projects/<name>/artifacts/qa-runs/<run>/quarter.png \
     projects/<name>/artifacts/qa-runs/<run>/side.png projects/<name>/artifacts/qa-runs/<run>/rear.png \
     --out projects/<name>/artifacts/qa-runs/<run>/sheet.png --cols 2 --tile 480x360
   ```
9. Inspect the rendered PNG, contact sheet, and [templates/compare.html](templates/compare.html) visually against the 6-axis comparison criteria (massing, roofs, facade rhythm, materials, grounding, function).

### Tier 3 — Player build & Web optimization (for milestones and releases)
- Run the target platform build and inspect **Build Report** for top asset and code contributors.
- **For WebGL / WebGPU releases:** apply `optimize-web` settings (Brotli/Gzip matching host `Content-Encoding`, Strip Engine Code, Managed Stripping High, Wasm memory tuning, KTX2/Basis Universal textures, Addressables remote groups). Serve over local HTTP/HTTPS (never `file://`), verify Network headers and console in both **Chrome and Safari**.
- **For Playable Game milestones:** complete the `craft-game-floors` 6-axis Visual Scorecard (all axes >= 3/5) and verify the built player artifact exists.

## 4. Context/Worktree Export, Handoff, and Git discipline

1. Audit for unused assets and update `projects/<name>/docs/PROJECT_CONTEXT.md` if any contract, active scene, builder, layer, quality tier, or hosting setup changed.
2. **Mandatory Context & Worktree Export:** Re-run the deterministic exporter after structural/scene/skill changes and before closing any substantial session so the next AI session inherits exact paths and Git worktree state:
   ```bash
   python -B agent/scripts/python/export_context_worktree.py --all-projects
   ```
   This refreshes `docs/WORKSPACE_WORKTREE.md` (root hub + Git worktrees + skills + scripts + projects index) and `projects/<name>/docs/PROJECT_WORKTREE.md` (Unity version, packages, scenes, catalogs, clean `Assets/` + `Assets/_AI_Generated/` tree).
3. Update `projects/<name>/artifacts/game-progress.md` with scope, decisions, changed files, test/capture evidence paths, side effects, and next steps.
4. Verify `git status`: every new/moved asset has its matching `.meta` file; `Library/`, `Temp/`, `obj/`, `Build/`, and `artifacts/qa-runs/` are excluded.
5. Keep build verification, Git push, and live deployment as separate explicit statements. Never push or publish without user authorization.

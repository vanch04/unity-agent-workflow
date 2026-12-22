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
4. Read `AGENTS.md`, `docs/PROJECT_CONTEXT.md`, and `artifacts/game-progress.md`. Check `git status` and create a feature branch before editing.
5. Validate the local skill pack whenever `.skill/` changes:
   ```bash
   python .skill/scripts/validate_pack.py --self-test
   ```

## 2. Fast local iteration loop

### A. Procedural / bulk scene construction (NO domain reload)
Put builders outside `Assets/` under `AgentScripts/Builders/`. Iterate in ~1–2 seconds without recompiling the whole Unity project:
```bash
unity command script run --project-path <project> --file AgentScripts/Builders/BuildHouse.cs --dry-run
unity command script run --project-path <project> --file AgentScripts/Builders/BuildHouse.cs --entry BuildHouse.Run
```
Builders bake outputs into `Assets/_Project/Generated/` and `Assets/_Project/Prefabs/`, then save the active scene (`unity command scene save`).

### B. Runtime C# / Shader changes (inside `Assets/`)
1. Record the console cursor first:
   ```bash
   unity command console status --project-path <project> --format json
   ```
2. Edit C# scripts or shaders, then recompile:
   ```bash
   unity command script recompile --project-path <project>
   unity command script recompile_status --project-path <project>
   ```
3. For rapid live gameplay tweaking without leaving Play Mode, mark target methods `[MethodReload]` before entering Play Mode and patch with `unity command script.methodreload reload --filename <file>`, or inspect/tune via `unity command script eval`.
4. Never edit `Packages/manifest.json` or `ProjectSettings/ProjectSettings.asset` by hand.

## 3. Three-tier validation before handoff

### Tier 1 — Compile, console, and deterministic tests (always run)
```bash
unity command console get --project-path <project> -- --since <cursor> --level error
unity command test run --project-path <project> --mode editor --filter Jx3d.EditMode
unity command test run --project-path <project> --mode playmode --async-tests true --filter Jx3d.PlayMode
unity command test status --project-path <project> --detail failures
```
Confirm zero console errors (`groundTruth.consoleErrors == 0`, `compilationFailed == false`) and all relevant tests green.

### Tier 2 — Play-mode verification & visual evidence (for scene, shader, camera, UI, or animation changes)
1. Check `unity command editor status --project-path <project> --format json`. If the user is already in Play Mode, do not hijack their session.
2. Enable background ticking so an unfocused Editor does not stall at frame 1:
   ```bash
   unity command editor set_auto_tick --project-path <project>
   unity command editor.playmode set_run_in_background --project-path <project>
   ```
3. Enter Play Mode and wait until Pipeline reconnects:
   ```bash
   unity command editor.playmode start --project-path <project>
   unity status --until-ready --project-path <project> --format json
   ```
4. Prove frames are genuinely advancing before capturing:
   ```bash
   unity command job wait --project-path <project> -- \
     --condition '{"member":"UnityEngine.Time.frameCount","op":"changed"}' --timeout 10
   ```
5. Capture into a fresh gitignored run directory (`--source camera` when Windows desktop may be locked; `--source screen` when capturing Overlay UI on an unlocked desktop):
   ```bash
   unity command capture game_view --project-path <project> -- \
     --source screen --output-path artifacts/qa-runs/<run>/hero.png
   ```
6. Read runtime metrics and verify zero new runtime errors:
   ```bash
   unity command script eval --project-path <project> --caller plugin --skill u3d-qa-release \
     "return Jx3d.RuntimeMetrics.SnapshotJson();"
   unity command console get --project-path <project> -- --since <cursor> --level error
   ```
7. Exit Play Mode and revert temporary flags:
   ```bash
   unity command editor.playmode stop --project-path <project>
   unity command editor.playmode set_run_in_background --project-path <project> -- --enabled false
   unity command editor set_auto_tick --project-path <project> -- --enabled false
   ```
8. Run pixel variance and baseline diff check:
   ```bash
   python scripts/compare_captures.py artifacts/qa-runs/<run>/hero.png artifacts/qa-baseline/hero.png
   ```
9. Inspect the screenshot visually against the 6-axis comparison criteria (massing, roofs, facade rhythm, materials, grounding, function).

### Tier 3 — Player build & Web optimization (for milestones and releases)
- Run the target platform build and inspect **Build Report** for top asset and code contributors.
- **For WebGL / WebGPU releases:** apply `optimize-web` settings (Brotli/Gzip matching host `Content-Encoding`, Strip Engine Code, Managed Stripping High, Wasm memory tuning, KTX2/Basis Universal textures, Addressables remote groups). Serve over local HTTP/HTTPS (never `file://`), verify Network headers and console in both **Chrome and Safari**.
- **For Playable Game milestones:** complete the `craft-game-floors` 6-axis Visual Scorecard (all axes >= 3/5) and verify the built player artifact exists.

## 4. Handoff and Git discipline

1. Audit for unused assets and update `docs/PROJECT_CONTEXT.md` if any contract, layer, quality tier, or hosting setup changed.
2. Update `artifacts/game-progress.md` with scope, decisions, changed files, test/capture evidence paths, side effects, and next steps.
3. Verify `git status`: every new/moved asset has its matching `.meta` file; `Library/`, `Temp/`, `obj/`, `Build/`, and `artifacts/qa-runs/` are excluded.
4. Keep build verification, Git push, and live deployment as separate explicit statements. Never push or publish without user authorization.

# Play-mode verification and capture loop (Unity CLI + Pipeline)

A bare `editor.playmode start` + screenshot is **not proof**: an unfocused Editor can freeze at frame 1 and return a stale or solid-color image. Follow this exact ordered loop when verifying runtime behavior or capturing visual evidence.

Always confirm exact command names in the target project with `unity command --project-path <project> --format json`, and pass `--caller plugin --skill u3d-qa-release` on `unity command` calls.

## Ordered verification loop

```bash
# 1. Confirm Editor connectivity (rule out Safe Mode) and save console cursor
unity status --project-path <project> --format json
unity command console status --project-path <project> --caller plugin --skill u3d-qa-release --format json

# 2. Check Play Mode state — if already playing/paused, it is the user's session: read only, do not hijack
unity command editor status --project-path <project> --caller plugin --skill u3d-qa-release --format json

# 3. Keep the Editor ticking while unfocused (does NOT touch saved PlayerSettings)
unity command editor set_auto_tick --project-path <project> --caller plugin --skill u3d-qa-release
unity command editor.playmode set_run_in_background --project-path <project> --caller plugin --skill u3d-qa-release

# 4. Enter Play Mode and wait for Pipeline reconnect after domain reload
unity command editor.playmode start --project-path <project> --caller plugin --skill u3d-qa-release
unity status --until-ready --project-path <project> --format json

# 5. Prove frames are genuinely advancing (not frozen at frame 1)
unity command job wait --project-path <project> --caller plugin --skill u3d-qa-release -- \
  --condition '{"member":"UnityEngine.Time.frameCount","op":"changed"}' --timeout 10

# 6. Capture to a fresh gitignored folder (use --source camera if Windows desktop may be locked;
#    use --source screen when verifying Screen Space - Overlay UI on an unlocked desktop)
unity command capture game_view --project-path <project> --caller plugin --skill u3d-qa-release -- \
  --source screen --output-path artifacts/qa-runs/<run>/hero.png

# 7. Inspect runtime metrics / grounding via out-of-Assets probe (never leave debug logs in Assets/)
unity command script run --project-path <project> --caller plugin --skill u3d-qa-release \
  --file "<kit>/scripts/unity/Checks/SampleSceneProbe.cs" --entry SampleSceneProbe.SnapshotJson

# 8. Check console errors logged since saved cursor (never run console clear)
unity command console get --project-path <project> --caller plugin --skill u3d-qa-release -- --since <cursor> --level error

# 9. Exit Play Mode and revert temporary flags
unity command editor.playmode stop --project-path <project> --caller plugin --skill u3d-qa-release
unity command editor.playmode set_run_in_background --project-path <project> --caller plugin --skill u3d-qa-release -- --enabled false
unity command editor set_auto_tick --project-path <project> --caller plugin --skill u3d-qa-release -- --enabled false
```

## Automated image checks & contact sheets

See [VERIFICATION_CONTRACTS.md](../../../docs/VERIFICATION_CONTRACTS.md) for stateful thresholds (`--max-mean-delta`, `--min-changed`, `--roi`).

```bash
# Reversible reset / baseline guard + heatmap diff
python -B "<kit>/scripts/python/compare_captures.py" artifacts/qa-runs/<run>/hero.png artifacts/qa-baseline/hero.png \
  --max-mean-delta 2.0 --diff-out artifacts/qa-runs/<run>/hero-diff.png

# Stateful feature check (prove weather/reflection/camera toggle actually changed the frame)
python -B "<kit>/scripts/python/compare_captures.py" artifacts/qa-runs/<run>/rain.png artifacts/qa-runs/<run>/hero.png \
  --min-changed 40.0

# Contact-sheet grid (multi-angle study or multi-NPC audit)
python -B "<kit>/scripts/python/build_contact_sheet.py" artifacts/qa-runs/<run>/front.png artifacts/qa-runs/<run>/quarter.png \
  artifacts/qa-runs/<run>/side.png artifacts/qa-runs/<run>/rear.png \
  --out artifacts/qa-runs/<run>/sheet.png --cols 2 --tile 480x360
```

- A solid cyan capture on Windows indicates `--source screen` ran on a locked desktop; rerun with `--source camera`.
- Always inspect the captured PNG, contact sheet, and [compare.html](../../../docs/templates/compare.html) visually in addition to checking variance and luma deltas.
- If a command stalls unexpectedly, check `unity command editor status` for `status: "blocked_by_dialog"` and report the modal dialog to the user instead of retrying blindly.

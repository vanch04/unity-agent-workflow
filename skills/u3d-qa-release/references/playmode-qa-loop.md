# Play-Mode Verification and Capture Loop (Unity CLI + Pipeline)

A bare `editor.playmode start` + screenshot is **not proof**: an unfocused Editor can freeze at frame 1 and return a stale or solid-color image. Follow this ordered loop when verifying runtime behavior or capturing visual evidence.

Confirm live command names in the target project with `unity command --project-path <project> --query <term>` whenever unsure.

## Ordered Verification Loop

```bash
# 1. Confirm Editor connectivity (rule out Safe Mode) and save console cursor
unity status --project-path "<project>" --format json
unity command console status --project-path "<project>" --format json

# 2. Check Editor & Play Mode state (if blocked_by_dialog, STOP and ask user; never hijack an active Play session)
unity command editor status --project-path "<project>" --format json

# 3. Keep the Editor ticking while unfocused (does NOT touch saved PlayerSettings)
unity command editor set_auto_tick --project-path "<project>" --enabled true
unity command editor.playmode set_run_in_background --project-path "<project>" --enabled true

# 4. Enter Play Mode and wait for Pipeline reconnect after domain reload
unity command editor.playmode start --project-path "<project>"
unity status --until-ready --project-path "<project>" --format json

# 5. Prove frames are advancing (or inspect live state in 1 line with script eval)
unity command script eval "return UnityEngine.Time.frameCount;" --project-path "<project>" --auto-import

# 6. Capture quick views (or use QaCaptureAndInspectTools.CaptureMultiViewPanelJson for 2x2 Stress/Eye-Level panels)
unity command capture game_view --project-path "<project>" --output-path "artifacts/qa-runs/<run>/hero.png"

# 7. Capture playmode-snapshot.json via out-of-Assets probe (never leave debug logs in Assets/)
unity command script run --project-path "<project>" \
  --file "<kit>/scripts/unity/Checks/SampleSceneProbe.cs" --entry SampleSceneProbe.SnapshotJson

# 8. Check console errors logged since saved cursor (never run console clear)
unity command console get --project-path "<project>" --since <cursor> --level error

# 9. Exit Play Mode and revert temporary flags
unity command editor.playmode stop --project-path "<project>"
unity command editor.playmode set_run_in_background --project-path "<project>" --enabled false
unity command editor set_auto_tick --project-path "<project>" --enabled false
```

## Automated Image Checks & Contact Sheets

See [VERIFICATION_CONTRACTS.md](../../../docs/VERIFICATION_CONTRACTS.md) for numeric tolerances (`--max-mean-delta`, `--min-changed`, `--roi`).

```bash
# Reversible reset / baseline guard + heatmap diff
python -B "<kit>/scripts/python/compare_captures.py" artifacts/qa-runs/<run>/hero.png artifacts/qa-baseline/hero.png \
  --max-mean-delta 2.0 --diff-out artifacts/qa-runs/<run>/hero-diff.png

# Stateful feature check (prove lighting/mist/reflection/camera toggle changed the frame)
python -B "<kit>/scripts/python/compare_captures.py" artifacts/qa-runs/<run>/after.png artifacts/qa-runs/<run>/before.png \
  --min-changed 10.0

# Consolidate multi-angle captures into a 2x2 contact sheet before Blind QA staging
python -B "<kit>/scripts/python/build_contact_sheet.py" artifacts/qa-runs/<run>/front.png artifacts/qa-runs/<run>/quarter.png \
  artifacts/qa-runs/<run>/side.png artifacts/qa-runs/<run>/rear.png \
  --out artifacts/qa-runs/<run>/sheet.png --cols 2 --tile 480x360
```

- A solid cyan capture on Windows indicates `--source screen` ran on a locked desktop; rerun with `--source camera` or `QaCaptureAndInspectTools.CaptureMultiViewPanelJson`.
- Always inspect the captured PNG, contact sheet, and [compare.html](../../../docs/templates/compare.html) visually in addition to checking variance and luma deltas.
- If a command stalls unexpectedly, check `unity command editor status` for `status: "blocked_by_dialog"` and report the modal dialog to the user instead of retrying blindly.

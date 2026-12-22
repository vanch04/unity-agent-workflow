# Play-mode verification and capture loop (Unity CLI + Pipeline)

A bare `editor.playmode start` + screenshot is **not proof**: an unfocused Editor can freeze at frame 1 and return a stale or solid-color image. Follow this exact ordered loop when verifying runtime behavior or capturing visual evidence.

Always confirm exact command names in the target project with `unity command --project-path <project> --format json`, and pass `--caller plugin --skill u3d-qa-release` on `unity command` calls.

## Ordered verification loop

```bash
# 1. Confirm Editor connectivity (rule out Safe Mode) and save console cursor
unity status --project-path <project> --format json
unity command console status --project-path <project> --format json

# 2. Check Play Mode state — if already playing/paused, it is the user's session: read only, do not hijack
unity command editor status --project-path <project> --format json

# 3. Keep the Editor ticking while unfocused (does NOT touch saved PlayerSettings)
unity command editor set_auto_tick --project-path <project>
unity command editor.playmode set_run_in_background --project-path <project>

# 4. Enter Play Mode and wait for Pipeline reconnect after domain reload
unity command editor.playmode start --project-path <project>
unity status --until-ready --project-path <project> --format json

# 5. Prove frames are genuinely advancing (not frozen at frame 1)
unity command job wait --project-path <project> -- \
  --condition '{"member":"UnityEngine.Time.frameCount","op":"changed"}' --timeout 10

# 6. Capture to a fresh gitignored folder (use --source camera if Windows desktop may be locked;
#    use --source screen when verifying Screen Space - Overlay UI on an unlocked desktop)
unity command capture game_view --project-path <project> -- \
  --source screen --output-path artifacts/qa-runs/<run>/hero.png

# 7. Inspect runtime metrics / verify state via script eval (never leave debug logs in Assets/)
unity command script eval --project-path <project> --caller plugin --skill u3d-qa-release \
  "return Jx3d.RuntimeMetrics.SnapshotJson();"

# 8. Check console errors logged since saved cursor (never run console clear)
unity command console get --project-path <project> -- --since <cursor> --level error

# 9. Exit Play Mode and revert temporary flags
unity command editor.playmode stop --project-path <project>
unity command editor.playmode set_run_in_background --project-path <project> -- --enabled false
unity command editor set_auto_tick --project-path <project> -- --enabled false
```

## Automated image checks

Run the capture analyzer against the fresh PNG and (optionally) the tracked baseline:

```bash
python scripts/compare_captures.py artifacts/qa-runs/<run>/hero.png artifacts/qa-baseline/hero.png
```

- A solid cyan capture on Windows indicates `--source screen` ran on a locked desktop; rerun with `--source camera`.
- Always inspect the captured PNG visually in addition to checking variance and luma deltas.
- If a command stalls unexpectedly, check `unity command editor status` for `status: "blocked_by_dialog"` and report the modal dialog to the user instead of retrying blindly.

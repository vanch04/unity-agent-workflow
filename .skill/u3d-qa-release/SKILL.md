---
name: u3d-qa-release
description: "Verify Unity 6 changes through three-tier testing (console/compile, EditMode/PlayMode tests, and CLI Play-mode captures), Web/Desktop builds, Git hygiene, and authorized releases."
---

# Unity QA and Release

Prove changed scene and runtime behavior with real Unity Editor/Player evidence and report exact build, Git, and deployment state.

Read [Play-mode QA loop](references/playmode-qa-loop.md) before running live visual captures. Read [build, Web, and release](references/build-web-and-release.md) before platform builds, Web optimization, or handoff. Review [workflow runbook](../../docs/WORKFLOW.md) and [capture diff script](../../scripts/compare_captures.py).

## Three-tier verification

1. **Tier 1 (Always):** Verify compilation (`script recompile_status`), zero new console errors from the saved cursor (`console status` / `console get -- --since <cursor> --level error`), and run targeted EditMode/PlayMode NUnit tests (`unity command test run`).
2. **Tier 2 (Visual / scene / camera / animation changes):** Check `editor status` first (never hijack a user's active Play session), enable `editor set_auto_tick` and `editor.playmode set_run_in_background`, enter Play Mode, prove frames advance via `job wait` on `UnityEngine.Time.frameCount`, capture into a fresh `artifacts/qa-runs/<run>/` folder (`--source camera` if desktop may be locked; `--source screen` for Overlay UI), run `python scripts/compare_captures.py`, inspect visually, then exit Play Mode and revert temporary flags.
3. **Tier 3 (Milestones / releases):** Build the target player, audit **Build Report**, run `optimize-web` checks for WebGL/WebGPU (HTTP server `Content-Encoding` headers, Chrome + Safari), and complete the `craft-game-floors` Visual Scorecard if delivering a playable game.

## Handoff and release discipline

- Never overwrite `artifacts/qa-baseline/` unless explicitly updating the baseline with environment metadata recorded.
- Never leave temporary verification logs or debug hooks inside `Assets/` scripts; keep temporary probes in `AgentScripts/Checks/`.
- Audit for unused assets and doc drift (`PROJECT_CONTEXT.md`, `WORKFLOW.md`, `game-progress.md`).
- Confirm every added/moved Unity asset has its matching `.meta` file committed and no `Library/`, `Temp/`, `obj/`, `Build/`, or `artifacts/qa-runs/` paths are staged.
- Keep build success, Git push, and live publication as distinct statements; ask explicit user approval before pushing or publishing.

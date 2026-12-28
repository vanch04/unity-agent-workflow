# Build Verification, Release & Git Hygiene (Unity 6)

## Platform Build Verification

1. Confirm Tier 0 (`validate_pack.py`, `qa_precheck.py`) and Tier 1–2 (`VerifySceneGeometry.cs`, `0` console/shader errors, EditMode/PlayMode tests, Blind QA `PASS`) pass before building.
2. Run the target platform Player Build (**Android/iOS Mobile** or **Windows/macOS Desktop**) and verify the build artifact exists on disk.
3. Inspect **Build Report** (`Window -> General -> Build Report`) to verify top texture, mesh, shader variant, and managed code size contributors stay within target budgets.
4. For dev Player verification on desktop/device, connect `com.unity.pipeline` Runtime (`--runtime <process>`) to inspect `console` and `script eval` directly in the built Player.
5. If a project explicitly targets **WebGL / WebGPU**, delegate compression (`Brotli`/`Gzip`), Wasm memory caps, KTX2 textures, and browser checks to Unity's official `optimize-web` skill (via `using-unity`). When live Chrome runtime debugging, heap memory-leak profiling, or LCP load-time analysis is needed on a WebGL/WebGPU build, optionally delegate to Antigravity's `chrome-devtools-plugin` (`chrome-devtools`, `memory-leak-debugging`, `debug-optimize-lcp`).

## Pre-Release Hygiene & Human Gates

- Run `ExportAiAssetReport.cs` and confirm `allOriginalsIntact: true` (zero mutations to read-only artist source folders).
- Audit for unused textures, meshes, or scenes inside `Assets/_AI_Generated/` so dead assets do not ship into builds.
- Refresh `<project>/docs/PROJECT_WORKTREE.md` (`export_context_worktree.py`), `docs/SCENES_INDEX.json`, and active `docs/scenes/<sceneId>/{SCENE_CONTEXT.md,production-plan.md}`.
- Verify `git status`: every added/moved Unity asset includes its `.meta` file; `Library/`, `Temp/`, `obj/`, `Build/`, `artifacts/qa-runs/`, and credentials stay excluded.
- Treat **build passed**, **Git pushed**, and **live release verified** as separate facts. Always ask explicit user approval before pushing branches or publishing builds.

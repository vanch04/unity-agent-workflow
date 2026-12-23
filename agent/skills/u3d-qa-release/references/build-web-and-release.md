# Build, Web optimization, and release (Unity 6)

## Platform build verification

1. Confirm Tier 1 (compile, zero console errors, EditMode + PlayMode tests) and Tier 2 (Play-mode capture loop) pass before building.
2. Run the target platform Player Build (Desktop, Mobile, or WebGL/WebGPU) and verify the output artifact exists on disk.
3. Inspect **Build Report** (`Window -> General -> Build Report`) to track top asset, texture, shader variant, and managed code size contributors.
4. For dev Player verification on desktop/device, connect Pipeline Runtime (`--runtime <process>`) to inspect `console` and `script eval` state directly in the built Player.

## WebGL / WebGPU release checklist (delegate to `optimize-web`)

Unlike Vite/Three.js single-file HTML exports, Unity Web builds cannot run directly over `file://` and require deliberate size, memory, and HTTP server configuration:

- **Stripping & compression:** Enable `Strip Engine Code`, `Managed Stripping: High`, `Disk Size + LTO` (`codeOptimization` applied per machine/CI), and **Brotli** (over HTTPS) or **Gzip** compression matching server `Content-Encoding` headers. Disable `Decompression Fallback` when the host sends proper `Content-Encoding` and `Content-Type: application/wasm`.
- **Memory & exceptions:** Set `Exceptions` to `None` (or Wasm 2023 when baseline browsers support it) for release builds; tune `Initial Memory Size` and `Geometric` growth mode with special attention to iOS Safari memory caps.
- **Textures & streaming:** Use **KTX2 / Basis Universal** (`com.unity.cloud.ktx`) and move heavy regional/NPC content into **Addressables** remote groups rather than inflating the initial `.data` download.
- **Shader variants:** Audit `Always Included Shaders`, enable automatic lightmap/fog stripping, and use `ShaderVariantCollection` to cut Wasm/build bloat.
- **Browser verification:** Serve locally over HTTP/HTTPS and test in **both Chrome and Safari** (check DevTools Console, Network `Content-Encoding` headers, and frame pacing; `targetFrameRate = -1` lets the browser drive).

## Git hygiene, doc sync, and human gates

- Audit for unused textures, meshes, or scenes before release so dead assets do not ship into builds.
- Reconcile [PROJECT_CONTEXT.md](../../../../docs/templates/PROJECT_CONTEXT.template.md), [WORKFLOW.md](../../../../docs/WORKFLOW.md), and [game-progress.md](../../../../docs/templates/game-progress.template.md) with actual code, quality tiers, and hosting configuration.
- Verify `git status`: every asset has its matching `.meta` file; `Library/`, `Temp/`, `obj/`, `Build/`, `artifacts/qa-runs/`, and credentials remain excluded.
- Treat **build passed**, **Git pushed**, and **live URL verified** as separate facts. Always request explicit user approval before pushing public branches or publishing to Unity Play, app stores, or web hosting. Record commit SHA, Unity version, target platform, URL, and rollback artifact in `artifacts/game-progress.md`.

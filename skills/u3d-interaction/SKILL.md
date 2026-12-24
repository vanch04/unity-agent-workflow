---
name: u3d-interaction
description: "Build and refine Unity 6 camera systems, inspection viewers, UI Toolkit HUDs, input handling, and explicitly requested gameplay loops. Use for reference framing, Cinemachine, Input System, UXML/USS controls, and game feel."
---

# Unity Interaction and UI

Keep camera inspection effortless and reproducible while providing a clean path to full gameplay when requested.

Read [camera, UI, and gameplay](references/camera-ui-and-gameplay.md) and inspect [project context](../../docs/templates/PROJECT_CONTEXT.template.md). Keep inspection controls and gameplay controls cleanly decoupled so architectural studies never require a game loop.

## Preserve inspection ergonomics

- Maintain the calibrated `Home` reference camera, numbered landmark presets, 360-degree orbit, camera-relative WASD/pan/zoom, animal/NPC follow modes, pause (`Space`), and portrait-aspect framing without breaking the desktop baseline.
- Handle focus loss (`OnApplicationFocus`), pointer cancel, and aspect/resolution changes cleanly so no stuck input state persists.
- Build HUD controls in **UI Toolkit** (`UXML` + `USS`, mirroring HTML/CSS responsiveness) with keyboard toggle (`H`), panel collapse (`Esc`), quality tier switching, weather controls, and touch-friendly hit targets. Delegate UI mechanics to Unity's `create-ui` skill when needed.

## Requested gameplay and Craft Floors

- Add gameplay only when requested. Define the player verb, visible goal, pressure, win/lose/restart (or sandbox contract), independent collision proxies, and explicit state lifecycle.
- When building a playable game slice, load Unity's **`craft-game-floors`** skill to cover look bible, Cinemachine camera rigs, character motion, game feel, VFX, Audio Mixer (`MusicVol`/`SFXVol`), shell menus, and the 6-axis **Visual Scorecard** done gate.
- Validate interaction flows in Play Mode (both desktop and portrait/touch aspect ratios when affected) via [u3d-qa-release](../u3d-qa-release/SKILL.md).

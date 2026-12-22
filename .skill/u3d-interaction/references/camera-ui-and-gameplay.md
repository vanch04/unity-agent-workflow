# Camera, UI Toolkit, and gameplay (Unity 6)

## Dual-mode camera architecture

1. **Inspection / Diorama Camera (default scene viewer):**
   - `OrthographicCamera` with calibrated reference azimuth, pitch, orthographic size, and `CoordBridge.At(u, v, y)` support.
   - Supports 360-degree drag yaw, pitch clamping, camera-relative WASD/Shift-pan, cursor-centered scroll/pinch zoom, landmark hotkeys (`0`–`9`, `Home`, `M`, `O`, `N`, `E`, `I`, `T`, `V`), follow wildlife (`F`), follow NPC, and `Space` pause.
   - Dedicated portrait framing when `aspect < 0.82` without altering desktop `Home` framing.
2. **Gameplay Camera (only when gameplay is requested):**
   - Managed via **Cinemachine** (`CinemachineCamera`) with explicit mode switching so Study Scenes and reference inspection remain unaffected.

## Input & UI Toolkit (`UXML` + `USS`)

- Use **Unity Input System** (`InputActionAsset`) with clean focus-loss reset (`OnApplicationFocus(false)` clears held keys and active pointer drags).
- Author the collapsible HUD in **UI Toolkit** (`UXML` + `USS`), keeping UI widgets bound to actual `WeatherController`, `QualitySettings`, `WorldClock`, and `CameraController` state:
  - `H` hides/shows all HUD chrome; `Esc` collapses the options drawer; touch users can tap to recover hidden UI.
  - Keep layout responsive for narrow portrait viewports with >= 44 px equivalent touch targets.
- Delegate UI framework mechanics and troubleshooting to Unity's `create-ui` skill.

## Advancing to a playable game (`craft-game-floors`)

When the user requests gameplay beyond scene exploration:
- Separate gameplay state, player controller, dialogue/quest state, and collision proxies from visual environment Prefabs.
- Load **`craft-game-floors`** in build order: 3-line Art Bible -> lighting -> camera rig -> character motion -> **first playable loop** (verb, visible goal, pressure, win/lose or sandbox contract, restart) -> game feel & VFX -> Audio Mixer (`MusicVol`/`SFXVol`) -> UI shell -> **6-axis Visual Scorecard** (all axes >= 3/5).
- Always keep an inspection bypass or debug camera preset available so visual QA baselines remain reproducible without playing through progression gates.

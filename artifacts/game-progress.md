# Current project handoff (Unity 6)

## Intent

Track cross-session scope, verified decisions, evidence locations, known limitations, and next steps for the Unity 6 environment/game project.

## Active baseline

- **Unity version:** `<6000.x>`
- **Render pipeline:** URP (Render Graph enabled)
- **Active branch / restore point:** `<branch @ commit>`
- **Tracked visual baseline:** `artifacts/qa-baseline/`

## Session log

### `<YYYY-MM-DD> · <Milestone or Task Name>`

- **Scope:** `<What was requested>`
- **Changes:** `<Key builders, scenes, prefabs, shaders, runtime scripts>`
- **Verification:**
  - Compile & console: `<0 errors via console status>`
  - Automated tests: `<EditMode / PlayMode filter & pass count>`
  - Visual evidence: `<artifacts/qa-runs/<run>/... + pixel variance/diff summary + visual review notes>`
- **Side effects / editor state:** `<Packages installed, settings changed, auto-tick/playmode reverted>`
- **Known limitations & open debt:** `<Residual visual gaps, unmeasured mobile hardware, pending LOD/culling>`
- **Next steps:** `<Concrete next region, study, or gameplay slice>`

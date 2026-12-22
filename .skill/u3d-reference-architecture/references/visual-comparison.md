# Visual comparison (6-Axis Review)

Compare rendered Unity captures against the governing design references stored under `artifacts/references/`. New user-supplied references supersede older interpretations for the affected asset.

## Six independent evaluation axes

Inspect at a fixed comparison camera and evaluate each axis separately:

| Axis | What to verify |
| --- | --- |
| **Massing & footprint** | Plan proportions, bay footprint, overall height-to-width ratio, placement against neighboring paths |
| **Roof character** | Ridge orientation, pitch angle, eave overhang, gable/hip/valley intersections, tile scale |
| **Facade rhythm** | Column spacing, solid-to-void ratio, real window/door depth, beam and bracket hierarchy |
| **Material identity** | Plaster/timber/stone scale, physically grounded wear (damp plinths, shaded moss, worn sills) |
| **Grounding** | Plinth contact with terrain/flagstones, step heights, cast shadow attachment (no floating gaps) |
| **Function & circulation** | Usable doorways, interior sightlines, clearance for NPCs/props, unobstructed walkways |

## Comparison discipline

- Capture both a **neutral-lit / clay check** (no heavy Volume grading) and the **integrated MainWorld lighting** so color grading never conceals silhouette or geometry errors.
- Pixel variance (`compare_captures.py`) proves a frame rendered; landmark alignment proves projection at sample points. Neither proves stylistic fidelity — always visually inspect the saved PNG.
- Write new captures into a fresh `artifacts/qa-runs/<run>/` directory and preserve `artifacts/qa-baseline/` untouched unless intentionally updating baselines.
- Label evidence with Unity version, URP tier, camera preset, seed/clock state, and residual visual differences in concrete terms.

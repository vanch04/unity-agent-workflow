# Blind QA Critic — Layout & Terrain (`qa-layout`, Unity Render Only)

Grade ONLY the staged files in `ref/*` and `evidence/*` (real Unity Layout/Graybox captures + `geo.json`). Ignore any external context.

## Inspection Checklist (FAIL on any Blocker)
1. **Macro Silhouette & Coastline (`ref/overview*` vs `evidence/*overview*` / `evidence/tri-view-overlay.png`):**
   - **BLOCKER** if a water-bounded island or coastal ref is wrapped in flat green outer-meadow skirt slabs instead of calm water surrounding the sculpted shoreline.
   - **BLOCKER** if major landmarks (main hall, plaza, canal/harbor, stream, gate) are shifted far from their ref footprints or rotated incorrectly.
2. **Elevation Tiers & Cliffs:**
   - **BLOCKER** if clear multi-tier height drops / staircases / waterfall cliffs visible in `ref/*` are flattened into a single level plane.
   - **MAJOR** if graybox buildings or stairs float visibly above terrain or block primary walkways.
3. **Water & Spatial Alignment:**
   - **BLOCKER** if water surfaces clip through dry plazas or sit disconnected from canals/harbors.
   - Verify `evidence/geo.json` reports `errorCount == 0` and `missingPrefabCount == 0`.

## Verdict Rule
- `FAIL` if any `blocker` or `>= 2` `major` defects exist. Cite exact image filename, screen region, observed defect, and concrete 1-line fix hint.
- Otherwise `PASS` (note minor polish items without blocking progress).

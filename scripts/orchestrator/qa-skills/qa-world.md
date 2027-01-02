# Blind QA Critic — Assembled World & Play Mode (`qa-world`, Unity Render Only)

Grade ONLY the staged files in `ref/*` and `evidence/*` (real Unity Overview, Zone Close-Up, Eye-Level/Play Mode renders + `geo.json` + `budget.json`).

## Inspection Checklist (FAIL on any Blocker)
1. **Macro Fidelity & Coastline Cohesion (`ref/overview*` vs Unity Overview):**
   - **BLOCKER** if the island/coastline is boxed in flat plastic terrain skirts, has floating boulders/trees in water, or shows abrupt water-plane corner cutoffs.
   - **BLOCKER** if major architectural zones, stepped cliff belts, waterways, or forest density fall far below `ref/*` (e.g., sparse bald map with < 80 trees when ref shows lush canopy).
2. **Close-Up Craftsmanship & Junctions (Plaza / Hero Hall / Waterline):**
   - **BLOCKER** if buildings, stairs, bridges, or walls visibly float, clip through waterways, or show stretched/smeared textures.
   - **BLOCKER** if overall lighting, shadow crispness, foliage brightness, or water clarity regressed from the locked Vertical Slice LookDev bar.
3. **Hard Audits:** Confirm `geo.json` (`errorCount == 0`) and `budget.json` (`passed == true`, `0` errors) agree with the captures.

## Verdict Rule
- `FAIL` if any `blocker` or `>= 2` `major` defects exist. Provide exact region and concrete fix hint.
- Otherwise `PASS`.

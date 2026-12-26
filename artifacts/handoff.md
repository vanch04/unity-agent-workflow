# Session Context Handoff — `unity-agent-workflow`

- **Updated:** 2026-12-26 11:39 (+07:00) | **Branch:** `main` (base commit `e25dc4b`, uncommitted local changes)
- **Project / Scope:** Portable Unity 6 Agent Workflow Kit (`unity-agent-workflow` v3.0.0 / Router v3.7) — skills audit, genre-neutral cleanup, Terrain Grass stage lock, and 3-package UPM architecture.
- **Current Goal:** Clean up skill/router drift from the Ba Lang Huyen upgrade (`e25dc4b`), decouple East Asian specifics from core mesh/study skills, lock Terrain Detail grass strictly to `Slice 3D`, and establish 3 shared Unity 6 UPM packages (`core`, `birp`, `urp`) while waiting for sample review.

## Completed (Verified)

1. **Full Repo & 20-Skill Audit:**
   - Audited all 20 `SKILL.md` files, 18 `references/`, `skill-router.json`, 13 Python scripts, 14 Unity scripts/shaders, and both samples (`jx3d-urp-sample`, `jx3d-birp-sample`).
2. **Genre-Neutral Cleanup & Size Trim (Mesh & Study Skills):**
   - `skills/u3d-mesh-architecture/SKILL.md`: `5,985 B → 5,355 B` (-630 B). Removed East Asian hardcoded terms (`dougong`, `chuan`, `drum plinths`, `golden`, `_mGoldRidge`); fixed `docs/studies/art-direction.md` → `docs/art-direction.md`.
   - `skills/u3d-study-verification/SKILL.md`: `4,856 B → 4,391 B` (-465 B). Generalized 4-Junction audit & sub-band labels to defer style motifs to active `lessons/arch-styles/<style>.md`.
   - `lessons/arch-styles/east-asian-classical.md`: `6,052 B → 7,674 B`. Added Section 5 (*Mesh Construction & 4-Junction Study Audit Specifics*) preserving 100% of moved East Asian specifics.
   - Verified `0` remaining East Asian terms in both `SKILL.md` files via regex scan.
3. **Terrain Grass Stage Lock (`Stage 1/3A` vs `Slice 3D`) & Router Sync:**
   - `skills/u3d-terrain-craft/SKILL.md` (`5,460 / 6,000 B`) & `references/terrain-sculpt-paint-and-shaders.md`: Updated `L-TER-01..08`; explicitly separated `Stage 1 / Slice 3A` (sculpt + 4-layer splat, NO grass) from `Slice 3D ONLY` (Contact AO → bake `T_<Map>_TerrainColorMap.png` → `BIRP_MobileTerrainGrassBlended.shader` → `verify_terrain_grass_blend.py`).
   - `skills/u3d-world-expansion/SKILL.md` (`4,557 / 6,000 B`): Updated `Slice 3D` and Pre-`HC-3` Self-QA loop with `_TerrainColorMap`, grass shader, and `verify_terrain_grass_blend.py`.
   - `skills/u3d-foliage-craft/SKILL.md` (`5,604 / 6,000 B`): Clarified `L-FOL-01..06` (Stage 2) vs `L-FOL-07..08` (`Slice 3D` via `u3d-environment-life`) and synced `docs/art-direction.md`.
   - `skills/skill-router.json` (`12,644 / 13,000 B`, valid JSON, `0` missing refs): Registered `verify_terrain_grass_blend.py`, `BIRP_MobileTerrainGrassBlended.shader`, and `BIRP_MobileFoliageCutout.shader` across `u3d-terrain-craft`, `u3d-foliage-craft`, `u3d-environment-life`, and `u3d-qa-release`; raised `maxRouterBytes` to `13000`.
   - `rules/AGENTS.md` & `README.md`: Synced router cap (`<= 13 KB`), `L-FOL/L-TER-01..08`, 13 Python scripts, 5 shaders, and `verify_terrain_grass_blend.py --self-test`.
   - Verified `0` broken Markdown links across all 9 modified docs/skills.
4. **Created 3 Shared Unity 6 UPM Packages (`packages/`, backward-compatible):**
   - `packages/com.vanch.u3d-workflow.core/`: `package.json`, `README.md`, `Runtime/com.vanch.u3d-workflow.core.asmdef`, `Runtime/Math/WorkflowMath.cs`, `Runtime/World/IRegionController.cs`, `Samples~/Builders/{SampleStudyBuilder,SampleTerrainBuilder}.cs`.
   - `packages/com.vanch.u3d-workflow.birp/`: `package.json`, `README.md`, `Shaders/{BIRP_MobileTerrainAntiTile,BIRP_MobileTerrainGrassBlended,BIRP_MobileFoliageCutout}.shader`.
   - `packages/com.vanch.u3d-workflow.urp/`: `package.json`, `README.md`, `Shaders/{URP_MobileTerrainAntiTile,URP_MobileFoliageCutout}.shader`.
   - Added `packages/README.md` and protected `!packages/` in `.gitignore`. Kept `scripts/unity/Templates/` intact.
   - Validated all 4 JSON/asmdef files and matched all 5 shader headers 1:1 with package READMEs.

## Key Files

- Modified (11): `.gitignore`, `README.md`, `rules/AGENTS.md`, `skills/skill-router.json`, `skills/u3d-mesh-architecture/SKILL.md`, `skills/u3d-study-verification/SKILL.md`, `skills/u3d-terrain-craft/SKILL.md`, `skills/u3d-terrain-craft/references/terrain-sculpt-paint-and-shaders.md`, `skills/u3d-world-expansion/SKILL.md`, `skills/u3d-foliage-craft/SKILL.md`, `lessons/arch-styles/east-asian-classical.md`.
- Created (17): `packages/README.md` + 3 UPM packages under `packages/com.vanch.u3d-workflow.{core,birp,urp}/`.

## Open Issues / Blockers

- **Python CLI blocked in sandboxed PowerShell:** `python.exe` / `py.exe` hit Windows Store stub access denial (`The file cannot be accessed by the system`). Run `python -B scripts/python/validate_pack.py --self-test` in a local terminal with real Python before committing.
- **Remaining minor drifts (not yet touched):**
  - `docs/studies/art-direction.md` legacy path still appears in `u3d-asset-generation`, `u3d-ref-blueprint`, `u3d-material-textures`.
  - `u3d-mobile-optimization` item #6 still conflicts slightly with its Design-First opt-in banner.
  - `URP_MobileTerrainGrassBlended.shader` is not yet ported for URP↔BIRP parity.
  - Rules/skills do not yet specify installing `packages/com.vanch.u3d-workflow.{core,birp,urp}` (or copying `Templates/*.shader`) into new target Unity projects.
  - Shader prefixes vary (`Custom/*`, `AI_Generated/*`, `UnityAgentWorkflow/*`) — intentionally kept unchanged until samples are reviewed.

## Next Steps

1. Run `python -B scripts/python/validate_pack.py --self-test` locally to confirm green validation.
2. After sample review, decide whether target projects consume `packages/` via UPM (`file:` / Git URL) or `BootstrapAiSandbox.cs` copy, then update `rules/AGENTS.md`, `u3d-birp-rendering`, and `u3d-urp-rendering`.
3. Optionally port `URP_MobileTerrainGrassBlended.shader` into `packages/com.vanch.u3d-workflow.urp/Shaders/` and fix remaining `docs/studies/art-direction.md` paths.

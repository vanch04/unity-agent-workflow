# Scene Context & Handoff — `<scene-id>` (`<Display Name>`)

> Isolated per-scene context (`<= 4 KB`). When working on `<scene-id>`, read **ONLY** `docs/PROJECT_CONTEXT.md`, `docs/SCENES_INDEX.json`, this file, and `docs/scenes/<scene-id>/production-plan.md` — NEVER scan unrelated maps under `docs/scenes/` or `Assets/_AI_Generated/Maps/`.

## 1. Scene Identity & Ownership

- **Scene ID / Name:** `<scene-id>` — `<Display Name>`
- **Current Stage:** `<HC-0_Pending | HC-1_Pending | HC-1_Approved | HC-2_InProgress | HC-3_Pending | QA_Passed>`
- **Pipeline / Platform / Unity:** `<URP | BIRP>` · `<Mobile | PC>` · `Unity 6000.x`
- **Target Scene:** `Assets/_AI_Generated/Maps/<scene-id>/Scenes/<SceneName>.unity`
- **Map Asset Box:** `Assets/_AI_Generated/Maps/<scene-id>/` (`Scenes/`, `Data/`, `Terrain/`, `UniqueAssets/`)
- **Scene Builders:** `AgentBuilders/scenes/<scene-id>/` *(outside `Assets/` → 0 domain reload)*
- **References & Baselines:** `artifacts/references/<scene-id>/` · `artifacts/qa-baseline/<scene-id>/`
- **Neighboring Scenes:** `<neighbor-id-1, neighbor-id-2 | none>`
- **Art Direction:** Inherits `docs/art-direction.md` *(add `art-override.md` only if biome/mood differs)*

## 2. Spatial, Scale & Camera Contract

- **Calibration JSON:** `Assets/_AI_Generated/Maps/<scene-id>/Data/camera-calibration.json`
- **Placement Catalog:** `Assets/_AI_Generated/Maps/<scene-id>/Data/placement-catalog.json` (`coordinateSpace: "world3d"`)
- **Terrain Mask & Data:** `Assets/_AI_Generated/Maps/<scene-id>/Data/terrain-mask.json` · `Assets/_AI_Generated/Maps/<scene-id>/Terrain/`
- **World Bounds & Elevation Tiers:** `<e.g., 420x420m, 5 tiers: Canal 4.8m .. Cliff 15.6m, 1.70m human = 29 px>`
- **Deterministic Seed:** `<independent per-scene RNG seed>`

## 3. Asset Reuse & Map-Unique Landmarks

- **Library Query Workflow:** Read `Assets/_AI_Generated/Data/Catalogs/asset-library-summary.json` (`< 6 KB`), filter Top-K via `<kit>/scripts/python/query_asset_catalog.py`, confirm 1 contact sheet via `IndexAssetLibrary.RenderSpecificPathsJson`.
- **Shared Reusable Pool (`Assets/_AI_Generated/Shared/`):** `<list shared Optimized/Generated prefabs reused by this map>`
- **Map-Unique Landmarks (`Assets/_AI_Generated/Maps/<scene-id>/UniqueAssets/`):** `<list hero buildings/props exclusive to this scene>`

## 4. Locked Decisions & Concise Session Log (Keep Latest 5 Runs)

- `<YYYY-MM-DD>` · `<Stage / checkpoint reached, verified AuditMobileBudget / Play Mode metrics, exact next action>`

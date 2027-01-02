---
name: u3d-lookdev
description: Step 2 (HC-2A) Unity-First LookDev & Vertical Slice Gate for URP 6 and BIRP: applies LookdevPresetEngine.cs (lighting, tight Cascade 0, SSAO, ACES Volume, SharedPlates Material Library) and locks visual quality on 1 real Unity Vertical Slice before parallel asset production.
---

# Unity-First LookDev & Vertical Slice Gate (`u3d-lookdev`)

Executes **Step 2 (`step-02-unity-lookdev-slice`)**. Never judge lighting or materials on spheres or Blender Cycles — lock the exact final look **inside Unity** on a real Vertical Slice BEFORE fanning out parallel asset steps.

## 1. Deterministic Engine Setup (Zero Ad-Hoc Lighting Scripts!)
1. Generate seamless shared PBR textures (`SharedPlates`) from `art-direction.md` using `scripts/python/image_to_pbr.py` (`--make-seamless` for tiled stone/plaster/roof/terrain; `--alpha-cutout --chroma-mode white` for `#FFFFFF` foliage cutouts).
2. Populate `Assets/_AI_Generated/Maps/<sceneId>/Data/material-library.json` and `lookdev-profile.json`:
   - Set `"worldSpaceUV": true` on tiled stone, granite pavers, curbs, plaster walls, and karst cliffs so non-uniform architectural scales NEVER stretch UVs.
   - Keep `"weatheringDefaults"` clean (`wetStrength: 0`, `mossStrength: 0`, `rainStreakStrength: 0`, `ageStrength: 0.05`) unless `art-direction.md` explicitly requests swamp/ruin weathering (`>= 0.35`).
3. Run the deterministic engine tool (0 AI lighting bugs):
   ```powershell
   unity command script run --project-path <project> --file <kit>/scripts/unity/Tools/LookdevPresetEngine.cs --entry LookdevPresetEngine.ApplyProfileJson --args '["Assets/_AI_Generated/Maps/<sceneId>/Data/lookdev-profile.json"]'
   ```
   This automatically locks:
   - Directional Sun + Trilight Ambient
   - URP 4-Cascade Shadow Splits with **`Cascade 0 <= 36–40 m`** (crisp close-up eave/step shadows!) and `shadowDistance >= orthoDist + 160 m`
   - Persistent URP `VolumeProfile` (`ACES Tonemapping`, `ColorAdjustments`, `SMH`, subtle `Bloom` — 0 null components) + URP SSAO
   - All `SharedPlates` `.mat` files with GPU Instancing ON.

## 2. Pipeline Shader Standards (UPM Packages)
- **URP (`com.vanch.u3d-workflow.urp`):** `URP_MobileWeatheredArch` (architecture/stone/wood), `URP_MobileFoliageCutout` (`VFACE` double-sided normals + sky ambient floor, zero pitch-black leaves), `URP_MobileStylizedWater` (ortho-safe depth, feathered foam, subtle glints), `URP_MobileTerrainAntiTile`, `URP_MobileTerrainGrassBlended`, `URP_MobileOrthoSafeMist`.
- **BIRP (`com.vanch.u3d-workflow.birp`):** `Standard`, `BIRP_MobileFoliageCutout`, `BIRP_MobileTerrainAntiTile`, `BIRP_MobileTerrainGrassBlended`.
- Lint any custom shader edit via `python -B <kit>/scripts/python/lint_shaders.py <path> --fail-on-warnings`.

## 3. Mandatory Vertical Slice Proof (`HC-2A` Gate)
Build or place **1 Representative Vertical Slice** in the active Unity scene:
- **1 Hero Landmark** (or Zone-1 Hall) + **1 Smooth-vs-Brick Plaza/Curb Corner** + **1 Waterline / Pond** + **1 Foliage Cluster**.
- Capture two sharp `1280×720` Unity renders (`unity-vertical-slice.png` & `unity-hero-closeup.png`) + run `scripts/unity/Checks/SampleSceneProbe.cs` (`AuditLookdevJson` -> `lookdev-integrity.json`).
- Verify `lookdev-integrity.json` reports `passed: true`, `recalculatedNormalMapMeshes: []`, `cascade0RangeMeters <= 60`, `doubleDarkenedMaterials: []`, `glossyPlasticMaterials: []`.
- Pass `qa-lookdev` Blind QA, then **PAUSE (`pauseAfter: true`) for Human `HC-2A` Visual Sign-Off** before parallel Step 3 asset generation.

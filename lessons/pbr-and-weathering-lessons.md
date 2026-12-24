# Tier 3 Lessons — PBR Material Craft, Weathering & Texture Hygiene

> Read before running `image_to_pbr.py` (`u3d-ref-pbr-extraction`) or tuning URP/BIRP materials (`u3d-urp-rendering` / `u3d-birp-rendering`). Keep entries crisp (`<= 12 KB` total).

---

## `L-PBR-01` — Anti-Sterile Natural Weathering & Patina After `--delight`
- **Symptom:** Baked PBR assets look overly clean, uniform, and "plastic/digital" compared to the rich, hand-weathered original game reference — even when colors are technically accurate.
- **Root Cause:** Aggressive `--delight` flattens natural tonal drift across tiles/bricks, while uniform smoothness values leave crevices just as shiny as worn edges, erasing aged moss, water streaks, mortar grit, and lacquer patina.
- **Proven Fix:** Use `image_to_pbr.py` with `--weathering <0.0..1.0>` (typically `0.45–0.70` for historical/wuxia architecture) and `--weather-style {roof,stone,wood,gold}`:
  1. **Crevice AO & Patina Darkening:** Darken deep heightfield valleys (tile ribs, ashlar mortar joints, carved reliefs, gilt crevices) with warm earthy moss/soot tint instead of sterile black.
  2. **Natural Organic Mottling & Per-Unit Variation:** Blend low- and mid-frequency seamless value-noise variation (subtle sun-bleaching & mineral grain) + vertical rain-streak / damp-base gradient (`V = 0` darker near ground/eaves).
  3. **Roughness Contrast in MaskMap Alpha:** Keep raised glazed/worn crowns moderately glossy while dropping recessed crevices/moss to matte (`smoothness 0.04–0.12`), and wire `_OcclusionMap` (`_OcclusionStrength = 0.65–0.80`) on URP Lit!
- **Regression Check:** Side-by-side `Ref Plaza ↔ 3D` comparison shows matching aged visual density, readable mortar/tile crevices, and zero flat "freshly painted plastic" sheen.

## `L-PBR-02` — Trim Sheet Band Density & `Wa Dang` Drip-Tile Eave Lock
- **Symptom:** Roof eaves lack bright rhythmic circular `wa dang` drip-tile trim, or plinth ashlar bricks look blurry/stretched compared to colonnade doors.
- **Root Cause:** Mapping an overly narrow vertical strip (`10%` of a shared trim sheet) onto large stone walls, or mapping roof tiles with `V = 0..1` inverted so `wa dang` discs sit at the ridge instead of the eave.
- **Proven Fix:** Dedicate a clean tileable square PBR map (`512×512`) to ashlar stone plinths/stairs (never stretch a narrow `100 px` strip from a facade trim sheet across 15 m walls!). On glazed roof trim sheets, place `wa dang` eave discs along `V = 0..0.12` (`TextureWrapMode.Repeat` in U, `Clamp` in V) and lock roof meshes to map `t = 0 (ridge) → V = 0.96` down to `t = 1 (eave) → V = 0.02`.
- **Regression Check:** Close-ups (`DetailRoof`, `DetailPortal`) show crisp round `wa dang` drip-tiles along every outer eave and uniform `256–512 px/m` texel density across stone, wood, and tile.

## `L-PBR-03` — Mobile ASTC, GPU Instancing & Pipeline Shader Isolation
- **Symptom:** Pink shaders, slow mobile draw calls, bloated texture RAM, or normal maps looking inverted/flat.
- **Root Cause:** Leaving `Default-Diffuse`/Standard shaders in URP (or URP shaders in BIRP), forgetting `TextureImporterType.NormalMap`, leaving `isReadable = true`, or omitting `enableInstancing = true`.
- **Proven Fix:** Explicitly bind `Universal Render Pipeline/Lit` (Type A / Type B URP) or `Standard` (Type B BIRP); set `enableInstancing = true`; configure `TextureImporter` Android ASTC (`6×6` Albedo/Mask, `5×5` Normal), `mipmapEnabled = true`, `isReadable = false`; always run `AuditMobileBudget.RunJson` to confirm `instancingDisabledMaterialCount == 0` and max texture size `<= 2048`.
- **Regression Check:** `AuditMobileBudget` passes with `0` warnings and `0` instancing gaps on both Study and Region scenes.

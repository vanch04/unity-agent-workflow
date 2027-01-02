# Art Direction Contract — `<Project / Map Name>`

> Locked at **`HC-0`** via `u3d-art-direction`. All downstream Stage 1–4 skills (`u3d-terrain-craft`, `u3d-ref-blueprint`, `u3d-material-textures`, `u3d-mesh-architecture`, `u3d-foliage-craft`, `u3d-urp-rendering`/`u3d-birp-rendering`) read **this single file** instead of hardcoding pure PBR.

## 1. Three-Axis Style & Biome Lock (`HC-0`)

- **Preset / Custom Mix:** `<e.g. wuxia_jx3d_signature>`
- **Primary Visual Style (`50%–80%`):** `<semi_realistic_pbr>` — weight **`0.55`**
- **Secondary Infusion(s) (`10%–35%`):** `<handpainted_stylized>` (**`0.30`**), `<ink_wash_painterly>` (**`0.15`**)
- **Architectural / Cultural Style:** `<east_asian_classical | wuxia_jiangnan_town | wuxia_frontier_desert | wuxia_nomad_tribal | european_medieval | modern_urban_scifi>`
- **Environment Biome:** `<temperate_jiangnan | autumn_mountain | alpine_snow | arid_desert | steppe_grassland | highland_jungle | urban_ruins>` (`--biome` flag: `<temperate|autumn|snow|desert|steppe|jungle|urban>`)

### Layer Ownership (Conflict Resolution)
| Layer | Owner Style | Concrete Direction |
| :--- | :--- | :--- |
| **Core Shader & Surface PBR** | `<Primary>` | `<e.g. URP/Lit + URP_MobileFoliageCutout; realistic tile glaze & satin gilt>` |
| **Albedo, Color & Bevels** | `<Secondary 1>` | `<e.g. Painterly brushstrokes, warm/cool tinted shadows, 1.15x readable bevels>` |
| **Atmosphere & Silhouettes** | `<Secondary 2>` | `<e.g. Misty depth separation, calligraphic S-curve trees, airy negative space>` |

## 2. Blended Numeric Knobs (Auto-Computed from Weights)

| Parameter | Blended Value | Usage |
| :--- | :--- | :--- |
| `pbrMode` | `<full_pbr \| painted_pbr \| clean_toon \| palette_lut>` | Controls whether `image_to_pbr.py` runs |
| `weathering` | `<0.00–0.70>` | `image_to_pbr.py --weathering` |
| `normalStrength` | `<0.0–5.5>` | `image_to_pbr.py --normal-strength` |
| `delightStrength` | `<0.15–0.50>` | `image_to_pbr.py --delight` |
| `bevelFactor` | `<1.0–1.5>` | Architectural trim & edge chamfer readability |
| `wrapLighting` / `translucency` | `<0.25–0.55>` | Soft diffuse wrap & backlit foliage glow |
| `polyBudgetFactor` | `<0.35–1.00>` | Multiplier against `MOBILE_ASSET_STANDARDS.md` LOD0 ceiling |

## 3. Biome & Environment Contract (Baked from `lessons/biome-recipes.md`)

- **4 TerrainLayer Roles (`L0..L3`):** `L0` `<base>` · `L1` `<trail>` · `L2` `<contact AO / shade>` · `L3` `<edge/cobble/rock>`
- **Anti-Tile Shader Tints:** `_Layer2Tint` `<#HEX>` · `_MacroWarmTint` `<#HEX>` · `_MacroCoolTint` `<#HEX>`
- **Foliage Ecosystem & `Slice 3D` Grass:** Trees `<Mother / Mid species>` · Ground flora `<species>` · 3D Grass density `<0%–100%>` (`>= 85%` anchored)
- **Cliff Geology & Water:** Cliffs `<rock type>` · Water `<color/clarity/shoreline>`
- **Lighting, Fog & Weather:** Sun `<pitch deg + #HEX>` · Ambient `<#HEX>` · Fog `<range m + #HEX>` · Weather `<wind/rain/snow/mist>`

## 4. Concrete Visual Style DNA, Style Anchors & Objective Color Bible (HSV/Hex Lock)

- **Visual Style Anchor Assets (MANDATORY: attach 2–4 to EVERY turnaround & `SharedPlates` prompt!):**
  - Map Mood/Palette Ref: `<artifacts/references/<sceneId>/01-overview.jpg>`
  - Dedicated Water/Lookdev Style Ref (when present): `<artifacts/references/<sceneId>/water_style_ref.png>`
  - Authentic Existing Texture / Hero DNA (2–3 files): `<Assets/ArtResources/.../Stone_Albedo.png>`, `<.../Timber_Albedo.png>`
- **Locked Objective HSV / Hex Swatches (Paste into every turnaround & plate prompt — zero washed-out grey-beige drift):**
  - Water Shallow / Mid / Deep: `<#HEX (H/S/V)>` / `<#HEX>` / `<#HEX>`
  - Terrain Base / Bank / Shadow AO: `<#HEX>` / `<#HEX>` / `<#HEX>`
  - Architecture Primary Wood / Roof / Stone / Accent: `<#HEX>` / `<#HEX>` / `<#HEX>` / `<#HEX>`
  - Foliage Root / Mid / Tip: `<#HEX / #HEX / #HEX>`
  - Roughness Hierarchy Target (`spread >= 0.18`): Metal/Jade `<0.32–0.48>` · Wet Stone `<0.52–0.65>` · Weathered Wood `<0.68–0.76>` · Stone Masonry `<0.78–0.84>` · Thatch/Cloth `<0.86–0.92>`
- **Sun & Shadow Mood:** `<e.g. Warm golden-neutral sun (#FFF7E6) + cool mossy-teal sky ambient — zero dead black shadows>`
- **Surface & Foliage Rendering Spec:** `<e.g. Photo-referenced matte semi-PBR botanical cards matching ArtResources venation & muted olive tones; PURE SOLID FLAT WHITE (#FFFFFF) cutout backdrop -> image_to_pbr.py --alpha-cutout --chroma-mode white --dilate-px 18 --seat-bottom (NEVER blue screen on green/natural foliage!).>`
- **Negative Style Guardrails (STRICTLY FORBIDDEN):** `<e.g. NO cartoon/vector outlines, NO pastel/cyan bounce, NO drawn dirt mounds beneath grass stems, NO flat plastic shading.>`
- **3-Tier Asset Sourcing Lock:** `Tier 1` Direct Read-Only Library → `Tier 2` Reference-Guided Upgrade (inspect/attach existing asset first!) → `Tier 3` Full Scratch Only when library has zero match.

## 5. Locked `STYLE_ANCHOR` (Paste Verbatim Into Every `image-generator` Prompt)

```text
[STYLE_ANCHOR]
Art direction: <concise blended art-direction summary + realism bar matching attached project Style Anchor assets>.
Era, brushwork & materials: <materials, patina level, realistic venation/grain vs painterly brushwork, explicit forbidden cartoon/outline traits>.
Lighting & cutout backdrop: Flat, even overcast diffuse studio illumination; zero harsh directional sunlight, zero cast floor shadows, zero fog, zero bloom. For alpha cutouts, use a PURE SOLID FLAT WHITE (#FFFFFF) background with zero ambient color bounce.
Color discipline: Match locked palette swatches above without oversaturation.
```

# Art Direction Contract — `<Project / Map Name>`

> Locked at **`HC-0`** via `u3d-art-direction`. All downstream Stage 1–4 skills (`u3d-terrain-craft`, `u3d-ref-blueprint`, `u3d-material-textures`, `u3d-mesh-architecture`, `u3d-foliage-craft`, `u3d-urp-rendering`/`u3d-birp-rendering`) read **this single file** instead of hardcoding pure PBR.

## 1. Two-Axis Style Lock & Weighted Mix

- **Preset / Custom Mix:** `<e.g. wuxia_jx3d_signature>`
- **Primary Visual Style (`50%–80%`):** `<semi_realistic_pbr>` — weight **`0.55`**
- **Secondary Infusion(s) (`10%–35%`):** `<handpainted_stylized>` (**`0.30`**), `<ink_wash_painterly>` (**`0.15`**)
- **Architectural / Cultural Style:** `<east_asian_classical>` (`lessons/arch-styles/east-asian-classical.md`)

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

## 3. Color Palette, Lighting Mood & Foliage Grammar

- **Core Swatches:** Primary `<#HEX>`, Accent `<#HEX>`, Neutral Stone/Plaster `<#HEX>`, Deep Wood `<#HEX>`, Foliage `<#HEX>`
- **Sun & Shadow Mood:** `<e.g. Warm golden-neutral sun (#FFF7E6) + cool slate-violet/mossy ambient bounce — zero dead black shadows>`
- **Foliage Grammar:** `<e.g. Botanical cutout sprays on #0848D8 + spherical normals + S-curve gnarled trunks; Hero 1.8k–2.5k / Grove 300–420 tris>`

## 4. Locked `STYLE_ANCHOR` (Paste Verbatim Into Every `image-generator` Prompt)

```text
[STYLE_ANCHOR]
Art direction: <concise blended art-direction summary matching the mix above>.
Era & materials: <materials, patina level, brushwork level>.
Lighting & neutral studio contract: Flat, even, overcast diffuse studio illumination; zero harsh directional sunlight, zero cast floor shadows, zero fog, zero bloom.
Color discipline: Match locked palette swatches above without oversaturation.
```

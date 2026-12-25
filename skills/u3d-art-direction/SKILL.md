---
name: u3d-art-direction
description: "Phase 0 (HC-0) Art Direction & Layered Style-Mix skill: analyzes refs to lock a 2-axis contract (visualStyleMix 1 primary + 1-2 secondary infusions with Layer Ownership and numeric knob blending x architecturalStyle), bakes one self-contained art-direction.md so downstream stages never hardcode pure PBR."
---

# Art Direction & Layered Style-Mix Lock (`Phase 0 / HC-0`)

Prevent the pipeline from blindly forcing weathered photoreal PBR onto every game. Run during **Phase 0 (`HC-0`)** alongside [u3d-scene-director](../u3d-scene-director/SKILL.md) to lock a single, consistent visual identity before any layout, turnaround, texture, mesh, or shader is generated.

## 1. Two-Axis Style Matrix (`visualStyleMix` × `architecturalStyle`)

Lock **two independent axes** from [skill-router.json](../skill-router.json):
- **Axis A — `visualStyleMix` (Rendering, Texture, Lighting & Foliage Grammar):** Choose **1 Primary style (`50%–80%`)** + optionally **1–2 Secondary infusions (`10%–35%`)** summing to `100%` (never mix 4+ conflicting styles!):
  - `semi_realistic_pbr` ([semi-realistic-pbr.md](../../lessons/art-styles/semi-realistic-pbr.md))
  - `handpainted_stylized` ([handpainted-stylized.md](../../lessons/art-styles/handpainted-stylized.md))
  - `anime_cel_toon` ([anime-cel-toon.md](../../lessons/art-styles/anime-cel-toon.md))
  - `lowpoly_flat_minimal` ([lowpoly-flat-minimal.md](../../lessons/art-styles/lowpoly-flat-minimal.md))
  - `ink_wash_painterly` ([ink-wash-painterly.md](../../lessons/art-styles/ink-wash-painterly.md))
  - *Built-in mix presets in `skill-router.json`:* `wuxia_jx3d_signature` (`55% PBR + 30% HandPainted + 15% InkWash`), `stylized_wuxia_painterly` (`55% HandPainted + 25% InkWash + 20% AnimeCel`), `genshin_stylized` (`65% AnimeCel + 25% HandPainted + 10% PBR`), `arcane_painterly` (`50% HandPainted + 35% PBR + 15% InkWash`), `ghibli_watercolor` (`55% AnimeCel + 30% InkWash + 15% HandPainted`).
- **Axis B — `architecturalStyle` (Cultural & Structural Grammar):** `east_asian_classical` | `european_medieval` | `modern_urban_scifi` (see [lessons/README.md](../../lessons/README.md)).

## 2. Layered Style-Mix Rules (Zero Visual Conflict)

When blending `1 Primary + 1–2 Secondaries`, resolve every potential conflict explicitly by **Layer Ownership**:
1. **Primary Owns the Core Shader Pipeline:** All buildings, props, and terrain share ONE coherent lighting model (never mix half Toon-outlined buildings with half gritty PBR trees!).
2. **Assign Each Secondary a Distinct Visual Layer:** e.g. in `wuxia_jx3d_signature`:
   - `semi_realistic_pbr` (`55%`) owns **Materials & PBR Response** (`URP/Lit`, glazed tile/gilt roughness, normal depth).
   - `handpainted_stylized` (`30%`) owns **Albedo Brushwork, Color Harmony & Chunky Bevels** (warm/cool tinted shadows, readable painted petals/wood).
   - `ink_wash_painterly` (`15%`) owns **Atmosphere & Calligraphic Silhouettes** (misty depth separation, gnarled S-curve bonsai/peach trunks, crisp negative space).
3. **Interpolate Numeric Knobs Mathematically:** Blend each loaded style's 6 numeric knobs (`weathering`, `normalStrength`, `delight`, `bevelFactor`, `wrapLighting`, `polyBudgetFactor`) by weights `(w1, w2, w3)` so `image_to_pbr.py` and Unity builders receive exact numbers instead of vague adjectives:
   - *Skip Rule:* If `lowpoly_flat_minimal >= 60%`, skip `image_to_pbr.py` entirely and use Palette LUT + Vertex Color; if `anime_cel_toon >= 60%`, set `weathering = 0.0` and omit gritty normals!

## 3. Single-File Bake & Concrete Image-Gen Grounding (`HC-0` Output)

1. During `Phase 0` ONLY, read the `1–3` relevant `lessons/art-styles/*.md` files AND inspect **2–4 actual project reference/artist textures** (e.g., `ArtResources` foliage/stone/wood textures on Type B repos, or map ref crops on Type A).
2. Synthesize ONE compact **`<project>/docs/art-direction.md`** (`<= 3.5 KB`, from [art-direction.template.md](../../docs/templates/art-direction.template.md)) containing:
   - `visualStyleMix`, `Layer Ownership`, blended numeric knobs, and 5+ concrete palette swatches + shadow hue.
   - **Visual Style Anchor Paths:** Exact file paths to 2–4 real project textures/refs that MUST be attached alongside every `image-generator` prompt so AI never drifts into cartoon/vector/storybook style!
   - **Surface & Foliage Realism Spec + Negative Style Guardrails:** Explicit brushwork/detail bar (e.g., photo-referenced matte PBR veins vs. clean cel shading), explicit **PURE SOLID FLAT WHITE `#FFFFFF` cutout backdrop rule** (never blue screen for green/natural flora!), and explicit `FORBIDDEN` traits (`NO dark ink outlines`, `NO pastel/cyan bounce`, `NO drawn dirt mounds under grass stems`).
   - **3-Tier Asset Sourcing Lock:** `Tier 1` Direct Existing Library → `Tier 2` Reference-Guided Upgrade → `Tier 3` Full Scratch Only.
3. Present the proposed Art Direction alongside the `HC-0` production plan and **ask the user to confirm or remix weights** before starting Stage 1 or Stage 2.
4. From Stage 1 onward, downstream skills ([u3d-terrain-craft](../u3d-terrain-craft/SKILL.md), [u3d-ref-blueprint](../u3d-ref-blueprint/SKILL.md), [u3d-material-textures](../u3d-material-textures/SKILL.md), [u3d-mesh-architecture](../u3d-mesh-architecture/SKILL.md), [u3d-foliage-craft](../u3d-foliage-craft/SKILL.md), [u3d-urp-rendering](../u3d-urp-rendering/SKILL.md), [u3d-birp-rendering](../u3d-birp-rendering/SKILL.md)) read **ONLY `<project>/docs/art-direction.md`** — zero re-loading of all 5 style files!

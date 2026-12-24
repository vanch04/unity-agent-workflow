# Visual Style Preset — Low-Poly Flat / Minimalist (`lowpoly_flat_minimal`)

> Tier-3 Art Style (`lessons/art-styles/`). Reference examples: *Monument Valley, Firewatch, Lonely Mountains, Stylized Hyper-Casual / Mobile Diorama*.

## Numeric Knob Signature (Weight `1.0`)
- `pbrMode`: `palette_lut` | `weathering`: `0.00` | `normalStrength`: `0.0` | `delight`: `0.00` | `bevelFactor`: `1.00` | `wrapLighting`: `0.35` | `polyBudgetFactor`: `0.38`

## Pipeline Contract
- **Shaders:** Ultra-light `URP/SimpleLit` or custom **URP Vertex-Color Flat Lit** (`smoothness 0.04–0.12`, `enableInstancing = true`). Lighting contrast and color harmony carry 100% of the beauty!
- **Textures (`SKIP image_to_pbr.py`!):** **DO NOT generate 1K/2K PBR maps!** Use either per-face **Vertex Colors** or a single shared **`64×64` / `256×256` Palette Gradient LUT** (`FilterMode.Point` or linear vertical gradient bands) across the entire level — near-zero texture VRAM and single-batch draw calls!
- **Mesh & Silhouette:** Deliberate **faceted flat shading** (unshared face vertices or sharp hard edges so every triangle facet catches light cleanly), strict **`25%–45%` of standard LOD0 poly budget**, iconic bold geometric silhouettes.
- **Foliage:** Sculpted faceted polyhedral / layered-cone / cloud-icosahedron crowns (`60–220 tris` Hero, `24–80 tris` Grove) with warm-to-cool vertical Vertex Color gradients — zero alpha-cutout overdraw!

## Infusion Rules (When Used as a `10%–35%` Secondary Style)
- Tightens polygon discipline, simplifies micro-clutter into bold clean planes, and pushes stronger directional light-vs-shadow color contrast.

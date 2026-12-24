# Visual Style Preset — Ink-Wash / East Asian Painterly (`ink_wash_painterly`)

> Tier-3 Art Style (`lessons/art-styles/`). Reference examples: *Guohua / Thủy Mặc (Sumi-e), Okami, Xuan-Yuan Sword, JX3 Ink/Scenic Art*.

## Numeric Knob Signature (Weight `1.0`)
- `pbrMode`: `painted_pbr` | `weathering`: `0.20` | `normalStrength`: `1.2` | `delight`: `0.20` | `bevelFactor`: `1.15` | `wrapLighting`: `0.52` | `polyBudgetFactor`: `0.85`

## Pipeline Contract
- **Shaders:** Soft wrapped `URP/Lit` or custom **URP Ink/Watercolor Shader** featuring subtle dark-ink Fresnel grazing rim (`ink-wash contour`), gentle Xuan-paper/mineral grain modulation, and **layered atmospheric depth mist** separating Foreground (crisp dark ink contrast) → Midground (rich mineral jade/vermilion/blush) → Background (pale misty wash / *lưu bạch* negative space).
- **Textures:** Restrained mineral-pigment palette (ink charcoal, Xuan ivory, mineral jade/malachite, muted cinnabar, blush pink) with soft watercolor wet-edge bleed; keep `--normal-strength` subtle (`0.8–1.6`) so painted ink strokes aren't drowned by noisy bump maps.
- **Mesh & Silhouette:** Prioritize **calligraphic line rhythm** — dramatic swept roof horns (`Qiao Jiao`), slender elegant proportions, strong figure-ground contrast against misty valleys.
- **Foliage:** Bonsai / calligraphic S-curve dark ink-bark trunks & expressive spreading boughs clearly visible through airy, sparkling blossom/pine clusters (never heavy opaque spheres!).

## Infusion Rules (When Used as a `10%–35%` Secondary Style)
- Elevates Wuxia/historical PBR scenes with poetic Eastern atmosphere: introduces calligraphic S-curved trees, higher foreground-vs-background mist separation, mineral pigment restraint, and airy open negative space (ideal `15%` finishing layer in `wuxia_jx3d_signature`!).

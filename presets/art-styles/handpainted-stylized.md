# Visual Style Preset — Hand-Painted Stylized (`handpainted_stylized`)

> Tier-3 Art Style (`lessons/art-styles/`). Reference examples: *World of Warcraft, Wild Rift, Torchlight, League of Legends, Arcane-adjacent RPGs*.

## Numeric Knob Signature (Weight `1.0`)
- `pbrMode`: `painted_pbr` | `weathering`: `0.15` | `normalStrength`: `3.4` | `delight`: `0.22` | `bevelFactor`: `1.30` | `wrapLighting`: `0.48` | `polyBudgetFactor`: `0.90`

## Pipeline Contract
- **Shaders:** `Universal Render Pipeline/Lit` with low-contrast satin/matte smoothness (`0.08–0.24`) or soft wrapped foliage/stylized shaders (`_WrapLighting 0.45–0.55`). Shadows MUST carry warm/cool hue shifts (indigo/plum/teal in shadows, golden warmth in highlights — never muddy black!).
- **Textures (`image_to_pbr.py`):** **Albedo brushwork is king!** Keep `--delight 0.18–0.28` so intentional painted value gradients and soft top-to-bottom light falloff survive. Use crisp carved Scharr `--normal-strength 2.8–4.0` (with matte-satin smoothness `0.08–0.24` on stone/plaster/wood and `0.28–0.38` on glazed ceramic roofs) so masonry, roof flutes, and carved panels break up broad specular reflections instead of looking smooth/plastic; avoid gritty high-frequency noise (`--weathering <= 0.20`).
- **Mesh & Silhouette:** Exaggerate readability at game camera distance — chunkier beams/frames/chamfers (`bevelFactor 1.25–1.35×`), slightly tapered heroic proportions, clean bold shapes over microscopic clutter.
- **Foliage:** Bold painterly leaf/blossom clusters with clear brushstroke shapes, warm sunlit crown tips (`Vertex AO RGB` gradient), slightly larger cluster cards with clean soft silhouettes.

## Infusion Rules (When Used as a `10%–35%` Secondary Style)
- Softens harsh photoreal noise in PBR projects: lowers `delight` & `normalStrength`, injects warm-vs-cool painted color richness into Albedo & shadows, and thickens bevels/ornaments so they pop cleanly from isometric distance (ideal `30%` layer in `wuxia_jx3d_signature`!).

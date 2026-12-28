# Tier 3 Lessons — PBR Material Craft, Weathering & Texture Hygiene (`L-PBR-01..06`)

> On-demand reference for `u3d-material-textures`, `u3d-urp-rendering`, and `u3d-birp-rendering`.

## `L-PBR-01` — Natural Weathering & Patina After `--delight`
- **Cause:** Aggressive `--delight` flattens natural tonal drift while uniform smoothness makes recessed joints as glossy as worn edges, yielding a sterile "plastic" look.
- **Fix:** Drive `image_to_pbr.py --weathering <knob> --weather-style {roof,stone,wood,gold}` from `art-direction.md`: darken recessed crevices with earthy patina, blend seamless organic mottling + bottom-edge dampness, drop crevice smoothness (`0.04–0.12`) while keeping raised worn crowns higher, and wire `_OcclusionMap = _M` (`0.60–0.80`).
- **Check:** Side-by-side `Ref ↔ 3D` matches aged visual density with readable mortar/tile crevices and zero flat plastic sheen.

## `L-PBR-02` — Dedicated Square Masonry Maps & Eave Drip-Tile Band Lock
- **Cause:** Stretching a thin strip (`10%` of a shared trim sheet) across large plinth walls causes blurry bricks, and inverted `V` flips eave trim bands onto the ridge.
- **Fix:** Give broad stone/plinth/cliff surfaces dedicated square `512²` tileables. On horizontal roof trim sheets (`Template 4B`, `--wrap-x` only, `Repeat` U / `Clamp` V), place eave drip-tile bands along `V = 0..0.12` and map roof slopes from ridge (`V ≈ 0.96`) down to eave (`V ≈ 0.02`).
- **Check:** Close-ups show crisp eave trim along outer eaves and consistent `256–512 px/m` texel density across stone, wood, and roof.

## `L-PBR-03` — Mobile ASTC, GPU Instancing & Pipeline Shader Isolation
- **Cause:** Mixing Built-in `Standard` shaders in URP (or URP shaders in BIRP), forgetting `TextureImporterType.NormalMap`, leaving `isReadable = true`, or leaving `enableInstancing = false`.
- **Fix:** Bind pipeline-matched shaders (`URP/Lit` or BIRP `Standard`, plus UPM package shaders from `com.vanch.u3d-workflow.{urp,birp}`), run `AssetStudyTools.ConfigurePbrTextureSetJson` (ASTC `6×6` `_D`/`_M`, `5×5`/`4×4` `_N`, `isReadable = false`, Mipmaps ON), and enable `enableInstancing = true`.
- **Check:** `AuditMobileBudget.RunJson` reports 0 shader errors and `instancingDisabledMaterialCount == 0`.

## `L-PBR-04` — Low-Anchor Seamless Ground Tiles (`--make-seamless`)
- **Cause:** High-contrast "anchor" features inside a tile (lone dark cracks, oversized rocks, bright flower clumps) plus wrap-border jumps create diagonal grid patterns when repeated across wide maps.
- **Fix:** Keep base ground tiles low-anchor and evenly lit (offload standout pebbles/flowers to sparse instanced details), bake via `image_to_pbr.py --wrap-x --wrap-y --make-seamless 0.14 --delight 0.48..0.65 --tile-preview`, verify zero seams on the 2×2 preview, and pair with `URP/BIRP_MobileTerrainAntiTile.shader`.
- **Check:** Both 2×2 preview and wide `OverviewIso` show zero grid lines or repeating diagonal waves.

## `L-PBR-05` — Material `_MainTex_ST` Audit, World-Space UV Slabs & Sink-Don't-Squish
- **Cause:** Reusing strip-multiplied materials (`_MainTex_ST` e.g. `(1, 8)`) on single modules, sharing fixed-tiling materials across differently-sized `PrimitiveType.Cube` slabs, or squishing `scaleY` on textured 3D walls.
- **Fix:** (1) Inspect `_MainTex_ST` and diffuse tile grid before binding (reset strip scaling on single modules; never wrap a `1×1` baked UV atlas onto a stretched cube); (2) Build plazas, forecourts, and plinth cores as world-meter planar UV meshes (`U = w/tileM`, `V = d/tileM`, `_MainTex_ST = (1,1)`); (3) Keep buildings/walls near-uniform (`max/min <= 1.12`) — to lower a tall wall, **sink its base underground at `1:1:1` scale** instead of squishing `scaleY`.
- **Check:** Close-ups across plazas, curbs, walls, and docks show uniform 1:1 brick/stone aspect ratios.

## `L-PBR-06` — Pre-Placement Curb/Decal Audit & Continuous 3D Beveled Strip Meshes
- **Cause:** Tiling a transparent-bordered decal texture across wide slabs (black seams), or assembling long plaza curbs from dozens of overlapping scaled modules (squished trims + corner Z-fighting).
- **Fix:** Visually inspect diffuse PNGs before repeating (pick seamless full-frame masonry textures, never framed decals). For long architectural curbs/edging, generate one lightweight continuous 3D beveled strip mesh with linear world-meter UVs, `-0.08 m` side skirts, and flush butt-joint corners reading the artist diffuse/normal directly.
- **Check:** Plaza borders and 90° corners show crisp 1:1 trim texture with zero black borders or Z-fighting.

## `L-PBR-07` — Zero-Tri World-Space Architectural Weathering & Per-Zone Tonal Differentiation
- **Cause:** Reusing clean tileable wood/stone/roof materials across an entire region makes every building, courtyard deck, and boardwalk look brand-new and factory-uniform, disconnecting architecture from humid/aged biomes.
- **Fix:** Bind the shared drop-in GPU-instanced, SRP-Batcher-compatible world-space weathering shader (`UnityAgentWorkflow/URP_MobileWeatheredArch` in `packages/com.vanch.u3d-workflow.urp`, `0` extra triangles, preserving `_BaseMap`/`_BumpMap`/`_MetallicGlossMap`) driving: (1) **uneven waterline dampness** (albedo darkening + smoothness boost near `waterLevel`); (2) **patchy world-space moss/lichen or frost-crevice grime** biased to upward normals, lower elevations, and courtyard perimeters; (3) **macro plank/stone aging & vertical rain-streaking** to break flat decks; and (4) **subtle per-zone `_ZoneTint` differentiation** across landmarks/districts. **Readability Guard:** Cap broad deck/boardwalk albedo darkening around `-15%..-25%` (avoid crushing planks to muddy charcoal) and keep subtle grazing rim lighting so structures stay crisp in high isometric views.
- **Check:** Before-vs-after zone close-ups show distinct aged character, wet pilings, and patchy moss across zones with `+0` triangles, `instancingDisabledMaterialCount == 0`, and readable plank detail in `OverviewIso`.

# Terrain Sculpting, Painting, Anti-Stretching & Shader Guide

Detailed reference for [u3d-terrain-craft](../SKILL.md).

## 1. The 4-Layer Mobile Splatting Contract (1-Pass Android Budget)

Keep every Unity `TerrainData` tile strictly at **`<= 4 TerrainLayer`s** (exceeding 4 doubles Terrain fragment/bandwidth cost on mobile GPUs):

| Slot | Role | Typical Material (`tileSize`) | Painting Signal |
| :--- | :--- | :--- | :--- |
| **Layer 0 (Base)** | Dominant biome ground | Meadow grass / Snowfield / Desert sand (`5–7 m`) | Default base fill (`sum == 1.0`) |
| **Layer 1 (Primary Path)** | Walkable roads & yards | Packed dirt / Cobble / Packed snow (`4–6 m`) | Mask `'D'` + vector `roads[]` + multi-octave edge noise |
| **Layer 2 (Wear / Rock)** | Shoulders, slopes & cliffs | Gravel / Mossy cliff rock / Scree (`4–5 m`) | Road shoulders + `td.GetSteepness() > 22°` (`SmoothStepEdge(22, 44, steep)`) |
| **Layer 3 (Accent / Moisture)** | Wet banks, wall bases & shade | Damp humus / Mud / Stone curb transition (`4–5 m`) | Mask `'P'`/`'M'` + water depth `< waterY + 0.35 m` + wall/plaza perimeters |

> **Style Adaptation (`art-direction.md`):**
> - `semi_realistic_pbr` / `wuxia_jx3d_signature`: Bake all 4 layers via `Template 4A` + `image_to_pbr.py --wrap-x --wrap-y --weathering 0.35..0.55`, matte smoothness `0.06–0.16`.
> - `handpainted_stylized` / `anime_cel_toon`: Soft painted brushwork or clean color gradients (`--delight 0.22`, `--normal-strength 0.5..1.8`, `--weathering 0.0..0.15`).
> - `lowpoly_flat_minimal`: Skip Unity `Terrain` and generate a clean faceted mesh terrain with per-face Vertex Colors (`<= 12k–20k` tris).

## 2. Custom Biome Palette JSON (`rectified_to_terrain_mask.py --palette`)

When a reference uses non-temperate biomes (snow, desert, autumn red-maple, volcanic, night urban), pass `--biome <preset>` OR supply a custom `--palette <biome-palette.json>` sampled directly from `rectified-ground.png`:

```json
{
  "backgroundRGB": [71, 71, 71],
  "bgTolerance": 10,
  "prototypes": [
    { "code": "G", "rgb": [228, 232, 238], "label": "Snowfield" },
    { "code": "D", "rgb": [152, 146, 138], "label": "PackedTrail" },
    { "code": "P", "rgb": [110, 114, 120], "label": "StonePlaza" },
    { "code": "W", "rgb": [62, 118, 134],  "label": "FrozenRiver" },
    { "code": "M", "rgb": [54, 72, 62],    "label": "PineCanopyShadow" }
  ]
}
```

## 3. Heightmap Precision, Multi-Tier Ray Sampling & Pad Clearance

1. **Datum Headroom (`baseRefY`):** Never place gameplay `Y = 0` at heightmap `0.0`! Set `terrain.transform.position.y = -baseRefY` (or map gameplay `Y = 0` to `baseRefY = 8..12 m` inside `terrainHeightRange = 24..36 m`) so rivers, canals, moats, and lower terraces carve smoothly below gameplay datum.
2. **Multi-Tier Mask Sampling:** When `terrain-mask.json` was warped on the flat `Y = 0` plane, project each terrain vertex `(wx, wy, wz)` back along the camera ray before sampling the mask:
   ```csharp
   float x0 = wx - shiftXPerMeter * dy;
   float z0 = wz - shiftZPerMeter * dy;
   ```
   (Using signed `reliefShiftXZPerMeter` from `camera-calibration.json`, while keeping ALL catalog buildings/walls/stairs in True 3D `"coordinateSpace": "world3d"`!)
3. **Anti-Z-Fighting Pad Drop:** Flatten building/plaza pads to `targetY = (baseRefY + ent.yOffset) - 0.03f` with feathered `SmoothStepEdge(0f, 2.2f, signedDistBox)` so stone paving never Z-fights with terrain triangles and building skirts (`-0.35..-0.50 m`) bury cleanly.

## 4. Defeating Cliff Stretching & Macro Tiling

- **Cliff Rule (`slope > 40°`):** Never expose tall bare vertical Unity Terrain cliffs! Dress artificial elevation drops with **Quay / Retaining Wall Meshes**, and dress natural terraced cliffs with **Modular Cliff Rock Meshes** placed along the ridge (leaving clear `>= 5.0 m` openings at staircases and paths!).
- **Anti-Tiling on Wide Maps (`>= 128 m`):**
  - **URP Mobile:** Avoid repetitive high-contrast spots in `512²` tile textures (run `--tile-preview` 2×2 check in `image_to_pbr.py`!), stagger `tileSize` slightly across layers (`5.5 m / 4.7 m / 6.3 m / 4.1 m` — mutually non-integer ratios!), and modulate splat weights gently with low-frequency world Perlin noise (`freq ~ 0.03–0.05`) so Layer 0/2/3 organic mottling hides tile repetition naturally.
  - **BIRP:** Use `Custom/TerrainMacroNoise` (or URP-ported `TerrainMacroNoise.shader` when migrating BIRP→URP) on PC/high-tier targets.

## 5. Multi-Region Stitching (`u3d-world-expansion`)

- When two adjacent regions share an edge (`East/West` or `North/South`), copy the exact shared border heightmap row/column (`heights[z, res-1] == neighbor.heights[z, 0]`) and alphamap border, then bind `terrain.SetNeighbors(left, top, right, bottom)` + `terrain.Flush()` so LOD cracks never open across region seams.

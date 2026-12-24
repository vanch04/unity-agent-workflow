# 3D Spatial Calibration, Ground-Plane Rectification, Placement Catalog & Unity Terrain Guide (v2)

## 1. Why Mathematical Ground-Plane Rectification Beats AI-Generated Top-Down Plans

Asking a diffusion/image-generation model to redraw a 3/4 oblique scene as a 90° top-down view introduces a two-step **Telephone Game** (`Oblique Ref → Semantic AI Top-Down (hallucinated distances, 3–6 m shifts, skewed angles, invented back roads) → Unity Catalog`). Image generators do not solve projective geometry.

Instead, solve the **exact ground-plane projection directly from `reference.png`** using `<kit>/scripts/python/rectify_ground_plane.py`:

### Mode A — Orthographic / Isometric (`ortho_3pt` or `ortho_camera`)
When parallel architectural edges stay parallel (e.g., isometric games, diorama renders), pick **3 ground corners** `(O, X_end, Z_end)` of a rectangular courtyard/floor + known `(spanXMeters, spanZMeters)` calibrated against a `1.70 m` human figure:

```text
vx = (uv_X - uv_O) / spanX      vz = (uv_Z - uv_O) / spanZ
pixelsPerMeter = hypot(vx.u, vz.u)
azimuthRad     = atan2(vz.u, vx.u)
elevationRad   = asin((vx.v * sin(az) - vz.v * cos(az)) / pixelsPerMeter)
orthoSize      = imageHeight / (2 * pixelsPerMeter)
```

Verify on the 4th rectangle corner (`reprojectionErrorPx < 4 px` confirms Orthographic; larger error indicates Perspective → use Mode B).

### Mode B — Perspective (`perspective_4pt`)
When parallel lines converge to vanishing points (photos, 2-point/3-point concept art), pick **4 coplanar ground corners** (`imageQuadUV`) matching a real-world metric rectangle (`worldQuadXZ`). `<kit>/scripts/python/rectify_ground_plane.py` solves the exact `3×3` Projective Homography `H` (`world (X, Z, 1) ↔ image (u, v, 1)`) via pure-Python 8-DOF Gaussian elimination and warps `Y = 0` directly onto a metric `1 m / 5 m` grid.

---

## 2. The Relief Displacement Rule (`Y = 0` Ground Contact ONLY!)

In a rectified ground-plane orthophoto, **anything touching `Y = 0` has zero positional error (`0 cm`)**, while elevated points (roofs, tree canopies, tower tops) lean diagonally along the camera viewing ray by:

```text
groundShiftMeters = heightMeters * cot(elevationRad)
```

At `elevation = 28.35°`, `cot(28.35°) = 1.85` — so a `6.2 m` tall hall roof appears **`11.5 m`** behind its true foundation on the rectified ground map!

- **ALWAYS pick `(X, Z)` coordinates at `Y = 0`:** plinth bottom corners, stair bottom edges, wall-meets-ground lines, doorway thresholds, tree trunk bases, boulder contact seams, villager feet.
- **Measure height `H` separately** along a vertical pixel pair (`heightBaseUV` at `Y = 0` → `heightTopUV` straight vertically above it): `H = (v_base - v_top) / (pixelsPerMeter * cos(elevationRad))`.
- Always inspect **`anchor-check.png`** (red dots & height arrows drawn directly over `reference.png`) before trusting projected metric coordinates!

---

## 3. Manhattan Architectural Grid (`0° / 90°` Prior) & `placement-catalog.json` v2 Schema

Align Unity `+X` (East) and `+Z` (North) strictly with the primary courtyard/street axes. Snap rectilinear buildings and walls to exact `0° / 90° / 180° / -90°` unless rectified ground seams prove a genuine angle (`> 5°`).

Store ONE single source of truth at **`Assets/Data/Layout/placement-catalog.json`** (including symbolic `relation` notes and auto-synced `cameraPresets`!):

```json
{
  "levelName": "Courtyard_MobilePilot",
  "worldWidthMeters": 60.0,
  "terrainSizeMeters": 128.0,
  "camera": {
    "mode": "ortho_camera",
    "azimuthDeg": 46.0,
    "elevationDeg": 28.35,
    "orthoSize": 12.710145,
    "focusX": 2.557, "focusY": 0.0, "focusZ": -0.999
  },
  "cameraPresets": [
    { "id": "Home",    "x":  2.56, "y": 0.0, "z":  -1.00, "yawDeg": 46.0, "pitchDeg": 28.35, "orthoSize": 12.71 },
    { "id": "Paifang", "x":  2.60, "y": 2.4, "z": -12.60, "yawDeg": 38.0, "pitchDeg": 22.00, "orthoSize":  6.20 }
  ],
  "plazas": [
    { "id": "MainPlaza", "xMin": -11.0, "xMax": 11.4, "zMin": -10.2, "zMax": 10.0, "topY": 0.01 }
  ],
  "roads": [
    { "id": "SouthApproach", "ax": -14.0, "az": -24.0, "bx": 4.0, "bz": -16.5, "width": 6.5 }
  ],
  "buildings": [
    {
      "id": "Hero_Paifang", "prefab": "PF_Hero_Paifang_Mobile",
      "relation": "FLUSH_EDGE(MainPlaza, South) | MANHATTAN_0",
      "x": 2.6, "z": -12.4, "pivotOffsetZ": 0.0,
      "width": 10.4, "depth": 3.6, "height": 7.6,
      "yawDeg": 0.0, "frontSignZ": -1.0,
      "scaleX": 1.0, "scaleY": 1.0, "scaleZ": 1.0,
      "snapToTerrain": false, "padMargin": 2.2
    }
  ],
  "walls": [
    { "id": "Wall_EastFront", "prefab": "PF_Mod_GardenWall_Mobile", "relation": "COLINEAR_WITH(Hero_MainHall.FrontWall)", "ax": 6.5, "az": 13.0, "bx": 18.0, "bz": 13.0 }
  ],
  "trees": [], "shrubs": [], "boulders": [], "villagers": []
}
```

- **Optional Blind-Spot Outpainting:** Only if the player can explore *outside* the reference frustum (dark border triangles on `rectified-ground.png`), feed `rectified-ground.png` into Template 5 as a locked core to conceptualize the surrounding margins — never let AI modify visible core coordinates!

---

## 4. Ref-Matched 4-Layer Mobile Unity Terrain Rules

1. **Strict `<= 4 TerrainLayer` Cap (1-Pass Mobile Android Splatting):**
   - `Layer 0 (Base)`: Dominant biome turf (`AutumnMeadow`).
   - `Layer 1 (Primary Path)`: Compacted dirt roads & workshop yards observed directly on `rectified-ground.png`.
   - `Layer 2 (Transition / Shoulder)`: Gravel/grit softening road & plaza borders.
   - `Layer 3 (Accent / Moisture)`: Dark damp mossy soil/humus along wall bases, boulder beds, and dense tree canopies.
2. **Texture Fidelity:** Match albedo hues and low matte smoothness (`0.05–0.15`) directly from `reference.png`; bake `512²` ASTC `6×6`/`5×5`, `isReadable = false`, Mipmaps ON, `drawInstanced = true`.
3. **Strict Order — Sculpt FIRST, Paint SECOND:**
   - **Step A (Sculpt):** Flatten every `plaza` and `building` pad from `placement-catalog.json` (`padMargin = 1.5–2.5 m` feathered via GLSL-style `SmoothStepEdge(e0, e1, d)` — NEVER Unity `Mathf.SmoothStep(from, to, t)`!). Grade road corridors slightly (`-0.07..-0.08 m`); sculpt outer perimeter hills gently outside the courtyard.
   - **Step B (Paint):** Paint `Layer 1` along `roads[]` with multi-octave edge noise, `Layer 2` on road shoulders, and `Layer 3` along `walls[]`, plaza edges, and `trees[]`; normalize all 4 weights so `sum == 1.0`.

---

## 5. Closed-Loop Direct-Overlay Graybox Verification Gate (Mandatory Before Final Prefabs)

Side-by-side comparison hides `2–5 m` layout drift. Always run `<kit>/scripts/python/overlay_compare.py`:

| View in `layout-overlay-gate.png` | Pass Criteria Before Swapping to Final Prefabs |
| :--- | :--- |
| **Direct 50/50 + Cyan Edge Overlay (`graybox-overlay.png`)** | Every Graybox ground base (`Y = 0`), facade width, wall line, and roof top aligns tightly onto its real `reference.png` building silhouette (no `> 0.5–1.0 m` drift or wrong roof angle) |
| **Rectified Ground (`Y = 0`) vs. Unity `TopDown90`** | Plaza boundaries, straight `0°/90°` walls, road paths, and tree trunk positions match `rectified-ground.png` cleanly |

Iterate on `placement-catalog.json` (seconds per loop, zero asset rework!) until the Direct-Overlay Gate passes cleanly — only then switch the builder to Final Prefab Mode.

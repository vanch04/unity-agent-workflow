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

## 2. The Multi-Tier Relief Displacement Rule (Per-Tier `groundY`, NEVER Single-Plane `Y = 0` on Terraced Maps!)

In a rectified ground-plane orthophoto, **only points on the reference datum (`Y = 0`) have zero positional error (`0 cm`)**. Any elevated roof of height `H` **OR any lower/upper terrain terrace at elevation `Δy != 0`** shifts diagonally along the camera viewing ray by:

```text
shiftX_per_m =  cot(elevationRad) * sin(azimuthRad)
shiftZ_per_m = -cot(elevationRad) * cos(azimuthRad)
naiveY0_X = trueWorldX - Δy * shiftX_per_m
naiveY0_Z = trueWorldZ - Δy * shiftZ_per_m
```

At `azimuth = 45°`, `elevation = 30.65°` (`cot = 1.6875`), `shiftX = +1.1932 m/m` and `shiftZ = -1.1932 m/m`:
- A `6.2 m` tall hall roof appears **`10.5 m`** behind its true foundation on the `Y = 0` plane.
- A lower forecourt terrace dropped by **`Δy = -3.4 m`** appears shifted **`+4.06 m` in `+X`** and **`-4.06 m` in `-Z`** if you naively de-project it at `wy = 0.0`!

### Mandatory 3-Source Elevation Tier Triangulation (Before Picking Anchors)
Whenever a map has stairs, retaining cliffs, or canals, build an `elevationTiers` table in `ground-anchors.json` by cross-checking **3 independent measurements**:
1. **Stair Step Count:** `Δy_steps ≈ N_steps × 0.17 m` (`0.18–0.20 m` for monumental stone steps).
2. **Vertical Cliff / Quay Wall Pixels:** Pick `cliffBaseUV` and `cliffTopUV` vertically aligned on the cliff face → `Δy_cliff = (v_base - v_top) / (ppm · cos φ)`.
3. **Architectural Axis Continuity Lock:** If a straight ceremonial axis (`Gate → Arch → CrossPlaza → GrandHall`) splits sideways by `ΔX_split` across a staircase on the `Y = 0` plane, the elevation drop that restores axial colinearity is `Δy_axis = -ΔX_split / shiftX_per_m`. Cross-check `Δy_axis` against `Δy_steps` and `Δy_cliff` to lock the true tier `groundY`!

```json
{
  "elevationTiers": {
    "MainCourtyard": { "groundY": 0.0, "evidence": "Reference datum (CrossPlaza)" },
    "LowerSect": {
      "groundY": -3.4,
      "stepCount": 19,
      "cliffBaseUV": [842, 434],
      "cliffTopUV": [842, 422],
      "axisSplitMeters": 4.06,
      "splitAxis": "x",
      "evidence": "19 steps + 12px cliff (3.36m) + MainSectAxis lock (3.40m)"
    }
  },
  "anchors": [
    { "id": "SectGate_SW", "kind": "point", "tierId": "LowerSect", "uv": [702, 487] }
  ]
}
```

- **True-3D Catalog Invariant (`"coordinateSpace": "world3d"`):** `rectify_ground_plane.py` de-projects every anchor onto its **own `groundY`** (`proj.uv_to_world(u, v, groundY)`). `placement-catalog.json` MUST store **True 3D World `(x, z, yOffset)`** directly — NEVER store distorted `Y = 0` coordinates `(x0, z0)` and hack a `ToWorldCompensated` offset inside the C# builder!
- **ALWAYS pick at ground contact of each point's own tier** (plinth bottoms, stair feet, wall bases, tree trunks), NEVER roofs. Measure building height `H` separately via `heightBaseUV → heightTopUV` and visually inspect **`anchor-check.png`** (non-zero tiers display cyan `Y=±X` tags).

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

## 5. Closed-Loop Tri-View Direct-Overlay Gate (Breaking Single-View Isometric Ray Ambiguity)

**WARNING — Single-View Ray Ambiguity:** On terraced maps, ANY 3D position `(wx + δy·sx, wy + δy, wz + δy·sz)` sliding along the isometric viewing ray projects to the **EXACT SAME 2D pixel `(u, v)`** in `OverviewIso`! Therefore, passing `overlay_compare.py` from ONE isometric camera alone **DOES NOT prove `(X, Y, Z)` is correct in 3D** — an underestimated `Δy` will silently split axes and tear perimeter walls apart in Top-Down and Play Mode while looking 100% aligned in the reference overlay!

Always verify **all 3 independent views** before `HC-1`:

| View in `layout-overlay-gate.png` | Pass Criteria Before Swapping to Final Prefabs |
| :--- | :--- |
| **1. Direct 50/50 + Cyan Edge Overlay (`OverviewIso` + 2× Micro)** | Every Graybox ground base, facade width, wall line, and roof top aligns tightly onto its real `reference.png` silhouette (`<= 2 px` error) |
| **2. True-3D `TopDown90` (`spatial-audit-after.png` + Unity `TopDown90`)** | Zero split ceremonial axes across stairs, unbroken straight perimeter walls across cliffs, symmetric enclosures, `0` solver errors |
| **3. Rotated / Close-Up Elevation-Junction View** | Looking across the stair/cliff transition from a rotated oblique angle (not the ref ray!) proves stairs meet both upper and lower paths cleanly with zero lateral jump or wall step-jog |

Iterate on `elevationTiers` + `placement-catalog.json` (seconds per loop, zero asset rework!) until all 3 views pass cleanly — only then switch the builder to Final Prefab Mode.

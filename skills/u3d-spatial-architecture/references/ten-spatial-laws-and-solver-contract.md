# The 10 Spatial Architecture Laws & `spatial_layout_solver.py` Contract

## 1. Archetype Spatial Templates (Quick Design Reference)

Use these structural patterns when interpreting blurry references or formalizing `spatial-constraints.json`:

| Environment Archetype | Primary Axis & Symmetry | Circulation & Thresholds | Typical Setbacks & Ratios |
| --- | --- | --- | --- |
| **Classical Sect / Temple Compound** (e.g., Thúy Yên Môn, Thiếu Lâm, Võ Đang) | Strong central ceremonial axis (`Gate -> Forecourt -> CrossPlaza -> Grand Hall`); bilateral `MIRROR_PAIR` for flanking Wing Halls, Pavilions, Lotus Ponds, Stone Avenues | Multi-tier stepped terraces; grand axial stone stairs aligned to center axis; flanking side stairs symmetric left/right | Grand Hall `H = 8–11 m`, Wings `5.5–7 m`, Pavilions `4.5–5.5 m`; Plaza walkways `>= 4.0 m`; Entry buffer `>= 3.0 m` |
| **Walled Courtyard Village / Town** (e.g., Ba Lăng Huyện, Autumn Courtyard) | Dominant Manhattan `0°/90°` street & courtyard grid; local symmetry per compound (`GateHall + Twin Watchtowers + Courtyard Wings`), organic street rhythm outside | Main avenue `5–8 m` wide, side alleys `2.5–3.5 m`, perimeter wall openings strictly centered on outgoing dirt roads | Low garden walls `1.3–1.8 m` (never block isometric sightlines); compound walls `2.8–3.4 m`; residential setbacks `>= 1.8 m` |
| **Canal Harbor / Waterfront Pier** | Quay walls strictly orthogonal (`0°/90°`) with closed 90° corners; timber/stone bridges spanning perpendicularly across slip mouths | Bank-to-bank bridge overlap `>= 0.8 m` each side; quay cap `2.0–2.8 m` above water; boats moored parallel to pier lip | Quay wall thickness `1.5–2.2 m`; pier apron clearance `>= 3.0 m` behind dock edge |
| **Natural Mountain / Peach Grove / Waterfall** | **No bilateral symmetry** — S-curve winding dirt trails & streams; stepped cliff ridges contour naturally around terraced clearings | Stone stairs carve narrow `3.5–5.0 m` passes through rock ridges; arched footbridges cross stream narrows | Trees/rocks grouped in odd clusters (`3 / 5`, `Big–Medium–Small`); `>= 2.0 m` trail clearance; seam-blending shrubs/rocks at wall bases |

## 2. Human-Scale Ergonomic Table (`1.70 m` Character Anchor)

| Architectural Element | Minimum Walkable / Readable | Recommended Hero Scale |
| --- | --- | --- |
| Pedestrian doorway / gate opening | `2.0 m` wide × `2.6 m` high | `3.2–4.8 m` wide × `3.6–5.0 m` high |
| Secondary alley / side stone branch | `1.8 m` wide | `3.0–4.5 m` wide |
| Main plaza walkway / sect avenue | `4.0 m` wide | `6.0–10.0 m` wide |
| Entry buffer in front of `-Z` facade | `2.0 m` clear depth | `3.0–5.0 m` clear depth |
| Staircase rise/run slope | `rise / run <= 0.65` (`<= 33°`) | `0.35–0.50` (`19°–27°`, crisp treads) |
| Foreground isometric wall height | `<= 1.8 m` (village) / `<= 2.6 m` (sect) | Never occlude doorway behind at `30°–36°` pitch |

## 3. `spatial-constraints.json` Schema (`spatial_layout_solver.py`)

```json
{
  "maxDriftMeters": 2.2,
  "canonicalFrontAxis": "-Z",
  "primaryAxes": [
    { "id": "MainSectAxis", "axis": "x", "value": 8.7 },
    { "id": "CrossPlazaZ", "axis": "z", "value": 8.7 }
  ],
  "constraints": [
    { "type": "AXIS_ALIGN", "axisId": "MainSectAxis", "targets": ["CrossPlaza", "CentralPool", "Causeway_NE", "Causeway_SW", "GrandHall_NE", "LowerHall_SW", "GoldArch_SW", "LowerPlaza_SW", "SectGate_SW", "Stair_Cross_SW"] },
    { "type": "MIRROR_PAIR", "axis": "x", "axisValue": 8.7, "leftId": "WingHall_NW", "rightId": "WingHall_SE", "syncSize": true, "syncCrossCoord": true },
    { "type": "EQUAL_MARGIN_FLANK", "axis": "x", "centerId": "CrossPlaza", "leftId": "CrossBranch_W", "rightId": "CrossBranch_S", "gap": 3.5 },
    { "type": "COLINEAR_EDGE", "anchorId": "CrossPlaza", "anchorEdge": "maxZ", "targetId": "Causeway_NE", "targetEdge": "minZ", "gap": 0.0 },
    { "type": "FLUSH_STAIR", "stairId": "Stair_Cross_SW", "anchorId": "CrossPlaza", "anchorEdge": "minZ", "alignAxis": "x", "maxWidthFromId": "Causeway_SW" },
    { "type": "WALL_OPENING_SYMMETRY", "axis": "z", "gateId": "SectGate_SW", "leftWallId": "SectWall_SW_L", "rightWallId": "SectWall_SW_R", "jambOverlap": 0.3 },
    { "type": "WALL_CLOSE_CORNER", "wallA": "SectWall_SW_L", "endA": "a", "wallB": "SectWall_NW", "endB": "a" },
    { "type": "BRIDGE_SPAN", "bridgeId": "CanalBridge", "wallA": "CanalWall_SlipN", "wallB": "CanalWall_SlipS", "overlap": 1.0 }
  ],
  "hierarchyTiers": [
    { "label": "Hero", "ids": ["GrandHall_NE"] },
    { "label": "Secondary", "ids": ["WingHall_NW", "WingHall_SE", "NorthHall_NW", "UpperHall_N"] },
    { "label": "Tertiary", "ids": ["Pavilion_W", "Pavilion_S", "LowerHall_SW"] }
  ],
  "allowedWallGaps": [
    { "wallA": "SectWall_SW_L", "wallB": "SectWall_SW_R", "reason": "SectGate_SW entrance opening" }
  ]
}
```

## 4. Automated Audit Checks (`--audit`)

Every run of `spatial_layout_solver.py` checks and reports:
1. **`DRIFT_EXCEEDED`:** Any solved object moved farther than `maxDriftMeters` from its measured reference anchor (protects against rule hallucination).
2. **`OVERLAP_BUILDING`:** Two same-tier buildings overlap in XZ by `> 0.25 m`.
3. **`OVERLAP_BUILDING_POND`:** Any building overlaps a pond footprint by `> 0.20 m`.
4. **`ENTRY_BLOCKED`:** Any building's `2.2 m` front doorway clearance zone (along its canonical front axis) collides with a wall, pond, or another building.
5. **`WALL_DANGLING_GAP`:** Two wall endpoints sit `0.15–2.2 m` apart without being listed in `allowedWallGaps` or bridged by a gate.
6. **`HIERARCHY_VIOLATION`:** A lower-tier building exceeds a higher-tier hero building's height.
7. **`ISOMETRIC_OCCLUSION` (Warning):** When `--calib` is supplied, flags any taller foreground building whose screen silhouette covers a rear building's entry doorway.

## 5. Common-Sense Architectural Plausibility Audits (Built-In Auto-Detectors)

Beyond mechanical collision checks, `spatial_layout_solver.py` enforces human-architect sanity checks automatically — even if the agent forgot to question distorted raw measurements:

8. **`SUSPECT_SPLIT_AXIS` (ERROR):** Flags any two declared parallel `primaryAxes` offset by `0.8–8.0 m` (smaller than a hall width) without an explicit `"intentionalAxisShiftReason"`. Automatically calculates `impliedDeltaY = -offset / reliefShiftPerMeter` from `--calib` to expose uncompensated multi-tier elevation parallax immediately (and draws a bold RED split callout on `spatial-audit.png`).
9. **`SUSPECT_TIER_AXIS_SHIFT` (Warning):** Even when `primaryAxes` are not split, flags any lower/upper-tier gate or archway laterally offset `1.0–7.5 m` from a same-facing hero hall or main cross-plaza on another elevation tier.
10. **`WALL_STEP_JOG` (ERROR):** Flags any continuous same-orientation perimeter wall that jumps sideways `0.45–6.0 m` across an elevation step (`abs(y1 - y2) >= 0.8 m`).
11. **`CATALOG_MIXES_SCREEN_RELIEF` (ERROR):** Flags legacy catalogs storing `reliefShiftPerMeter` (screen-projected `x0, z0`) while joining different-tier walls at identical XZ — which would rip the wall apart at runtime in Unity 3D! Enforce `"coordinateSpace": "world3d"` instead.
12. **`ENCLOSURE_ASYMMETRY` (Warning):** Checks every `WALL_OPENING_SYMMETRY` gate to verify left vs. right flanking wall lengths are balanced (`<= max(2.5 m, 18%)`) unless marked `"allowAsymmetricEnclosure": true`.
13. **`STAIR_SLOPE_IMPLAUSIBLE` (Warning):** Flags any stair whose `rise / length` falls outside plausible physical architectural slope (`0.16–0.78`, roughly `9°–38°`).
14. **`HERO_GATE_AVENUE_CHOKED` (ERROR, `L-LAY-05`):** Verifies a wide ceremonial front avenue (`>= 4.5 m`, configurable via `heroGateClearanceMeters`) in front of `Paifang`/`Gate`/`Arch` so foreground shops never choke the gate entrance.
15. **`BUILDING_TOO_CLOSE` (Warning, `L-LAY-05/06`):** Flags separate non-attached buildings closer than `minBuildingGapMeters` (default `1.2 m`; recommend `1.8–2.5 m` in playable 3D villages to prevent roof-eave collisions and leave walking alleys; opt out intentionally joined wings via `allowedAttachedPairs`).
16. **`ROAD_NETWORK_DISCONNECTED`, `DOOR_DISCONNECTED_FROM_ROAD` & `BUILDING_ON_ROAD` (ERROR, `L-LAY-06`):** Whenever `roads[]` polylines are declared, verifies ONE connected village road+plaza graph, ensures EVERY building doorway connects within `maxRoadAccessMeters` (default `3.5 m`) of a road/plaza (zero stranded houses!), and blocks buildings from intruding into road carriageways (`width * 0.32`).
17. **`DOOR_FACING_PERIMETER_WALL` (ERROR) & `BUILDING_BACK_TO_MAIN_ROAD` (WARN, `L-LAY-10`):** Enforces classical urban planning frontage: buildings MUST face the primary street, opposite shop row, or grand gate/plaza — NEVER turn their backs to the main street while staring at a perimeter wall or inventing a fake back-alley behind them! (Opt out rare intentional fortress facades via `frontageExemptIds`.)

### Mandatory 6-Question Pre-`HC-1` Human Sanity Checklist
Never ship `spatial-audit.png` on `passed: true` alone — visually inspect the pure 90° blueprint and verify:
1. **Unbroken Processional Axis:** Does `Gate → Forecourt → Stairs → Plaza → Hero Hall` run straight, or is there a suspicious `1–6 m` lateral jog right at an elevation change?
2. **Seamless Tier Junctions:** Do perimeter walls and stair corridors continue straight across cliffs/retaining walls without stepping sideways?
3. **Balanced Enclosure:** Is each gate centered relative to its flanking walls and aligned with the upper courtyard width?
4. **Evidence-Backed `Δy`:** Is every tier's elevation drop verified by stair steps, vertical cliff pixels, and axis continuity (not guessed)?
5. **1.70 m Walk-Through Feel:** Would a real architect build this floor plan for a `1.70 m` human walking from entry to summit?
6. **Urban Frontage & Mutual Facing (`L-LAY-10`):** Do opposite house rows face each other across the main street, do foreground rows face the grand gate/Paifang/plaza, and do perimeter-edge houses turn their backs to the outer boundary wall instead of spawning fake back-alley roads?

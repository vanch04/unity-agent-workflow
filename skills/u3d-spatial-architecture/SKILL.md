---
name: u3d-spatial-architecture
description: "Specialized Stage 1 Gate 2.5 skill (called by u3d-level-layout): apply the 10 classical architectural & game level-design laws (axial symmetry, bilateral mirroring, modular rhythm, massing hierarchy, 1.70 m circulation, flush junctions, organic contrast, isometric sightlines) via spatial_layout_solver.py."
---

# Spatial Architecture & Constraint-Solved Level Reasoning (Gate 2.5)

Bridge raw pixel-measured anchors (`anchors-metric.json`) and clean, believable close-up 3D architecture inside [u3d-level-layout](../u3d-level-layout/SKILL.md) (after `rectify_ground_plane.py`, before Dual-Scale Graybox Gate).

Read [the 10 spatial laws & solver contract](references/ten-spatial-laws-and-solver-contract.md) for full JSON constraint schemas, ergonomic tables, and site archetype templates.

## Core Principles

- **Observe First, Question Absurdities Second, Regularize Third:** Never blindly accept raw pixel anchors as ground truth when they violate basic architectural common sense! If a ceremonial gate/forecourt measures `1–8 m` off-axis from the main hall right across a staircase, **suspect uncompensated elevation parallax FIRST** (`Δy_implied = -ΔX / (cot φ · sin az)`) — NEVER "legalize" the shift by declaring two split parallel axes!
- **True-3D Coordinates Only:** `placement-catalog.json` MUST store True 3D World `(x, z, yOffset)` (`"coordinateSpace": "world3d"`) after per-tier de-projection in `rectify_ground_plane.py`, so the solver and Unity inspect the **exact same 3D layout**.
- **Architectural Order vs. Organic Flow:** Enforce mathematical symmetry, colinearity, and flush junctions on built structures (palaces, plazas, walls, bridges, lanterns). Keep terrain, cliffs, and groves organic (`Rule of 3 / Big–Medium–Small` clustering). Tag any occluded inference `"inferredByRule"` in `spatial-constraints.json`.

## The 10 Spatial Laws (Checklist)

1. **Primary Axis & Bilateral Symmetry:** Lock ceremonial sequences onto one axis (`AXIS_ALIGN`) and mirror flanking wings/ponds/paths (`MIRROR_PAIR`).
2. **Modular Rhythm & Equal Margins:** Space repeating props evenly (`d = L / N`), equalize flanking margins (`EQUAL_MARGIN_FLANK`), and close 90° wall corners (`WALL_CLOSE_CORNER`).
3. **Massing Hierarchy:** Hero Main Hall (`100%`) > Secondary Wings (`65%–75%`) > Side Pavilions (`50%–60%`) > Perimeter Walls (`25%–35%`).
4. **Human Scale (`1.70 m`) & Entry Buffers:** Primary doors/stairs `2.4–4.5 m`, alleys `>= 1.8 m`, unobstructed **`>= 2.2 m` front entry clearance**.
5. **Connected Road-First Circulation, Frontage & 2D→3D Decompression (`L-LAY-06`):** Author a connected Vector Road Graph (`roads[]`: Main Avenues `5.5–7.5 m`, Secondary Streets `3.8–5.0 m`, Frontage Feeders `2.2–3.2 m`) linking EVERY building door, plaza, wall gate, and dock (never rely solely on canopy-broken raster masks!). Decompress cramped 2D isometric clusters (`>= 2.2–3.5 m` detached building gaps clear of eaves; `>= 1.2–2.0 m` road setback). Enforce `0.00 m` flush stairs (`FLUSH_STAIR`) and bridge bank overlap `>= 0.8 m` (`BRIDGE_SPAN`).
6. **Terracing & Retaining Logic:** Flat stone quays in built tiers, mossy rock cliffs in natural tiers (opening strictly at stairs, never clipping ponds/paths).
7. **Enclosure & Sightline Vista:** Frame courtyards with clear edges, punctuate gates/archways, keep primary axial vistas unobstructed.
8. **Organic Contrast & Seam Blending:** Group natural trees/rocks in odd clusters (`3 / 5`), soften wall/cliff bases without robotic grids.
9. **Isometric Foreground Readability:** Keep camera-side walls/foliage lower/sparser so doors and stairs behind remain visible at `28°–36°`.
10. **Functional Storytelling:** Align props to real-world use (symmetric guardian lions, lanterns at turns/stairs, moored boats parallel to quays).

## Mandatory 4-Step Gate 2.5 Workflow (`spatial_layout_solver.py`)

1. **Analyze (`--analyze --calib <calib>`):** Run `python -B <kit>/scripts/python/spatial_layout_solver.py --catalog <raw-catalog.json> --calib <calib.json> --analyze` to detect near-axes, mirror pairs, AND `suspectSplitAxes` (with automatic `impliedDeltaY` elevation-parallax hints!).
2. **Author `<level>-spatial-constraints.json`:** Declare `primaryAxes`, `constraints`, `hierarchyTiers`, and `maxDriftMeters` (`<= 2.2 m`). Never declare two parallel axes `0.8–8.0 m` apart unless genuinely intentional (requires explicit `intentionalAxisShiftReason`).
3. **Solve & Common-Sense Plausibility Audit:** Run `spatial_layout_solver.py --catalog <raw> --constraints <constraints> --calib <calib> --out-catalog <catalog> --out-report <report.json> --out-audit-png <spatial-audit.png>` — confirm **`passed: true`, `0` errors** (including zero `SUSPECT_SPLIT_AXIS`, `WALL_STEP_JOG`, `CATALOG_MIXES_SCREEN_RELIEF`, `HERO_GATE_AVENUE_CHOKED` (`>= 4.5 m`), `ROAD_NETWORK_DISCONNECTED`, `DOOR_DISCONNECTED_FROM_ROAD`, `BUILDING_ON_ROAD`, and resolved `BUILDING_TOO_CLOSE` (`>= 1.2–2.2 m` eave clearance, `L-LAY-05/06`), `ENCLOSURE_ASYMMETRY`, `STAIR_SLOPE_IMPLAUSIBLE` warnings).
4. **Pre-`HC-1` Human Common-Sense Review (Mandatory):** Inspect `spatial-audit.png` (pure 90° plan without ref overlay) and explicitly verify **5 common-sense questions** before `HC-1`: (1) Is the main procession unbroken across terraces? (2) Do stairs & perimeter walls stay colinear across elevation steps? (3) Are walled enclosures symmetric around central gates? (4) Is every tier's `Δy` backed by stair/cliff/axis evidence? (5) Does a `1.70 m` human walk naturally from gate to hero hall? Then confirm on Tri-View Graybox Overlay Gate.

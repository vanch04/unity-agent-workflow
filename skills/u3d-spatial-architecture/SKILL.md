---
name: u3d-spatial-architecture
description: "Specialized Stage 1 Gate 2.5 skill (called by u3d-level-layout): apply the 10 classical architectural & game level-design laws (axial symmetry, bilateral mirroring, modular rhythm, massing hierarchy, 1.70 m circulation, urban frontage & mutual facing, flush junctions, organic contrast, isometric sightlines) via spatial_layout_solver.py."
---

# Spatial Architecture & Constraint-Solved Level Reasoning (Gate 2.5)

Bridge raw pixel-measured anchors (`anchors-metric.json`) and believable close-up 3D architecture inside [u3d-level-layout](../u3d-level-layout/SKILL.md) (after `rectify_ground_plane.py`, before Dual-Scale Graybox Gate).

Read [the 10 spatial laws & solver contract](references/ten-spatial-laws-and-solver-contract.md) and [layout-spatial-lessons.md](../../lessons/layout-spatial-lessons.md) (`L-LAY-01..10`) for JSON schemas, ergonomic tables, and site archetypes.

## Core Principles

- **Observe First, Question Absurdities Second, Regularize Third:** Never blindly trust raw pixel picks that violate architectural common sense! If a ceremonial gate measures `1–8 m` off-axis across a stair, suspect uncompensated elevation parallax (`Δy_implied = -ΔX / (cot φ · sin az)`) — never "legalize" it as two split axes.
- **True-3D Coordinates Only:** `placement-catalog.json` MUST store True-3D World `(x, z, yOffset)` (`"coordinateSpace": "world3d"`) after per-tier de-projection in `rectify_ground_plane.py`.
- **Architectural Order vs. Organic Flow:** Enforce symmetry, colinearity, urban frontage, and flush junctions on built architecture; keep terrain, trails, and groves organic (`Big–Medium–Small`). Tag occluded inferences `"inferredByRule"` in `spatial-constraints.json`.

## The 10 Spatial Laws (Checklist)

1. **Primary Axis & Bilateral Symmetry:** Lock ceremonial sequences (`AXIS_ALIGN`) and mirror flanking wings/ponds/paths (`MIRROR_PAIR`).
2. **Modular Rhythm & Equal Margins:** Space repeating props evenly (`d = L / N`), equalize margins (`EQUAL_MARGIN_FLANK`), close 90° corners (`WALL_CLOSE_CORNER`).
3. **Massing Hierarchy:** Hero Main Hall (`100%`) > Secondary Wings (`65%–75%`) > Side Pavilions (`50%–60%`) > Perimeter Walls (`25%–35%`).
4. **Human Scale (`1.70 m`) & Entry Buffers:** Doors/stairs `2.4–4.5 m`, alleys `>= 1.8 m`, clear **`>= 2.2 m` front entry clearance**.
5. **Road-First Circulation, Urban Frontage & Mutual-Facing (`L-LAY-06`, `L-LAY-10`):** Author connected `roads[]` matching REAL visible ref paths (`Main 5.5–7.5 m`, `Secondary 3.8–5.0 m`, `Feeder 2.2–3.2 m`) linking every door, plaza, gate, and dock. Enforce **Urban Frontage (`L-LAY-10`)**: (a) **Face Main Streets** (never turn building backs to a primary street/plaza); (b) **Mutual-Facing Rows** (opposite rows across a street face each other); (c) **Gate/Plaza Convergence** (front rows facing a Paifang/Grand Gate orient inward toward the gate); (d) **Perimeter Backing** (houses near outer walls back onto the wall and face inward — **NEVER** invent fake back-alley roads behind backwards houses!). Decompress 2D→3D clusters (`>= 2.2–3.5 m` gaps, `>= 1.2–2.0 m` setback); enforce `FLUSH_STAIR` & `BRIDGE_SPAN` (`>= 0.8 m`).
6. **Terracing & Retaining Logic:** Flat stone quays in built tiers, mossy rock cliffs in natural tiers (opening strictly at stairs).
7. **Enclosure & Sightline Vista:** Frame courtyards with clear edges, punctuate gates/archways, keep axial vistas open.
8. **Organic Contrast & Seam Blending:** Group natural trees/rocks in odd clusters (`3 / 5`), soften wall/cliff bases.
9. **Isometric Foreground Readability:** Keep camera-side walls/foliage lower/sparser so rear doors remain legible at `28°–36°`.
10. **Functional Storytelling:** Align props to real-world use (guardian lions, lanterns at turns/stairs, boats parallel to quays).

## Mandatory 4-Step Gate 2.5 Workflow (`spatial_layout_solver.py`)

1. **Analyze (`--analyze --calib <calib>`):** Detect near-axes, mirror pairs, and `suspectSplitAxes` (`impliedDeltaY` hints).
2. **Author `spatial-constraints.json`:** Declare `primaryAxes`, `constraints`, `hierarchyTiers`, and `maxDriftMeters <= 2.2 m`.
3. **Solve & Plausibility Audit:** Run `spatial_layout_solver.py` — confirm **`passed: true`, `0` errors** (zero `SUSPECT_SPLIT_AXIS`, `WALL_STEP_JOG`, `CATALOG_MIXES_SCREEN_RELIEF`, `HERO_GATE_AVENUE_CHOKED`, `ROAD_NETWORK_DISCONNECTED`, `DOOR_DISCONNECTED_FROM_ROAD`, `BUILDING_ON_ROAD`, **`DOOR_FACING_PERIMETER_WALL`** (`L-LAY-10`), plus resolved `BUILDING_BACK_TO_MAIN_ROAD`, `BUILDING_TOO_CLOSE`, `ENCLOSURE_ASYMMETRY`, `STAIR_SLOPE_IMPLAUSIBLE` warnings).
4. **Pre-`HC-1` 6-Question Human Sanity Review:** Inspect `spatial-audit.png` (90° plan): (1) unbroken main axis across terraces? (2) colinear stairs/walls across steps? (3) symmetric gate enclosures? (4) evidence-backed `Δy`? (5) natural `1.70 m` walk-through? (6) **opposite rows facing each other across streets, front rows facing the grand gate/plaza, backs against perimeter walls (zero fake back-alleys)?**

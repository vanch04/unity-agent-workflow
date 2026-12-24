---
name: u3d-spatial-architecture
description: "Specialized Stage 1 Gate 2.5 skill (called by u3d-level-layout): apply the 10 classical architectural & game level-design laws (axial symmetry, bilateral mirroring, modular rhythm, massing hierarchy, 1.70 m circulation, flush junctions, organic contrast, isometric sightlines) via spatial_layout_solver.py."
---

# Spatial Architecture & Constraint-Solved Level Reasoning (Gate 2.5)

Bridge raw pixel-measured anchors (`anchors-metric.json`) and clean, believable close-up 3D architecture inside [u3d-level-layout](../u3d-level-layout/SKILL.md) (after `rectify_ground_plane.py`, before Dual-Scale Graybox Gate).

Read [the 10 spatial laws & solver contract](references/ten-spatial-laws-and-solver-contract.md) for full JSON constraint schemas, ergonomic tables, and site archetype templates.

## Core Principles

- **Observe First, Regularize Second, Re-Verify Third:** Remove blurry-pixel micro-jitter (`0.5–1.5 m`) within `maxDriftMeters <= 2.2 m` without inventing buildings or breaking the reference silhouette.
- **Architectural Order vs. Organic Flow:** Enforce mathematical symmetry, colinearity, and flush junctions on built structures (palaces, plazas, walls, bridges, lanterns). Keep terrain, cliffs, and groves organic (`Rule of 3 / Big–Medium–Small` clustering). Tag any occluded inference `"inferredByRule"` in `spatial-constraints.json`.

## The 10 Spatial Laws (Checklist)

1. **Primary Axis & Bilateral Symmetry:** Lock ceremonial sequences onto one axis (`AXIS_ALIGN`) and mirror flanking wings/ponds/paths (`MIRROR_PAIR`).
2. **Modular Rhythm & Equal Margins:** Space repeating props evenly (`d = L / N`), equalize flanking margins (`EQUAL_MARGIN_FLANK`), and close 90° wall corners (`WALL_CLOSE_CORNER`).
3. **Massing Hierarchy:** Hero Main Hall (`100%`) > Secondary Wings (`65%–75%`) > Side Pavilions (`50%–60%`) > Perimeter Walls (`25%–35%`).
4. **Human Scale (`1.70 m`) & Entry Buffers:** Primary doors/stairs `2.4–4.5 m`, alleys `>= 1.8 m`, unobstructed **`>= 2.2 m` front entry clearance**.
5. **Connected Circulation & Flush Junctions:** `0.00 m` flush stair/path seams (`FLUSH_STAIR`), `stair.width <= path.width`, bridge abutments overlapping banks `>= 0.8 m` (`BRIDGE_SPAN`).
6. **Terracing & Retaining Logic:** Flat stone quays in built tiers, mossy rock cliffs in natural tiers (opening strictly at stairs, never clipping ponds/paths).
7. **Enclosure & Sightline Vista:** Frame courtyards with clear edges, punctuate gates/archways, keep primary axial vistas unobstructed.
8. **Organic Contrast & Seam Blending:** Group natural trees/rocks in odd clusters (`3 / 5`), soften wall/cliff bases without robotic grids.
9. **Isometric Foreground Readability:** Keep camera-side walls/foliage lower/sparser so doors and stairs behind remain visible at `28°–36°`.
10. **Functional Storytelling:** Align props to real-world use (symmetric guardian lions, lanterns at turns/stairs, moored boats parallel to quays).

## Mandatory 4-Step Gate 2.5 Workflow (`spatial_layout_solver.py`)

1. **Analyze (`--analyze`):** `python -B <kit>/scripts/python/spatial_layout_solver.py --catalog <raw-catalog.json> --analyze` to detect near-axes, mirror pairs, and overlaps.
2. **Author `<level>-spatial-constraints.json`:** Declare `primaryAxes`, `constraints`, `hierarchyTiers`, and `maxDriftMeters` (`<= 2.2 m`).
3. **Solve & Audit:** Run `spatial_layout_solver.py --catalog <raw> --constraints <constraints> --calib <calib> --out-catalog <catalog> --out-report <report.json> --out-audit-png <spatial-audit.png>` — confirm **`passed: true`, `0` errors**.
4. **Re-Verify in Graybox Overlay Gate:** Confirm the solved catalog still hugs `reference.png` on BOTH Macro and Micro 2× Direct-Overlay.

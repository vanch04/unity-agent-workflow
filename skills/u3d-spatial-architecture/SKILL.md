---
name: u3d-spatial-architecture
description: "Specialized Stage 1 Gate 2.5 skill (called by u3d-level-layout): apply the 10 classical architectural & game level-design laws (axial symmetry, bilateral mirroring, modular rhythm, massing hierarchy, 1.70 m circulation, urban frontage & mutual facing, flush junctions, organic contrast, isometric sightlines) via spatial_layout_solver.py."
---

# Spatial Architecture & Constraint-Solved Level Reasoning (Gate 2.5)

Bridge noisy pixel anchors (`anchors-metric.json`) and believable 3D architecture inside [u3d-level-layout](../u3d-level-layout/SKILL.md) before the Graybox Gate.

Read [the 10 spatial laws & solver contract](references/ten-spatial-laws-and-solver-contract.md) for JSON schemas/ergonomics and [layout-spatial-lessons.md](../../lessons/layout-spatial-lessons.md) (`L-LAY-02..11`) when debugging plausibility errors.

## Core Reasoning Principles

- **Observe → Question Absurdities → Regularize:** Do not blindly preserve raw pixel noise that breaks architectural sense. If a ceremonial axis splits `1–8 m` across a terrace step, investigate uncompensated elevation parallax (`Δy`) rather than legalizing split axes.
- **True-3D World Space:** Operate strictly on `"coordinateSpace": "world3d"` catalogs. Apply geometric order to built architecture (symmetry, colinearity, urban frontage, flush junctions) while keeping terrain, trails, and groves organic (`Big–Medium–Small`). Tag inferred occluded placements `"inferredByRule"`.

## The 10 Spatial Laws

1. **Axial & Bilateral Symmetry:** Lock ceremonial sequences (`AXIS_ALIGN`) and mirror flanking wings/ponds/paths (`MIRROR_PAIR`).
2. **Modular Rhythm & Equal Margins:** Space repeating props evenly (`d = L / N`), equalize margins (`EQUAL_MARGIN_FLANK`), close 90° wall corners (`WALL_CLOSE_CORNER`).
3. **Massing Hierarchy:** Hero landmark (`100%`) > Secondary wings (`65%–75%`) > Side pavilions (`50%–60%`) > Perimeter walls (`25%–35%`).
4. **Human Scale (`1.70 m`) & Entry Clearance:** Doors/stairs `2.4–4.5 m`, alleys `>= 1.8 m`, clear `>= 2.2 m` front entry buffers.
5. **Road-First Circulation & Urban Frontage (`L-LAY-06`, `L-LAY-10`):** Connect every door, plaza, gate, and dock via `roads[]` matching real ref paths (Main `5.5–7.5 m`, Secondary `3.8–5.0 m`, Feeder `2.2–3.2 m`). Face main streets, keep opposite rows facing each other across streets, orient gate-front rows inward, and back perimeter houses onto outer walls (never invent fake back-alleys!). Decompress tight 2D→3D clusters (`>= 2.2–3.5 m` gaps, `>= 1.2–2.0 m` setback) and enforce `FLUSH_STAIR` & `BRIDGE_SPAN`.
6. **Terracing & Retaining Logic:** Built tiers use vertical masonry/quays; natural tiers use rock cliffs opening cleanly at stairs.
7. **Enclosure & Sightline Vista:** Frame courtyards cleanly, punctuate gates, keep main vistas unobstructed.
8. **Organic Contrast:** Group trees/rocks in odd clusters (`3 / 5`) to soften masonry edges.
9. **Isometric Foreground Readability:** Keep camera-side walls/foliage lower or sparser so rear doorways read clearly at `28°–36°`.
10. **Functional Storytelling:** Orient props to real-world use (lanterns at turns/stairs, boats parallel to quays).

## 4-Step Gate 2.5 Workflow (`spatial_layout_solver.py`)

1. **Analyze (`--analyze --calib <calib>`):** Surface near-axes, mirror pairs, and `suspectSplitAxes` (`impliedDeltaY`).
2. **Author `spatial-constraints.json`:** Define `primaryAxes`, `constraints`, `hierarchyTiers`, and `maxDriftMeters <= 2.2 m`.
3. **Solve & Audit:** Pass `spatial_layout_solver.py` with `passed: true` and `0` errors (`SUSPECT_SPLIT_AXIS`, `WALL_STEP_JOG`, `CATALOG_MIXES_SCREEN_RELIEF`, `HERO_GATE_AVENUE_CHOKED`, `ROAD_NETWORK_DISCONNECTED`, `DOOR_DISCONNECTED_FROM_ROAD`, `BUILDING_ON_ROAD`, `DOOR_FACING_PERIMETER_WALL`, `BUILDING_WALL_INTERSECTION`).
4. **Human Sanity Check (`spatial-audit.png`):** Confirm unbroken main axis across steps, colinear stairs/walls, symmetric gate enclosures, evidence-backed `Δy`, natural `1.70 m` walk-through, and coherent street-facing frontage.

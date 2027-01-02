# Architectural Style Compendium — Wuxia Jiangnan Village & Timber Market Town

> **Tier 3 Style Playbook** (`skill-router.json -> architecturalStyles.wuxia_jiangnan_town`). Distilled from 214 JX3D references (`wuxia_timber_town` + `wuxia_jiangnan_village` + `wuxia_ruined_ancient`). Read during **Phase 0 (`HC-0`)** and **Stage 2 (`u3d-ref-blueprint` / `u3d-mesh-architecture`)** for Jiangnan manors, canal villages, wooden market streets, inns, courtyard compounds, smithies, and weathered ruins.

---

## 1. Two Sub-Modes (Lock One Primary per District to Avoid Style Drift)

| Sub-Mode | Defining Silhouette | Primary Wall & Roof Palette | Typical Assets |
| :--- | :--- | :--- | :--- |
| **A. Jiangnan Manor & Canal Village (`Giang Nam / Huy Châu`)** | Sweeping curved white-plaster **firewall gables** (`Mã Đầu Tường` / wok-ear & cloud-scroll parapets) rising *above* dark roofs; silver-grey scroll finials; stepped courtyard walls with dark tile coping | Aged warm-white lime plaster (damp mossy base) + charcoal-slate clay barrel tiles + dark walnut timber + pale weathered granite | Winged manors, courtyard gates, stepped walls, moon-window garden dividers, stone arch bridges |
| **B. Rustic Timber Market Town (`Cổ Trấn / Thị Trấn Gỗ`)** | Low-slung 1–2 story dark timber eaves (`Xie Shan` / `Xuan Shan`), protruding wooden upper balconies, glowing amber lattice shopfronts, hanging cloth awnings & red lanterns | Unpainted/aged dark brown timber + grey clay tiles (light mortar ridge lines) + rough river-cobble/brick lower dado | Inns, taverns, market stalls, town gatehouses, wooden watchtowers, blacksmith furnaces, covered corridors |

> **Ruined / Weathered Modifier (`wuxia_ruined_ancient`):** Keep identical footprints and structural bays, then expose broken timber rafters under missing roof patches (`ruined_gap`), step jagged brick/stone wall breaks, and raise weathering (`0.75–0.88`) with heavy moss/vine contact occlusion.

## 2. Proportional Canon & Silhouette Geometry (`1.70 m` Human Reference)

- **Human-Intimate Vertical Split (NOT towering Imperial scale):**
  - **Plinth / Stone Dado (`8%–12%` H):** Low weathered granite or cobble skirt (`0.25–0.55 m`, `-0.40 m` subterranean skirt), `2–4` shallow entrance steps (`0.15 m` riser) instead of monumental grand terraces.
  - **Wall / Shopfront (`42%–48%` H):** `2.6–3.2 m` ground floor clearance; recessed lattice doors & windows (`0.12–0.22 m` reveal depth) with warm lantern glow; upper gallery overhang (`0.35–0.65 m`) on 2-story inns/halls.
  - **Roof & Firewall Gables (`40%–46%` H):** `Xie Shan` (hip-and-gable) for manors/inns/gates, `Xuan Shan` (2-sided overhanging gable) for cottages & side wings, `Shed / Corridor` (`Mái Hiên`) for covered walkways and market stalls.
- **Jiangnan Firewall Gable Rule (`Mã Đầu Tường`):** Model stepped/swept white-plaster gable walls as thick solid masonry (`>= 0.28–0.40 m` thick) capping the end of the tiled roof cleanly (`>= 0.35–0.90 m` proud above the roof slope) with continuous overhanging charcoal tile coping and curled silver-grey stone/plaster ridge crests — NEVER substitute Imperial gilded bronze `Chiwen` here!

## 3. Modular Kit Grammar (Build Reusable Region Pieces, Not One-Off Monoliths)

This style's reference corpus is heavily modular (`wall_fence` + `roof_module` + `gate_arch` + `window_balcony` + `corridor_pavilion`). Author reusable, snapping pieces sharing ONE trim/material atlas per district:

- **Perimeter & Courtyard Walls (`3.0–4.5 m` pitch):** Stone dado (`0.5–0.8 m`) + white plaster or timber/brick panel + dark tiled top coping (`0.35–0.50 m` wide overhang) + corner piers (`0.45×0.45 m`) + stepped end transitions for sloped streets.
- **Gateways & Portals (`2.4–4.2 m` clear span):** Timber double-leaf gatehouse (`Xie Shan` roof + plaque + flanking lanterns) or white-plaster arched moon/square courtyard portal with dark tile hood.
- **Windows & Balconies (Trim/Modular Decals):** Circular `Moon Windows` (`Cửa Tròn`), diamond/ice-crack wood lattice shutters (`Cách Phiến`), and cantilevered wooden railing bays (`1.0–1.05 m` rail height).
- **Roof & Corridor Modules:** Reusable covered walkway bays (`2.8–3.4 m` column spacing, `2.6 m` clear height) and awning lean-tos snapping cleanly against shopfronts.

## 4. Material Palette & Weathering Discipline

- **Lime White Plaster (`Tường Vôi Trắng`):** Never pure `#FFFFFF`! Target warm chalky off-white (`#CFCBC2..#DCD7CC`), heavy rainwater streaks below tile coping, damp dark-olive moss creeping up from `Y = 0..0.6 m` (`weathering 0.65–0.80`, matte smoothness `0.06–0.12`).
- **Dark Charcoal / Grey Clay Tiles (`Ngói Âm Dương`):** Desaturated blue-charcoal or weathered grey clay (matte `0.10–0.22`, subtle silvery edge wear & pale lime-mortar ridge joints — NOT glossy imperial jade/gold!).
- **Dark Aged Timber (`Gỗ Mộc Tối`):** Warm umber/charcoal cedar planks with visible grain Normal & dark cavity AO under eaves and inside carved lattice panels (`smoothness 0.14–0.26`).
- **Warm Lantern Accents:** Soft amber/orange paper-screen window emission (`#FF9C3E` subtle glow) gives immediate liveliness against cool slate roofs and chalky plaster.

## 5. Offline Reference Catalog Lookup (Visual Anchors for Stage 2)

When a local reference catalog (`ref-catalog.json`) is present, pull 2–4 crisp visual anchors BEFORE generating Template 2A/2B turnarounds (never read raw catalog JSON):

```bash
python -B scripts/python/query_ref_catalog.py data/ref-catalog.json \
  --style wuxia_jiangnan_village,wuxia_timber_town --category building_hero,building_house,gate_arch --min-res 1000 --top 4
```

- **Golden Exemplars:** Jiangnan Manor `KT_nhà/h_134.png`, `KT_nhà/h_8.png`, Gate `KT_nhà/h_19.png`, Stepped Wall `KT_nhà/Tường/w_117.png`; Timber Hall `KT_nhà/h_13.png`, `KT_nhà/h_14.png`, Town Gate `KT_nhà/h_49.png`, Smithy `KT_nhà/h_108.png`; Ruined House `KT_nhà/zhanfeng-1 (39).jpg`.

# Architectural Style Compendium — Wuxia Western Frontier, Desert & Tibetan Monastery

> **Tier 3 Style Playbook** (`skill-router.json -> architecturalStyles.wuxia_frontier_desert`). Distilled from 22 JX3D references (`wuxia_frontier_desert`). Read during **Phase 0 (`HC-0`)** and **Stage 2 (`u3d-ref-blueprint` / `u3d-mesh-architecture`)** for Northwest Silk-Road forts, desert mudbrick inns, sandstone watchtowers, and Tibetan/Buddhist mountain monasteries & stupas.

---

## 1. Two Sub-Modes (Distinct Structural Massing from Central Plains Timber)

| Sub-Mode | Defining Silhouette | Core Materials | Typical Assets |
| :--- | :--- | :--- | :--- |
| **A. NW Desert & Frontier Fort (`Biên Ải / Sa Mạc`)** | Heavy **inward-battered trapezoidal walls** (`3°–6°` inward slope), flat crenellated battlements (`Nữ Tường`), thick arched sandstone portals, protruding timber roof joists, and recessed upper wooden balconies with cloth/thatch shade canopies | Layered rammed earth (`Đất Nện`), sun-baked sandstone ashlar, dry bleached timber, dusty ochre plaster, occasional worn grey-clay hip roofs on hybrid inns | Fortified gatehouses, mudbrick watchtowers, caravan inns (`Long Môn Khách Điếm`), desert courtyard ramparts |
| **B. Western / Tibetan Monastery & Stupa (`Tây Vực / Mật Tông`)** | Stepped trapezoidal whitewashed walls crowned by **deep crimson-ochre + gilded upper frieze bands**, flat terraced roofs punctuated by **golden `Bao Ding` spires**, and monumental white bulbous **Buddhist Stupas (`Bảo Tháp`)** | Chalky white lime plaster, deep cinnabar/maroon frieze trim, antiqued gilded bronze spires/shrines, dressed grey-ochre stone plinths | White stupa monuments, monastery halls, golden-crested gates, prayer-banner courtyards |

## 2. Proportional Canon & Heavy Masonry Grammar (`1.70 m` Human Reference)

- **Fortress Mass-to-Void Ratio (`Wall-Dominant`):** Unlike open Chinese timber colonnades, frontier structures are **75%–85% solid load-bearing masonry** with small, deeply recessed slit windows and heavy shadowed archways (`0.55–1.10 m` wall reveal thickness!).
- **Wall Batter (`Tường Thu Đỉnh`):** Always taper outer fortress, tower, and monastery walls inward `3°–6°` from base to parapet (`topWidth ≈ 0.88–0.94 × baseWidth`) so silhouettes read unmistakably as rammed-earth/Tibetan architecture rather than modern concrete boxes.
- **Flat Battlements & Timber Projections:**
  - Crown flat fortress roofs with notched merlon battlements (`0.75–1.05 m` wide merlons, `0.45–0.65 m` embrasure gaps, `0.90–1.15 m` parapet height) and corner drain spouts/wooden watch galleries.
  - Row protruding horizontal circular/square timber joist tails (`0.12–0.18 m` diameter, protruding `0.25–0.45 m`, spaced `0.55–0.85 m`) directly beneath the roof parapet or upper balcony deck — key micro-silhouette signature!
- **Hybrid Frontier Inns (`Khách Điếm Biên Ải`):** Pair a thick battered rammed-earth ground story (`>= 3.0 m` tall) with either a cantilevered dark-timber upper veranda + flat roof, OR a rough low-pitched `Xie Shan` clay/thatch roof (`20°–26°` gentler pitch than humid southern roofs).
- **Stupa Proportions (`Bảo Tháp`):** Square stepped stone/plaster plinth (`28%–35%` H) → smooth white bulbous bell/dome (`30%–36%` H, optional arched shrine niches at cardinal sides) → multi-ring tapered golden conical spire + lotus finial (`30%–38%` H).

## 3. Material Palette, UVs & Arid Weathering Discipline

- **Rammed Earth & Sandstone (`Đất Nện / Đá Sa Thạch`):** Warm sandy ochre, muted buff, and sun-baked clay strata (`#9F8A6A..#BA9F78`); use **horizontal banded strata world-meter planar UVs** (never vertical stretching!), wind-eroded rounded corners, dusty pale accumulation in horizontal crevices, and dry darkening near foundation skirts (`weathering 0.65–0.82`, matte `smoothness 0.05–0.12`).
- **Dry Bleached Timber (`Gỗ Khô Sa Mạc`):** Sun-faded greyish-brown cedar/poplar planks (`smoothness 0.08–0.15`), chipped edges, zero glossy lacquer.
- **Tibetan Polychrome Accents:** Matte chalk white plaster paired with deep rust-crimson (`#6E241E`) upper cornice bands studded with gilded bronze bosses and warm gold spires (`smoothness 0.38–0.52`).
- **Zero Lush Green Moss:** Replace damp green moss AO with **wind-blown sand drift & warm dust occlusion** at `Y = 0` bases and stair corners!

## 4. Offline Reference Catalog Lookup (Visual Anchors for Stage 2)

```bash
python -B scripts/python/query_ref_catalog.py data/ref-catalog.json \
  --style wuxia_frontier_desert --min-res 600 --top 6
```

- **Golden Exemplars:** Desert 2-Story Earth House `KT_nhà/h_46.png`, Hybrid Frontier Hall `KT_nhà/h_47.png`, Fortified Sandstone Gate `KT_nhà/Cổng/g_23.png`, Mudbrick Caravan Inn `KT_nhà/zhanfeng-1 (22).jpg`, Desert Bastion `KT_nhà/zhanfeng-1 (19).jpg`, White Stupa Complex `KT_nhà/h_103.png`.

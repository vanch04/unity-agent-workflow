# Architectural Style Compendium — East Asian Classical (Chinese / Vietnamese / Wuxia)

> **Tier 3 Style Playbook** (`skill-router.json -> architecturalStyles.east_asian_classical`). Read during **Phase 0 (`HC-0`)** and **Stage 2 (`u3d-ref-blueprint` / `u3d-mesh-architecture`)** for Imperial Palaces, Martial-Arts Sects (JX1/JX3D), Temples, Courtyards (`Siheyuan`), Paifang Gates, and Historic Villages.

---

## 1. Proportional Canon & Spatial Grammar (`1.70 m` Human Reference)

- **Odd-Bay Axial Symmetry (`Khai Gian`):** Primary halls ALWAYS use odd bay counts (`3, 5, 7, 9` bays front; `3, 5` bays side), with the central bay (`Minh Gian`) widest (`1.05×–1.25×` flanking bays) and recessed doorway (`>= 1.9 m` clear).
- **Three-Part Vertical Elevation (`Tam Đoạn Thức`):**
  - **Base / Plinth (`Đài Cơ`, `8%–14%` H):** Dressed granite ashlar podium (`0.45–1.10 m`), proud coping lip, central stone stairs (`6–9` steps, `0.15–0.18 m` riser) flanked by smooth sloped kerbs (`Thùy Đới`).
  - **Timber Colonnade (`Thân Nhà`, `34%–42%` H):** Cylindrical lacquered columns seated on stone drum bases (`Zhudingshi`), recessed carved lattice doors (`Cách Phiến`), pierced wheel-flower/geometric transoms, and scalloped wood/cloth eave valance (`Hoa Nha Tử`).
  - **Sweeping Compound Roof (`Mái Đao`, `46%–56%` H):** Deep overhanging concave eaves (`0.8–1.5 m`), layered brackets (`Dougong`), `Chuan` dentil rafters, and hierarchical ridge elevation (Main Hall > Side Wings >= Front Porch > Lower Skirt).
- **Siheyuan / Courtyard Lightwell (`Thiên Tỉnh`):** Multi-roof sect palaces often enclose a recessed central/rear lightwell framed by lower skirt collar ridges rather than stacking solid block roofs — ALWAYS confirm via **Template 2B (`90° Top-Down Roof Plan`)**!

## 2. Classical Roof Typologies & Structural Integrity

| Roof Type | Geometry Rule | Free Eave vs. Junction Behavior |
| :--- | :--- | :--- |
| **`Wu Dian` (4-Sided Hip)** | Trapezoidal Front/Rear + Triangular L/R cheeks meeting at 4 diagonal hips | All 4 corners gently upturned; use **World-Parallel Tile UVs (`L-MESH-07`)** on every slope! |
| **`Xie Shan` (Hip-and-Gable)** | Upper gable triangle recessed atop lower 4-sided hip skirt | Clean stepped gable verges (`Chui Ji`) running 100% down to valley/eave (**NEVER truncate early!**) |
| **`Xuan Shan` (Overhanging Gable)** | Two concave slopes running parallel along ridge axis (`gableEndLift = 0`) | Gable pediment infill MUST track concave roof curve (`y(t) - 0.05 m`); upward sweep lives in curved `Qiao Jiao` corner horns |
| **`Bao Sha` (Front Entrance Porch)** | Compact 4-sided hipped or gabled pavilion projecting over central stairs | Rear hip ridges run **100% into Main Hall slope**; rear cheek footprint tapers cleanly into valley |
| **`Cuan Jian` (Pavilion Spire)** | 4/6/8-sided radial curved slopes converging to a central lotus/gourd finial (`Bảo Đỉnh`) | All hip ribs converge cleanly to finial plinth; world-radial parallel tiles per facet |

## 3. Authentic Ornament & Motif Vocabulary (NEVER Substitute Bare Cones/Blocks!)

> **Anti-Placeholder Rule:** Classical Chinese silhouettes are defined by **curved organic cloud-scrolls, lotus carvings, and mythic beasts** — NEVER fake them with bare truncated pyramids, floating sticks, or untextured boxes! Always extract true **2.5D Ear-Clipped silhouettes** from orthographic motif sheets (`image_to_pbr.py --contour-out`) with **clean tiled gilt/wood UV side bevels (`L-MESH-08`)**!

- **`Chiwen` (Kỳ Vẫn / Dragon-Tail Ridge Finials):** Curled golden/glazed dragon tails biting both ends of every primary ridge (`Main Hall`, `Side Wings`), scaled strictly to hierarchy (Main Hall `0.85–1.05 m` > Wings `0.55–0.65 m`).
- **`Bao Ding` / Flaming-Pearl Scroll Crest:** Pierced golden lotus-and-cloud crest crowning front `Bao Sha` porches, gates, or pavilion peaks.
- **`Qiao Jiao` (Đầu Đao Uốn Cong):** Smoothly sweeping upturned eave corners capped with curled cloud-scroll / mini-dragon silhouettes integrated seamlessly onto the diagonal hip ridge (zero disconnected step-notches!).
- **`Xuan Yu` (Huyền Ngư — Gable Apex Pendant):** Carved gilded lotus, fish, or cloud-scroll pendant hanging directly under gable peaks (`Xuan Shan` / `Xie Shan`).
- **`Que Ti` (Tước Thế — Portal Spandrel Brackets):** Pierced gilded cloud-scroll brackets tucked into the upper left/right corners of main doorways and archways.
- **`Wa Dang` & `Di Shui` (Ngói Ống & Mũi Ngói):** Crisp repeating row of circular medallion tile-ends (`Wa Dang`) and scalloped drip-tabs (`Di Shui`) locked to `V = 0..0.12` along every outer eave edge.
- **`Hoành Phi` (Biển Ngạch):** Recessed dark-lacquer or bronze framed plaque with gilded calligraphy mounted cleanly beneath the `Bao Sha` eave — never clipped by lower tiles.
- **Carved Lattice & Borders:** Circular wheel-flower (`Bánh xe hoa`), `Hui Wen` (Greek-key fretwork), lotus medallions, and `Băng Liệt` (cracked-ice lattice) baked via `image_to_pbr.py` Normal + Cavity AO maps.

## 4. Material Palette & Natural Weathering Discipline

- **Glazed Barrel Tiles (`Ngói Lưu Ly`):** Emerald-jade, imperial amber, or weathered charcoal-slate; deep moss-tinted grooves, subtle sun-worn rib crowns, rainwater streaks, and gloss contrast (`crowns glossy 0.50–0.60`, `crevices matte 0.08–0.18`).
- **Lacquer & Timber (`Gỗ Sơn Son`):** Deep aged cinnabar-crimson or dark chestnut lacquer (`wood` weathering `0.45–0.60`), darkened cavity AO inside carved door medallions & under `Hoa Nha Tử` valance.
- **Granite Ashlar (`Đá Xanh / Đá Tảng`):** Horizontal `2:1` dressed masonry courses (`stone` weathering `0.60–0.75`), damp darkened base near `Y = 0`, uniform world-meter planar UVs across plinth, stairs, and sloped kerbs.
- **Gilded Ridges & Bronzes:** Antiqued bronze-gold (`gold` weathering `0.40–0.55`) with dark warm patina in reliefs — never bright flat plastic orange!

## 5. Mesh Construction & 4-Junction Study Audit Specifics (`u3d-mesh-architecture` / `u3d-study-verification`)

- **Curve-Anchored Timber & Gilded Trim Rules:** Anchor every `Chuan` dentil rafter, `Dougong` bracket cluster, fascia, and gilded hip/verge ridge (`_mGoldRidge`) strictly to roof surface `Pt(u, t)`; run every golden hip ridge **100%** into the roof valley and route all extruded `Chiwen` / `Bao Ding` / `Xuan Yu` ornament rims to `_mGoldRidge`.
- **Sub-Band Overlay Checklist (`<= 2–3%`):** Lock `Plinth` (`Đài Cơ`), `Colonnade` (`Thân Nhà` + `Zhudingshi` drum plinths), `LowerRoof`, `Plaque` (`Hoành Phi`), `Porch` (`Bao Sha`), `SideWings`, `MainRoof`, and `RearRange/Lightwell` (`Thiên Tỉnh`).
- **East Asian 4-Junction Close-Up Checks:**
  - **Junction A (Upturned Eave Corner `Qiao Jiao`):** Zero torn soffit triangles, zero floating `Chuan`/`Dougong`, and carved dragon/cloud corner finials (zero crude cones/grey crescents).
  - **Junction B (`Bao Sha` Porch Interlock):** Parallel glazed barrel-tile UVs (`V = 0..0.12` `Wa Dang`), 100% continuous golden rear hip ridges, unclipped `Hoành Phi` plaque, and stripe-free gold-beveled `Bao Ding` crest rim.
  - **Junction C (Rear Ranges & `Thiên Tỉnh` Lightwell):** Complete `Siheyuan` rear roof ranges/courtyard framing, 100% continuous `Chui Ji` gable verges, and stripe-free `Chiwen` 3/4 bevel rims.
  - **Junction D (Gable Symmetry & `Y = 0` Plinth):** Symmetric `Xuan Shan`/`Xie Shan` gables, carved `Xuan Yu` apex pendant, uniform granite ashlar UVs on `Thùy Đới` sloped kerbs, and zero stone-vs-timber deck Z-fighting.

## 6. Offline Reference Catalog Lookup & Regional Siblings

- **Visual Anchors (when `data/ref-catalog.json` is present):** Run `python -B scripts/python/query_ref_catalog.py data/ref-catalog.json --style wuxia_imperial_sect --category building_hero,gate_arch --min-res 1000 --top 4` (golden exemplars: `KT_nhà/h_11.png`, `KT_nhà/h_35.png`, `KT_nhà/Cổng/g_22.png`, `KT_nhà/h_24.png`).
- **Regional Wuxia Siblings (switch instead of mixing!):** Use [wuxia-jiangnan-town.md](wuxia-jiangnan-town.md) for Jiangnan white-wall villages & dark-timber market towns, [wuxia-frontier-desert.md](wuxia-frontier-desert.md) for desert forts & Tibetan monasteries, and [wuxia-nomad-tribal.md](wuxia-nomad-tribal.md) for steppe yurts & highland tribal stilt villages.

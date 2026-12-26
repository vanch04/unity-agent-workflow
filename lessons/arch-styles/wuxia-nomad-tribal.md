# Architectural Style Compendium — Wuxia Steppe Nomad & Highland Tribal Stilt

> **Tier 3 Style Playbook** (`skill-router.json -> architecturalStyles.wuxia_nomad_tribal`). Distilled from 63 JX3D references (`wuxia_nomad_tribal`). Read during **Phase 0 (`HC-0`)** and **Stage 2 (`u3d-ref-blueprint` / `u3d-mesh-architecture`)** for Northern Steppe yurt camps and Southern Highland / Miao / Wudu (`Nam Cương / Ngũ Độc`) timber & bamboo stilt villages.

---

## 1. Two Distinct Sub-Modes (Never Blend Yurt Tents with Stilt Strongholds on One Asset)

| Sub-Mode | Defining Silhouette | Core Materials | Typical Assets |
| :--- | :--- | :--- | :--- |
| **A. Steppe Nomadic Camp (`Thảo Nguyên / Du Mục`)** | Circular low cylindrical wall topped by a gently ribbed conical canvas dome (`tent_dome`), central smoke-ring crown (`Toono`), taut radial guy-ropes pinned to ground stakes, and one low framed timber doorway | Weathered cream/tan wool felt & canvas, crimson/gold geometric fabric trim bands, raw hemp ropes, dark rough-hewn wood door & poles | Round yurts (`12–16` radial sides LOD0 → `8` LOD1), chieftain command pavilions, wooden horse palisades, camp watch scaffolds |
| **B. Highland Tribal Stilt (`Nam Cương / Miêu Cương / Ngũ Độc`)** | **Elevated timber stilt platforms** (`1.2–2.8 m` off ground) with diagonal X-braced posts, wide sloped wooden entrance ramps (often draped with woven red patterned runner rugs), and **exaggerated horn-swept / spiked roof gables (`Sừng Trâu`)** | Dark smoked/charred timber logs, rough hand-split slate or bark shingles, spiked grass thatch, green/aged bamboo X-trusses, red-ochre banners, bone/horn totems | Multi-tier stilt strongholds, L-shaped stilt longhouses, tall lookout towers, bamboo-truss tribal gates, hanging-lantern palisades |

## 2. Geometry & Structural Craft Rules (`1.70 m` Human Reference)

- **Steppe Yurt Geometry (`tent_dome`):**
  - Keep wall height compact (`1.6–2.0 m` vertical cylinder, `5.0–9.0 m` diameter) and dome apex `3.2–4.8 m` (`18°–26°` shallow conical roof with subtle segmented ribbing between radial poles).
  - Model taut perimeter rope stays (`4–8` diagonal lines) and a proud recessed wooden doorframe (`1.1–1.4 m` wide × `1.75–1.95 m` tall) so the silhouette breaks cleanly out of a plain cylinder.
  - Anchor base skirt `-0.35 m` below `Y = 0` so undulating grassland never exposes floating canvas rims.
- **Highland Tribal Stilt Geometry (`Nhà Sàn`):**
  - **Under-Deck Stilt Substructure:** Always model real load-bearing round timber stilts (`0.22–0.32 m` dia) extending `-0.50 m` underground, tied together by horizontal cross-beams and diagonal X-braces (`100%` solid underside checked via `study-Low.png`!).
  - **Sloped Entrance Ramp / Stairs:** Connect `Y = 0` ground cleanly to the raised deck with a framed plank ramp or log staircase (`>= 1.8 m` clear width) flanked by totem posts or lanterns.
  - **Horned / Swept Roof Ridges (`Mái Sừng Trâu`):** Extend primary bargeboards and diagonal ridge poles boldly beyond gable ends (`0.8–2.2 m` dramatic upward horn sweep, modeled as curved tapered tubes via Parallel-Transport Bishop frames — never flat thin planes!). Add paired crossed ridge spikes or carved wood/horn totems at gable peaks.
  - **Bamboo Truss Variant:** On green-bamboo tribal gates/huts (`R0176`), use crisp cylindrical bamboo culms in visible diamond/X-lattice trusses under sweeping split-tile roofs.

## 3. Material Palette, Motifs & LOD Guidance

- **Yurt Felt & Canvas:** Warm sun-bleached ivory/oatmeal felt (`#C8BEA8`, matte `smoothness 0.04–0.10`), woven geometric crimson/ochre belly bands, darkened lower mud-splash hem (`Y = 0..0.35 m`), stitched seam Normals.
- **Tribal Smoked Timber, Slate & Thatch:** Deep charred espresso/mahogany logs (`#3B2A22`), uneven rough-split dark slate shingles or thick layered golden-brown thatch (`smoothness 0.08–0.18`), vivid crimson/rust woven textiles (`#8F2A22`) and warm glowing paper lanterns for focal contrast.
- **Signature Motifs (2.5D Contours + Low-Poly Meshes):** Swept buffalo-horn ridge finials (`horn_totem`), carved wooden masks/shields, woven red entrance rugs (`red_carpet`), hemp rope lashings (`rope_stays`), hanging bone/cloth talismans.
- **Procedural LOD Strategy:**
  - `LOD0`: Full horn finials, X-braces, lanterns, rope stays, `12`-side stilts/yurt drum.
  - `LOD1` (`~40–45%`): Cull small rope lashings, minor lanterns & hanging charms; coarsen stilts/yurt rings to `6–8` sides.
  - `LOD2` (`~15–20%`): Keep bold horned roof + deck + main corner stilts silhouette (or `8`-sided yurt cone), shadows OFF on minor trim.

## 4. Offline Reference Catalog Lookup (Visual Anchors for Stage 2)

```bash
python -B scripts/python/query_ref_catalog.py data/ref-catalog.json \
  --style wuxia_nomad_tribal --min-res 1000 --top 6
```

- **Golden Exemplars:** Steppe Yurt `KT_nhà/h_1.png`; Tribal Stilt Stronghold `KT_nhà/h_127.png`, L-Stilt House `KT_nhà/h_126.png`, Stilt Hall + Red Ramp `KT_nhà/h_125.png`, Spiked-Thatch Longhouse `KT_nhà/h_7.png`, Horned Watchtower `KT_nhà/h_69.png`, Bamboo Tribal Gate `KT_nhà/zhanfeng-1.jpg`.

# Architectural Style Compendium — Modern Urban, Industrial & Sci-Fi

> **Tier 3 Style Playbook** (`skill-router.json -> architecturalStyles.modern_urban_scifi`). Read during **Phase 0 (`HC-0`)** and **Stage 2** for Contemporary Cityscapes, Industrial Warehouses, Cyberpunk Alleys, and Stylized Sci-Fi Facilities.

---

## 1. Proportional Canon & Spatial Grammar (`1.70 m` Human Reference)

- **Strict Structural Module Grid:** Floor-to-floor heights lock cleanly to **`3.2–3.8 m`** (residential/office) or **`4.5–6.0 m`** (ground retail/industrial/sci-fi hangars); horizontal facade mullions follow consistent **`1.2–1.5 m`** or **`2.4–3.0 m`** structural grids.
- **Readable Depth Layering (Anti-Flat-Box Law):** Never model modern/sci-fi buildings as textured cubes. Build real recess hierarchy: proud structural columns/pilasters → recessed window/curtain-wall glazing (`12–25 cm` inset) → floor spandrel bands → rooftop parapet wall (`0.8–1.2 m`) + metallic coping cap.
- **Functional Silhouette Readability:** Ground level carries human-scale street entries, canopies, loading docks, bollards, and roll-up shutters; rooftops carry clustered mechanical massing (HVAC units, elevator penthouses, exhaust vents, antenna masts, skylight frames).

## 2. Structural & Trim-Sheet Grammar

- **Chamfered Hard-Surface Edges:** Replace razor-sharp 90° edges on Hero mechanical/sci-fi hulls with **`45°` beveled chamfers (`2–5 cm`)** or weighted normals so specular rim highlights read crisply without blowing mobile polygon budgets.
- **Panel-Line & Expansion-Joint Rhythm:** Concrete tilt-up slabs, corrugated steel cladding, and sci-fi armor plates MUST show deliberate seam gaps, fastener/rivet rows, and structural rib frames aligned to real-world meter modules (`L-MESH-05`).
- **Functional Overlays (Zero Floating Greebles):** Pipes, conduits, cable trays, fire-escape landings, and exterior AC brackets MUST anchor visibly into walls via mounting flanges/clamps (zero floating props!).

## 3. Authentic Detail & Motif Vocabulary

- **Modern Urban:** Aluminum storefront frames, glazed entrance canopies with tension rods, recessed balconies with guardrails (`1.10 m` height), concrete planter curbs, exterior fire stairs, roof water-tanks & vent louvers.
- **Industrial / Cyberpunk:** Corrugated sheet-metal siding, I-beam steel trusses, caged access ladders, yellow-black hazard striping near loading bays, weathered ventilation ducts, backlit signboards & neon frames (dedicated emissive mask).
- **Stylized Sci-Fi:** Cantilevered bulkhead ribs (`30°/45°/60°` chamfered silhouettes), airlock blast doors with recessed tracks, recessed strip-light channels, technical stencil decals, and heat-radiator fins.

## 4. Material Palette & Natural Weathering Discipline

- **Architectural Concrete & Stucco:** Formwork tie-holes, subtle tonal blotching, dark rainwater runoff streaks directly beneath window sills, parapet copings, and AC drips (`stone` weathering `0.40–0.60`).
- **Painted Metal & Glass:** Satin-matte painted steel (`smoothness 0.35–0.50`) with subtle edge-wear chipping on exposed corners; recessed dark reflective glass (`smoothness 0.85–0.92`) with interior parallax/curtain depth rather than flat cyan mirror sheets.
- **Roughness Separation:** Never let weathered concrete, matte painted panels, brushed steel, and dusty grime share one uniform smoothness — modulate via URP MaskMap alpha & Cavity AO (`L-PBR-01`).

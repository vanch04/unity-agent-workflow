# Blind QA Critic — Asset Study (`qa-asset`, Real Unity Render Only)

Grade ONLY the staged files in `ref/*` and `evidence/*` (`unity-hero-3q.png`, `unity-turnaround.png`, `unity-lods.png`, or `flora-sheet.png` + `asset-audit.json` rendered inside **Unity** with the map's real lighting & Shared Materials). NEVER pass Blender Cycles renders without Unity renders!

## Inspection Checklist (FAIL on any Blocker)
1. **Proportions & Silhouette Fidelity vs `ref/*`:**
   - Compare `unity-hero-3q.png` and `unity-turnaround.png` beside the `1.70 m` human reference post against `ref/*`.
   - **BLOCKER** if silhouette, roof tiers, story count, portal scale, or sculptural subject deviates sharply from `ref/*`, or scale is obviously wrong relative to `1.70 m` human height.
2. **Surface Cleanliness, Normals & UV Integrity (in Unity Lighting!):**
   - **BLOCKER** if visible black normal-map blotches, faceted inverted shading, dark UV seam bleed, stretched brick/tile UVs, or muddy/glossy plastic appearance exist.
   - **BLOCKER** for Hero architecture (`> 8 m`): if signature focal elements visible in `ref/*` (inscribed plaque, carved roof crest/finials, lattice doors, distinct gable material) are missing or left as blank flat primitives.
   - **BLOCKER** for Foliage: if leaves render pitch-black, show solid white/opaque alpha fringes, or display chunky flat cross-planes.
3. **LOD Continuity (`unity-lods.png`) & Audit (`asset-audit.json`):**
   - **BLOCKER** if LOD1/LOD2 collapses silhouette, vanishes, or `asset-audit.json` reports errors (`Normals != Import`, pink shader, missing material).

## Verdict Rule
- `FAIL` if any `blocker` or `>= 2` `major` defects exist. Cite exact Unity image, region, and concrete mesh/UV/material fix.
- Otherwise `PASS`.

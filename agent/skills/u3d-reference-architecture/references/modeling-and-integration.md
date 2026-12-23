# Modeling and integration (Unity 6)

## Editor-time builder architecture

- Keep procedural generators in `AgentBuilders/*.cs` (outside `Assets/`) and invoke them via `unity command script run --caller plugin --skill u3d-reference-architecture` (see [AgentScripts guide](../../../scripts/README.md) and [SampleStudyBuilder.cs](../../../scripts/unity/Templates/SampleStudyBuilder.cs)).
- Separate authored dimensions, anchor coordinates, and statures into `Assets/_Project/Data/` (`ScriptableObject` or JSON) rather than hardcoding them inside geometry builders. Record observed vs. inferred dimensions using [STUDIES_TEMPLATE.md](../../../../docs/templates/STUDIES_TEMPLATE.md).
- Bake meshes into real `.asset` files under `Assets/_Project/Generated/<AssetName>/` and assemble a clean Prefab under `Assets/_Project/Prefabs/`. When regenerating an existing Mesh `.asset`, update it **in-place** (`EditorUtility.CopySerialized` + `EditorUtility.SetDirty`) so its `.meta` GUID stays stable — never `DeleteAsset` + `CreateAsset`, which breaks Scene/Prefab references.
- Always bind `Universal Render Pipeline/Lit` or project Shader Graph materials (never Built-in `Default-Diffuse.mat`, which renders pink in URP).
- Use `Mesh.MeshDataArray` when generating dense meshes to minimize GC pressure during Editor builds.

## Coordinate conversion (`CoordBridge`)

- Unity uses a **Left-Handed** coordinate system (`+X` right, `+Y` up, `+Z` forward; `1 unit = 1 metre`), whereas Three.js (`jx3d`) is **Right-Handed**.
- Route all ported coordinates, yaw angles, and pixel-to-world helpers (`At(u, v, y)`) through a single tested `CoordBridge` class.
- When porting raw index buffers from right-handed code, invert triangle winding order (`(a, b, c)` -> `(a, c, b)`) and recompute or mirror normals consistently. Cover `CoordBridge` with EditMode unit tests.

## Structural geometry & clean mesh/texture rules (Mobile Android)

- **Triangle budget & Geometry-vs-Normal split:** Respect fixed LOD0/LOD1/LOD2 ceilings in [MOBILE_ASSET_STANDARDS.md](../../../../docs/MOBILE_ASSET_STANDARDS.md) (e.g., Small Structure `1.5k–3.5k`, Medium Building `3.5k–7k`, Hero Landmark `6k–12k`, Small Prop `80–400`). Spend triangles on silhouettes (curved eaves, columns, real door/window recesses, stairs) and use Trim Sheets + Normal Maps for mid-roof tiles, paving courses, and shallow reliefs.
- **Part-by-part modularity:** Author separate reusable module parts (`Foundation`, `Frame`, `ExternalWalls`, `Roof`, `Interior`, `Colliders`) snapped to the `1.0 m` / `0.5 m` grid, then assemble them as Nested Prefabs. Keep pivots at bottom-center (`Y = 0`, `+Z` forward) for whole assets and bottom-left corner for wall/fence/roof bays.
- **Terrain grounding skirt:** Extend every building `Foundation` plinth down to `Y = -0.35 m .. -0.50 m` so placing it on gently sloped Unity Terrain never exposes floating gaps.
- **Clean topology & textures:** Delete occluded/interior faces, eliminate Z-fighting at roof valleys and wall joints, keep delighted (shadow-free) seamless Albedo textures (`256–512 px/m` texel density, `>= 8 px` atlas UV padding), use primitive `BoxCollider`/`CapsuleCollider` instead of heavy `MeshCollider`, and assign URP Rendering Layer Masks + `StaticEditorFlags` + `LODGroup` directly in the builder.

## Study vs. MainWorld boundary

- Expose an `includePresentation` toggle in the builder so studio islands, turf bases, and measurement guides appear only in `Scenes/Studies/`, never in integrated world Prefabs.
- Keep world placement (`position`, `rotation`, `scale`, local anchor offset) in a dedicated placement/region script or `ScriptableObject` outside the building Prefab.
- When replacing an existing structure, check ground contact, neighboring trees/trunks, fences, footpaths, shadows, and NPC anchor clearances. Never rely on a shared sequential RNG stream across compounds.

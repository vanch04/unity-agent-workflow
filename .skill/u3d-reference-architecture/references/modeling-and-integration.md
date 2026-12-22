# Modeling and integration (Unity 6)

## Editor-time builder architecture

- Keep procedural generators in `AgentScripts/Builders/*.cs` (outside `Assets/`) and invoke them via `unity command script run` (see [AgentScripts guide](../../../AgentScripts/README.md) and [SampleStudyBuilder.cs](../../../AgentScripts/Builders/SampleStudyBuilder.cs)).
- Bake meshes into real `.asset` files under `Assets/_Project/Generated/<AssetName>/` and assemble a clean Prefab under `Assets/_Project/Prefabs/`. Runtime scenes should load baked Prefabs, not reconstruct static architecture every startup.
- Use `Mesh.MeshDataArray` when generating dense meshes to minimize GC pressure during Editor builds.

## Coordinate conversion (`CoordBridge`)

- Unity uses a **Left-Handed** coordinate system (`+X` right, `+Y` up, `+Z` forward; `1 unit = 1 metre`), whereas Three.js (`jx3d`) is **Right-Handed**.
- Route all ported coordinates, yaw angles, and pixel-to-world helpers (`At(u, v, y)`) through a single tested `CoordBridge` class.
- When porting raw index buffers from right-handed code, invert triangle winding order (`(a, b, c)` -> `(a, c, b)`) and recompute or mirror normals consistently. Cover `CoordBridge` with EditMode unit tests.

## Structural geometry rules

- Separate structural groups cleanly inside the Prefab (`Foundation`, `Frame`, `ExternalWalls`, `Interior`, `Roof`, `Colliders`) so Study Scenes can toggle roof removal and wall cutaway without duplicating geometry.
- For intersecting roofs, clip tile courses and roof planes to identical valley boundaries; inspect undersides and reverse views for sliver gaps, double faces, or protruding gables.
- Author real recessed openings where doors and interior sightlines matter instead of placing flat window frames onto solid walls.
- Assign explicit **URP Rendering Layer Masks**, `StaticEditorFlags`, simplified Colliders (Box/Convex Mesh), and `LODGroup` levels directly in the builder.

## Study vs. MainWorld boundary

- Expose an `includePresentation` toggle in the builder so studio islands, turf bases, and measurement guides appear only in `Scenes/Studies/`, never in integrated world Prefabs.
- Keep world placement (`position`, `rotation`, `scale`, local anchor offset) in a dedicated placement/region script or `ScriptableObject` outside the building Prefab.
- When replacing an existing structure, check ground contact, neighboring trees/trunks, fences, footpaths, shadows, and NPC anchor clearances. Never rely on a shared sequential RNG stream across compounds.

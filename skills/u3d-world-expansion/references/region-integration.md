# Region integration (Unity 6)

## Standard `IRegionController` contract

Every world region (`Courtyard`, `Village`, `Coast`, `TrainingGround`, and future expansions) lives in its own Additive Scene (`Assets/Scenes/Regions/<Region>.unity` or `Assets/_AI_Generated/Scenes/Regions/<Region>.unity`) with a root component implementing:

```csharp
public interface IRegionController
{
    string RegionId { get; }
    Bounds WorldBounds { get; }
    Vector3 LocalOrigin { get; }
    uint IndependentSeed { get; }
    void OnRegionLoaded(IWorldContext world);
    void OnRegionUnloaded();
}
```

- **Ownership:** Region-local meshes, prefabs, lights, and audio sources live inside the region's Additive Scene so unloading the scene releases them cleanly. Shared architectural/foliage kits live in `Assets/Art/` or `Assets/_AI_Generated/` and are never destroyed by region unload.
- **Deterministic isolation:** Each region and major compound generates variation from its own `IndependentSeed` (never mutating a global sequential RNG).

## Integration checklist when adding a new region

1. **Unity Terrain (Sculpt first -> Paint second):** Author the region ground as a Unity `Terrain` (`<= 4` `TerrainLayer` assets per tile for 1-pass Android splatting, `drawInstanced = true`, `heightmapPixelError = 8..12`). Flatten building/plaza plateaus and match border heights FIRST, then paint splatmap layers (Base Grass -> Dirt Roads -> Gravel Edge -> Damp Border) SECOND. See [SampleTerrainBuilder.cs](../../../packages/com.vanch.u3d-workflow.core/Samples~/Builders/SampleTerrainBuilder.cs).
2. **Scale-verified Placement & Plinth Grounding:** Place Prefabs from `PlacementCatalog` with exact world position & yaw, grounded via `Terrain.SampleHeight` (relying on `-0.35 m` foundation skirts so slopes never expose floating gaps).
3. **Camera & presets:** Extend camera movement bounds (`WorldBounds`) and add named landmark presets without altering the calibrated `Home` reference framing.
4. **Shadows & lighting:** Re-evaluate URP directional shadow distance, cascade splits, Baked Lightmaps, Light Probes, and reflection probes across the expanded extents.
5. **Culling & LODs:** Partition static architecture and foliage spatially (avoid combining the entire region into one mesh), bake Occlusion Culling data, and verify `LODGroup` screen-size thresholds and Mobile triangle budgets via `AuditMobileBudget.cs`.
6. **Navigation & walkable clearances (optional):** Update `NavMeshSurface` bounds for walkable zones (delegate to `initialize-ai-navigation` via `using-unity`) and ensure structural colliders leave `>= 1.70 m` walkway clearances.
7. **Streaming (when needed):** Introduce **Addressables** async scene loading once total resident memory justifies streaming; test repeated load/unload cycles for leaked assets or dangling event subscriptions.

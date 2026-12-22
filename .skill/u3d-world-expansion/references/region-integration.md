# Region integration (Unity 6)

## Standard `IRegionController` contract

Every world region (`Courtyard`, `Village`, `Coast`, `TrainingGround`, and future expansions) lives in its own Additive Scene (`Assets/_Project/Scenes/Regions/<Region>.unity`) with a root component implementing:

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

- **Ownership:** Region-local meshes, prefabs, lights, and audio sources live inside the region's Additive Scene so unloading the scene releases them cleanly. Shared architectural/foliage kits live in `Assets/_Project/Shared/` and are never destroyed by region unload.
- **Deterministic isolation:** Each region and major compound generates variation from its own `IndependentSeed` (never mutating a global sequential RNG).

## Integration checklist when adding a new region

1. **Ground & road seams:** Match elevation, path width, road mask blending, and shoreline height fields along border junctions. Inspect seams from both ground level and regional map view.
2. **Camera & presets:** Extend camera movement bounds (`WorldBounds`) and add named landmark presets without altering the calibrated `Home` reference framing.
3. **Shadows & lighting:** Re-evaluate URP directional shadow distance, cascade splits, light probes, and reflection probes across the expanded extents.
4. **Culling & LODs:** Partition static architecture and foliage spatially (avoid combining the entire region into one mesh), bake Occlusion Culling data, and verify `LODGroup` screen-size thresholds.
5. **Navigation & wildlife exclusions:** Update `NavMeshSurface` bounds for walkable zones and register architectural/yard exclusion rects so roaming wildlife and NPCs respect the new area.
6. **Streaming (when needed):** Introduce **Addressables** async scene loading once total resident memory or initial download size justifies streaming; test repeated load/unload cycles for leaked assets or dangling event subscriptions.

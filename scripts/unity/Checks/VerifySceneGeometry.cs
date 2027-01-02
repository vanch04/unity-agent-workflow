using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.SceneManagement;

/// <summary>
/// Automated Pre-HC Geometric, Grounding, Water-Contact, Seam & Hygiene Self-QA Auditor (OUTSIDE Assets/).
/// Run BEFORE presenting ANY Stage 1/2/3 screenshot to the user so floating props, hillside-clipping boats,
/// broken docks, wall/fence seam gaps, trees on roads, pink shaders, and blocky/bare steep terrain are caught
/// and self-fixed in < 1 second!
///
/// Works on BOTH BIRP and URP scenes, and works cleanly with Direct Read-Only Source Placement (zero OPT_* required).
///
/// Usage:
///   # With placement-catalog.json (full road/building/water/grounding/seam checks):
///   unity command script run --project-path <project> --caller plugin --skill u3d-qa-release -- \
///     --file "<kit>/scripts/unity/Checks/VerifySceneGeometry.cs" \
///     --entry VerifySceneGeometry.RunJson \
///     --args '["Assets/_AI_Generated/Maps/ba-lang-huyen/Data/placement-catalog.json"]'
///
///   # Quick active-scene check without catalog:
///   unity command script run --project-path <project> --caller plugin --skill u3d-qa-release -- \
///     --file "<kit>/scripts/unity/Checks/VerifySceneGeometry.cs" \
///     --entry VerifySceneGeometry.RunActiveSceneJson
/// </summary>
[Serializable]
public class GeoQaIssue
{
    public string severity; // "ERROR" | "WARN"
    public string code;
    public string objectPath;
    public float x;
    public float y;
    public float z;
    public float measuredMeters;
    public string message;
}

[Serializable]
public class GeoQaTypeCount
{
    public string code;
    public string severity;
    public int count;
}

[Serializable]
public class GeoQaReport
{
    public string sceneName;
    public string scenePath;
    public string catalogUsed;
    public bool passed;
    public int errorCount;
    public int warningCount;
    public int checkedObjects;
    public int directSourcePrefabInstances;
    public int aiGeneratedPrefabInstances;
    public int missingPrefabCount;
    public int pinkOrMissingShaderCount;
    public float steepBareTerrainPct;
    public GeoQaTypeCount[] issuesByType;
    public GeoQaIssue[] topIssues;
}

public static class VerifySceneGeometry
{
    private const int MaxReportedIssues = 25;

    private struct RoadSeg
    {
        public Vector2 a;
        public Vector2 b;
        public float halfWidth;
        public string name;
    }

    private struct BuildingFootprint
    {
        public string id;
        public Vector2 center;
        public float halfW;
        public float halfD;
        public float yawDeg;
    }

    private struct SupportSurface
    {
        public Bounds bounds;
        public string name;
    }

    public static string RunActiveSceneJson()
    {
        return RunJson("");
    }

    public static string RunJson(string catalogJsonPath)
    {
        var scene = SceneManager.GetActiveScene();
        var issues = new List<GeoQaIssue>();

        // 1. Optional catalog load (waterY, roads[], buildings[])
        float? waterY = null;
        var roads = new List<RoadSeg>();
        var buildings = new List<BuildingFootprint>();
        string usedCatalog = "";

        if (!string.IsNullOrWhiteSpace(catalogJsonPath))
        {
            string fullCat = ResolveProjectPath(catalogJsonPath);
            if (File.Exists(fullCat))
            {
                usedCatalog = catalogJsonPath.Replace("\\", "/");
                ParseCatalog(fullCat, ref waterY, roads, buildings);
            }
        }

        // 2. Gather Terrain, Water level fallback, and Plaza/Floor support surfaces
        var terrains = FindAll<Terrain>().Where(t => t != null && t.gameObject.activeInHierarchy && t.terrainData != null).ToArray();
        var allRenderers = FindAll<Renderer>().Where(r => r != null && r.enabled && r.gameObject.activeInHierarchy).ToArray();
        var supportSurfaces = new List<SupportSurface>();

        foreach (var r in allRenderers)
        {
            string n = r.gameObject.name.ToLowerInvariant();
            string p = GetHierarchyPath(r.transform).ToLowerInvariant();
            if (!waterY.HasValue && (n.Contains("water") || n.Contains("lake") || n.Contains("pond") || n.Contains("river")))
            {
                waterY = r.bounds.max.y;
            }
            if (IsSupportSurfaceName(n) || IsSupportSurfaceName(p))
            {
                // Flat paving / plaza / courtyard / stair / bridge / dock surfaces act as valid ground supports
                if (r.bounds.size.x >= 1.0f && r.bounds.size.z >= 1.0f && r.bounds.size.y <= 3.5f)
                {
                    supportSurfaces.Add(new SupportSurface { bounds = r.bounds, name = r.gameObject.name });
                }
            }
        }

        // 3. Audit materials / shaders / missing meshes, non-uniform UV stretch & prefab asset provenance
        int pinkCount = 0;
        var pinkReported = new HashSet<string>();
        var stretchReported = new HashSet<string>();
        foreach (var r in allRenderers)
        {
            if (r is MeshRenderer)
            {
                var mf = r.GetComponent<MeshFilter>();
                if (mf == null || mf.sharedMesh == null)
                {
                    AddIssue(issues, "ERROR", "MISSING_MESH", GetHierarchyPath(r.transform), r.transform.position, 0f, "MeshRenderer has null sharedMesh.");
                }
            }
            bool allWorldUV = r.sharedMaterials.Length > 0;
            foreach (var mat in r.sharedMaterials)
            {
                if (mat == null || mat.shader == null || mat.shader.name == "Hidden/InternalErrorShader")
                {
                    allWorldUV = false;
                    pinkCount++;
                    string hp = GetHierarchyPath(r.transform);
                    if (pinkReported.Add(hp))
                        AddIssue(issues, "ERROR", "MISSING_OR_PINK_SHADER", hp, r.transform.position, 0f,
                            mat == null ? "Null material slot." : $"Invalid/pink shader '{(mat.shader != null ? mat.shader.name : "null")}'.");
                }
                else if (!(mat.HasProperty("_UseWorldSpaceUV") && mat.GetFloat("_UseWorldSpaceUV") > 0.5f))
                {
                    allWorldUV = false;
                }
            }
            // Flag non-uniformly stretched architectural/walkway/stair meshes (>1.35x axis ratio) unless world-space box UV is active
            if (r is MeshRenderer && !allWorldUV)
            {
                string lowR = r.gameObject.name.ToLowerInvariant();
                string lowP = GetHierarchyPath(r.transform).ToLowerInvariant();
                bool hasProceduralWorldShader = r.sharedMaterials.Length > 0 && r.sharedMaterials.All(m =>
                    m != null && m.shader != null && (m.shader.name.Contains("Water") || m.shader.name.Contains("Mist") || m.shader.name.Contains("Terrain")));
                bool isIgnorable = hasProceduralWorldShader
                    || lowR.Contains("water") || lowR.Contains("pond") || lowR.Contains("stream") || lowR.Contains("lake")
                    || lowR.Contains("mist") || lowR.Contains("fog") || lowR.Contains("vfx") || lowR.Contains("skirt")
                    || lowR.Contains("backdrop") || lowR.Contains("horizon") || lowR.Contains("meadow")
                    || lowR.Contains("cliff") || lowR.Contains("rock") || lowR.Contains("boulder") || lowR.Contains("tree")
                    || lowR.Contains("foliage") || lowR.Contains("grass") || lowR.Contains("bush") || lowR.Contains("lotus")
                    || lowP.Contains("/water/") || lowP.Contains("/flora/") || lowP.Contains("/trees/") || lowP.Contains("/cliffs/");
                if (!isIgnorable)
                {
                    var ls = r.transform.lossyScale;
                    float ax = Mathf.Abs(ls.x), ay = Mathf.Abs(ls.y), az = Mathf.Abs(ls.z);
                    float minA = Mathf.Max(0.001f, Mathf.Min(ax, Mathf.Min(ay, az)));
                    float maxA = Mathf.Max(ax, Mathf.Max(ay, az));
                    float ratio = maxA / minA;
                    if (ratio > 1.35f)
                    {
                        string rootKey = r.transform.parent != null ? GetHierarchyPath(r.transform.parent) : GetHierarchyPath(r.transform);
                        if (stretchReported.Add(rootKey))
                            AddIssue(issues, ratio >= 2.2f ? "ERROR" : "WARN", "NON_UNIFORM_UV_STRETCH", rootKey, r.bounds.center, ratio,
                                $"Non-uniform scale stretch {ratio:F2}x ({ax:F2},{ay:F2},{az:F2}) stretches local UVs; enable _UseWorldSpaceUV or use uniform-scale modular tiling.");
                    }
                }
            }
        }

        // 4. Collect logical placed entities (outermost Prefab instances or direct Slot_* / object groups)
        int directSourceCount = 0;
        int aiGenCount = 0;
        int missingPrefabCount = 0;
        var placedEntities = CollectLogicalEntities(scene, ref directSourceCount, ref aiGenCount, ref missingPrefabCount, issues);

        // 5. Check grounding, boats/water, docks, foliage-on-road/building
        foreach (var go in placedEntities)
        {
            if (!TryGetEntityBounds(go, out Bounds b)) continue;
            string path = GetHierarchyPath(go.transform);
            string lowName = go.name.ToLowerInvariant();
            string lowPath = path.ToLowerInvariant();

            if (IsIgnoredForGrounding(lowName, lowPath)) continue;

            // A. Docks / Piers / Wharves: check BEFORE boats (so objects inside "04_Docks_And_Boats" never match as boats!)
            if (IsDockName(lowName))
            {
                if (waterY.HasValue && terrains.Length > 0)
                {
                    float wy = waterY.Value;
                    SampleMinMaxTerrainAroundBounds(terrains, b, out float minTy, out float maxTy);
                    if (maxTy < wy - 0.25f)
                    {
                        AddIssue(issues, "ERROR", "DOCK_DISCONNECTED_FROM_SHORE", path, b.center, wy - maxTy,
                            $"Dock does not touch dry shoreline (max terrain under dock={maxTy:F2}m < waterY={wy:F2}m).");
                    }
                    if (minTy > wy + 0.15f)
                    {
                        AddIssue(issues, "WARN", "DOCK_NOT_REACHING_WATER", path, b.center, minTy - wy,
                            $"Dock sits entirely on dry land (min terrain={minTy:F2}m > waterY={wy:F2}m).");
                    }
                    if (b.min.y > wy + 0.35f)
                    {
                        AddIssue(issues, "ERROR", "DOCK_FLOATING_BASE", path, b.center, b.min.y - wy,
                            $"Dock base (minY={b.min.y:F2}m) floats above waterY={wy:F2}m (missing pilings/foundation into seabed).");
                    }
                }
                continue;
            }

            // B. Boats: match ONLY object name (never parent folder "04_Docks_And_Boats") — must sit ON water!
            if (IsBoatName(lowName))
            {
                if (waterY.HasValue && terrains.Length > 0)
                {
                    float wy = waterY.Value;
                    float maxLandY = SampleMaxTerrainOverFootprint(terrains, b);
                    if (maxLandY > wy - 0.05f)
                    {
                        AddIssue(issues, "ERROR", "BOAT_ON_DRY_LAND", path, b.center, maxLandY - wy,
                            $"Boat intersects dry terrain (terrainY={maxLandY:F2}m >= waterY={wy:F2}m). Move deeper into water or carve cove.");
                    }
                    if (b.min.y > wy + 0.20f)
                    {
                        AddIssue(issues, "ERROR", "BOAT_FLOATING_ABOVE_WATER", path, b.center, b.min.y - wy,
                            $"Boat bottom (Y={b.min.y:F2}m) floats {(b.min.y - wy):F2}m above waterY={wy:F2}m.");
                    }
                    else if (b.max.y < wy + 0.05f)
                    {
                        AddIssue(issues, "ERROR", "BOAT_SUBMERGED", path, b.center, wy - b.max.y,
                            $"Boat top (Y={b.max.y:F2}m) is submerged below waterY={wy:F2}m.");
                    }
                }
                continue;
            }

            // C. Standard Grounding Check (Buildings, Walls, Fences, Trees, Props)
            if (terrains.Length > 0 && !IsElevatedAttachment(lowName, lowPath))
            {
                float supportY = ComputeSupportHeight(terrains, supportSurfaces, b, go.transform);
                float gap = b.min.y - supportY;
                if (gap > 0.12f)
                {
                    AddIssue(issues, "ERROR", "FLOATING_OBJECT", path, new Vector3(b.center.x, b.min.y, b.center.z), gap,
                        $"Object floats {gap:F2}m above ground/support (minY={b.min.y:F2}m, supportY={supportY:F2}m).");
                }
                else if (gap > 0.05f)
                {
                    AddIssue(issues, "WARN", "SLIGHT_FLOAT", path, new Vector3(b.center.x, b.min.y, b.center.z), gap,
                        $"Object has {gap * 100f:F1}cm vertical gap above support.");
                }
            }

            // D. Foliage / Rock clipping roads or building footprints
            bool isFoliageOrRock = IsFoliageOrRockName(lowName, lowPath);
            if (isFoliageOrRock && (roads.Count > 0 || buildings.Count > 0))
            {
                Vector2 pt = new Vector2(b.center.x, b.center.z);
                float radius = Mathf.Min(b.extents.x, b.extents.z);
                bool isTree = lowName.Contains("tree") || lowName.Contains("maple") || lowName.Contains("peach") || lowName.Contains("cherry") || lowName.Contains("grove") || lowName.Contains("sapling") || lowName.Contains("mother");
                if (isTree || lowName.Contains("rock") || lowName.Contains("boulder"))
                {
                    foreach (var rd in roads)
                    {
                        float dist = PointToSegmentDist(pt, rd.a, rd.b);
                        if (dist < rd.halfWidth * 0.65f)
                        {
                            AddIssue(issues, "ERROR", "FOLIAGE_ON_ROAD", path, b.center, rd.halfWidth - dist,
                                $"Tree/rock sits inside road '{rd.name}' (dist={dist:F2}m < halfW={rd.halfWidth:F2}m).");
                            break;
                        }
                    }
                    foreach (var bld in buildings)
                    {
                        if (PointInsideRotatedBox(pt, bld.center, bld.halfW - 0.15f, bld.halfD - 0.15f, bld.yawDeg))
                        {
                            AddIssue(issues, "ERROR", "FOLIAGE_IN_BUILDING", path, b.center, radius,
                                $"Tree/rock clips inside building footprint '{bld.id}'.");
                            break;
                        }
                    }
                }
            }
        }

        // 6. Wall & Fence Chain Seam Continuity Check
        CheckWallAndFenceSeams(scene, issues);

        // 7. Steep Bare Terrain & Shoreline Stair-Step Check
        float steepBarePct = CheckTerrainSlopeAndCoast(terrains, waterY, allRenderers, issues);

        // Build compact summary
        int errCount = issues.Count(i => i.severity == "ERROR");
        int warnCount = issues.Count(i => i.severity == "WARN");
        var byType = issues
            .GroupBy(i => new { i.code, i.severity })
            .OrderByDescending(g => g.Key.severity == "ERROR")
            .ThenByDescending(g => g.Count())
            .Select(g => new GeoQaTypeCount { code = g.Key.code, severity = g.Key.severity, count = g.Count() })
            .ToArray();

        var topIssues = issues
            .OrderByDescending(i => i.severity == "ERROR")
            .ThenByDescending(i => i.measuredMeters)
            .Take(MaxReportedIssues)
            .ToArray();

        var report = new GeoQaReport
        {
            sceneName = scene.name,
            scenePath = scene.path,
            catalogUsed = usedCatalog,
            passed = errCount == 0,
            errorCount = errCount,
            warningCount = warnCount,
            checkedObjects = placedEntities.Count,
            directSourcePrefabInstances = directSourceCount,
            aiGeneratedPrefabInstances = aiGenCount,
            missingPrefabCount = missingPrefabCount,
            pinkOrMissingShaderCount = pinkCount,
            steepBareTerrainPct = (float)Math.Round(steepBarePct, 2),
            issuesByType = byType,
            topIssues = topIssues
        };

        return JsonConvert.SerializeObject(report, Formatting.Indented);
    }

    private static List<GameObject> CollectLogicalEntities(
        Scene scene,
        ref int directSourceCount,
        ref int aiGenCount,
        ref int missingPrefabCount,
        List<GeoQaIssue> issues)
    {
        var result = new List<GameObject>();
        var visited = new HashSet<GameObject>();
        int localDirect = 0;
        int localAiGen = 0;
        int localMissing = 0;

        void Walk(Transform t)
        {
            if (t == null || !t.gameObject.activeInHierarchy) return;
            var go = t.gameObject;
            if (visited.Contains(go)) return;

            var pat = PrefabUtility.GetPrefabAssetType(go);
            if (pat == PrefabAssetType.MissingAsset)
            {
                localMissing++;
                AddIssue(issues, "ERROR", "MISSING_PREFAB_ASSET", GetHierarchyPath(t), t.position, 0f, "Missing prefab reference in scene.");
            }

            if (PrefabUtility.IsAnyPrefabInstanceRoot(go))
            {
                string srcPath = PrefabUtility.GetPrefabAssetPathOfNearestInstanceRoot(go) ?? "";
                if (srcPath.StartsWith("Assets/_AI_Generated/", StringComparison.OrdinalIgnoreCase))
                    localAiGen++;
                else if (!string.IsNullOrEmpty(srcPath))
                    localDirect++;

                result.Add(go);
                MarkSubtreeVisited(go, visited);
                return;
            }

            // Treat leaf mesh objects or Slot_* wrappers containing procedural meshes (not containing prefab children) as logical entities
            bool hasPrefabChild = false;
            for (int i = 0; i < t.childCount; i++)
            {
                if (HasAnyPrefabInSubtree(t.GetChild(i))) { hasPrefabChild = true; break; }
            }

            var r = go.GetComponent<Renderer>();
            if (r != null && !hasPrefabChild)
            {
                result.Add(go);
                MarkSubtreeVisited(go, visited);
                return;
            }

            for (int i = 0; i < t.childCount; i++)
            {
                Walk(t.GetChild(i));
            }
        }

        foreach (var root in scene.GetRootGameObjects())
        {
            Walk(root.transform);
        }
        directSourceCount = localDirect;
        aiGenCount = localAiGen;
        missingPrefabCount = localMissing;
        return result;
    }

    private static bool HasAnyPrefabInSubtree(Transform t)
    {
        if (PrefabUtility.IsAnyPrefabInstanceRoot(t.gameObject)) return true;
        for (int i = 0; i < t.childCount; i++)
            if (HasAnyPrefabInSubtree(t.GetChild(i))) return true;
        return false;
    }

    private static void MarkSubtreeVisited(GameObject go, HashSet<GameObject> visited)
    {
        visited.Add(go);
        foreach (Transform c in go.transform) MarkSubtreeVisited(c.gameObject, visited);
    }

    private static void CheckWallAndFenceSeams(Scene scene, List<GeoQaIssue> issues)
    {
        foreach (var root in scene.GetRootGameObjects())
        {
            CheckWallContainersRecursive(root.transform, issues);
        }
    }

    private static void CheckWallContainersRecursive(Transform t, List<GeoQaIssue> issues)
    {
        if (!t.gameObject.activeInHierarchy) return;
        string low = t.name.ToLowerInvariant();
        bool isWallOrFenceRun = (low.Contains("wall") || low.Contains("fence") || low.Contains("edge"))
            && !low.Contains("walls") && !low.Contains("fences")
            && t.childCount >= 2;

        if (isWallOrFenceRun)
        {
            var segBounds = new List<(string name, Bounds b, bool isGate)>();
            for (int i = 0; i < t.childCount; i++)
            {
                var c = t.GetChild(i).gameObject;
                if (!c.activeInHierarchy) continue;
                string clow = c.name.ToLowerInvariant();
                if (clow.Contains("tree") || clow.Contains("bush") || clow.Contains("flower") || clow.Contains("grass") || clow.Contains("prop") || clow.Contains("jar") || clow.Contains("rock"))
                    continue;
                if (TryGetEntityBounds(c, out Bounds b))
                {
                    segBounds.Add((c.name, b, clow.Contains("gate") || clow.Contains("door")));
                }
            }

            if (segBounds.Count >= 2)
            {
                for (int i = 0; i < segBounds.Count; i++)
                {
                    float minGap = float.MaxValue;
                    for (int j = 0; j < segBounds.Count; j++)
                    {
                        if (i == j) continue;
                        float g = HorizontalBoundsGap(segBounds[i].b, segBounds[j].b);
                        if (g < minGap) minGap = g;
                    }
                    if (minGap > 0.25f && minGap < 2.2f)
                    {
                        string code = low.Contains("fence") ? "FENCE_SEAM_GAP" : "WALL_SEAM_GAP";
                        AddIssue(issues, "WARN", code, $"{GetHierarchyPath(t)}/{segBounds[i].name}", segBounds[i].b.center, minGap,
                            $"Segment has {minGap:F2}m horizontal gap to nearest neighbor in '{t.name}'.");
                    }
                }
            }
            return;
        }

        for (int i = 0; i < t.childCount; i++)
            CheckWallContainersRecursive(t.GetChild(i), issues);
    }

    private static float CheckTerrainSlopeAndCoast(Terrain[] terrains, float? waterY, Renderer[] renderers, List<GeoQaIssue> issues)
    {
        if (terrains.Length == 0) return 0f;

        // Collect 3D cover boxes (rocks, cliff proxies, walls, quays, docks, stairs, buildings) that legitimately hide steep slopes.
        // Cliff/terrace/retaining-wall proxies (including Stage 1 GB_Cliff* risers) get extra horizontal cover margin so Stage 1
        // agents preserve crisp 2-4m cliff drops instead of flattening cliffs into 16-20m ramps just to avoid bare-slope warnings.
        var coverBoxes = new List<Bounds>();
        foreach (var r in renderers)
        {
            string n = r.gameObject.name.ToLowerInvariant();
            if (n.Contains("water") || n.Contains("lake") || n.Contains("grass") || n.Contains("flower") || n.Contains("tree") || n.Contains("leaf"))
                continue;
            if (r.bounds.size.magnitude >= 1.2f)
            {
                Bounds b = r.bounds;
                if (n.Contains("cliff") || n.Contains("riser") || n.Contains("embankment") || n.Contains("terracewall") || n.Contains("quay") || n.Contains("boulder"))
                    b.Expand(new Vector3(2.4f, 1.2f, 2.4f));
                coverBoxes.Add(b);
            }
        }

        int totalSampled = 0;
        int bareSteep = 0;
        int jaggedCoast = 0;

        foreach (var ter in terrains)
        {
            var td = ter.terrainData;
            Vector3 tpos = ter.transform.position;
            Vector3 tsz = td.size;
            const int step = 4; // sample ~64x64 grid
            int nx = Mathf.Max(16, Mathf.Min(80, Mathf.RoundToInt(tsz.x / step)));
            int nz = Mathf.Max(16, Mathf.Min(80, Mathf.RoundToInt(tsz.z / step)));

            for (int iz = 1; iz < nz - 1; iz++)
            {
                float nzNorm = (iz + 0.5f) / nz;
                for (int ix = 1; ix < nx - 1; ix++)
                {
                    float nxNorm = (ix + 0.5f) / nx;
                    float wx = tpos.x + nxNorm * tsz.x;
                    float wz = tpos.z + nzNorm * tsz.z;
                    float wy = ter.SampleHeight(new Vector3(wx, 0f, wz)) + tpos.y;

                    if (waterY.HasValue && wy < waterY.Value - 0.15f)
                        continue;

                    totalSampled++;
                    float slope = td.GetSteepness(nxNorm, nzNorm);
                    if (slope > 50f)
                    {
                        Vector3 p = new Vector3(wx, wy, wz);
                        bool covered = false;
                        foreach (var cb in coverBoxes)
                        {
                            if (p.x >= cb.min.x - 1.2f && p.x <= cb.max.x + 1.2f &&
                                p.z >= cb.min.z - 1.2f && p.z <= cb.max.z + 1.2f &&
                                p.y >= cb.min.y - 1.5f && p.y <= cb.max.y + 1.5f)
                            {
                                covered = true;
                                break;
                            }
                        }
                        if (!covered)
                        {
                            bareSteep++;
                            if (bareSteep <= 3)
                            {
                                AddIssue(issues, "WARN", "STEEP_BARE_TERRAIN", ter.name, p, slope,
                                    $"Bare exposed terrain slope {slope:F1} deg (> 50 deg) causes vertical UV stretching.");
                            }
                        }
                    }

                    // Detect sharp cliff-like coastline drop right at water edge
                    if (waterY.HasValue && Mathf.Abs(wy - waterY.Value) <= 0.35f && slope > 42f)
                    {
                        jaggedCoast++;
                    }
                }
            }
        }

        if (jaggedCoast > 12)
        {
            AddIssue(issues, "WARN", "STEEP_OR_JAGGED_COASTLINE", terrains[0].name, terrains[0].transform.position, jaggedCoast,
                $"Detected {jaggedCoast} steep shoreline samples (> 42 deg right at water edge). Apply multi-pass coastline smoothing.");
        }

        return totalSampled > 0 ? (100f * bareSteep / totalSampled) : 0f;
    }

    private static float ComputeSupportHeight(Terrain[] terrains, List<SupportSurface> supports, Bounds b, Transform self)
    {
        float best = SampleTerrainAt(terrains, b.center.x, b.center.z);
        // Check footprint corners too (for slopes, take minimum terrain corner so building skirt grounding isn't falsely flagged)
        float c1 = SampleTerrainAt(terrains, b.min.x + 0.1f, b.min.z + 0.1f);
        float c2 = SampleTerrainAt(terrains, b.max.x - 0.1f, b.max.z - 0.1f);
        best = Mathf.Max(best, Mathf.Min(c1, c2));

        foreach (var s in supports)
        {
            if (b.center.x >= s.bounds.min.x - 0.15f && b.center.x <= s.bounds.max.x + 0.15f &&
                b.center.z >= s.bounds.min.z - 0.15f && b.center.z <= s.bounds.max.z + 0.15f)
            {
                if (s.bounds.max.y <= b.min.y + 0.35f && s.bounds.max.y > best)
                {
                    best = s.bounds.max.y;
                }
            }
        }
        return best;
    }

    private static float SampleTerrainAt(Terrain[] terrains, float wx, float wz)
    {
        float best = float.MinValue;
        foreach (var t in terrains)
        {
            Vector3 tp = t.transform.position;
            Vector3 sz = t.terrainData.size;
            if (wx >= tp.x && wx <= tp.x + sz.x && wz >= tp.z && wz <= tp.z + sz.z)
            {
                float h = t.SampleHeight(new Vector3(wx, 0f, wz)) + tp.y;
                if (h > best) best = h;
            }
        }
        return best == float.MinValue ? 0f : best;
    }

    private static float SampleMaxTerrainOverFootprint(Terrain[] terrains, Bounds b)
    {
        float mx = SampleTerrainAt(terrains, b.center.x, b.center.z);
        float[] xs = { b.min.x, b.center.x, b.max.x };
        float[] zs = { b.min.z, b.center.z, b.max.z };
        foreach (float x in xs)
            foreach (float z in zs)
                mx = Mathf.Max(mx, SampleTerrainAt(terrains, x, z));
        return mx;
    }

    private static void SampleMinMaxTerrainAroundBounds(Terrain[] terrains, Bounds b, out float minY, out float maxY)
    {
        minY = float.MaxValue;
        maxY = float.MinValue;
        float pad = 0.6f;
        float[] xs = { b.min.x - pad, b.center.x, b.max.x + pad };
        float[] zs = { b.min.z - pad, b.center.z, b.max.z + pad };
        foreach (float x in xs)
        {
            foreach (float z in zs)
            {
                float h = SampleTerrainAt(terrains, x, z);
                if (h < minY) minY = h;
                if (h > maxY) maxY = h;
            }
        }
    }

    private static void ParseCatalog(string fullPath, ref float? waterY, List<RoadSeg> roads, List<BuildingFootprint> buildings)
    {
        try
        {
            var root = JObject.Parse(File.ReadAllText(fullPath));
            if (root["lakeWaterY"] != null) waterY = root["lakeWaterY"].Value<float>();
            else if (root["waterY"] != null) waterY = root["waterY"].Value<float>();

            if (root["roads"] is JArray rArr)
            {
                foreach (var item in rArr)
                {
                    float w = item["width"]?.Value<float>() ?? 4.0f;
                    string nm = item["id"]?.Value<string>() ?? item["name"]?.Value<string>() ?? "road";
                    if (item["points"] is JArray pts && pts.Count >= 2)
                    {
                        for (int i = 0; i < pts.Count - 1; i++)
                        {
                            var a = new Vector2(pts[i][0].Value<float>(), pts[i][1].Value<float>());
                            var b = new Vector2(pts[i + 1][0].Value<float>(), pts[i + 1][1].Value<float>());
                            roads.Add(new RoadSeg { a = a, b = b, halfWidth = w * 0.5f, name = nm });
                        }
                    }
                    else if (item["ax"] != null && item["bx"] != null)
                    {
                        roads.Add(new RoadSeg
                        {
                            a = new Vector2(item["ax"].Value<float>(), item["az"].Value<float>()),
                            b = new Vector2(item["bx"].Value<float>(), item["bz"].Value<float>()),
                            halfWidth = w * 0.5f,
                            name = nm
                        });
                    }
                }
            }

            if (root["buildings"] is JArray bArr)
            {
                foreach (var item in bArr)
                {
                    if (item["x"] == null || item["z"] == null) continue;
                    buildings.Add(new BuildingFootprint
                    {
                        id = item["id"]?.Value<string>() ?? "building",
                        center = new Vector2(item["x"].Value<float>(), item["z"].Value<float>()),
                        halfW = (item["width"]?.Value<float>() ?? 4f) * 0.5f,
                        halfD = (item["depth"]?.Value<float>() ?? 4f) * 0.5f,
                        yawDeg = item["yawDeg"]?.Value<float>() ?? 0f
                    });
                }
            }
        }
        catch (Exception ex)
        {
            Debug.LogWarning($"[VerifySceneGeometry] Failed to parse catalog '{fullPath}': {ex.Message}");
        }
    }

    private static bool TryGetEntityBounds(GameObject go, out Bounds combined)
    {
        combined = new Bounds();
        bool init = false;
        foreach (var r in go.GetComponentsInChildren<Renderer>(false))
        {
            if (!r.enabled || !r.gameObject.activeInHierarchy) continue;
            if (!init) { combined = r.bounds; init = true; }
            else combined.Encapsulate(r.bounds);
        }
        return init;
    }

    private static float HorizontalBoundsGap(Bounds a, Bounds b)
    {
        float dx = Mathf.Max(0f, Mathf.Max(a.min.x - b.max.x, b.min.x - a.max.x));
        float dz = Mathf.Max(0f, Mathf.Max(a.min.z - b.max.z, b.min.z - a.max.z));
        return Mathf.Sqrt(dx * dx + dz * dz);
    }

    private static float PointToSegmentDist(Vector2 p, Vector2 a, Vector2 b)
    {
        Vector2 ab = b - a;
        float len2 = ab.sqrMagnitude;
        if (len2 < 1e-6f) return Vector2.Distance(p, a);
        float t = Mathf.Clamp01(Vector2.Dot(p - a, ab) / len2);
        return Vector2.Distance(p, a + ab * t);
    }

    private static bool PointInsideRotatedBox(Vector2 p, Vector2 c, float hw, float hd, float yawDeg)
    {
        if (hw <= 0f || hd <= 0f) return false;
        Vector2 d = p - c;
        float rad = -yawDeg * Mathf.Deg2Rad;
        float cos = Mathf.Cos(rad);
        float sin = Mathf.Sin(rad);
        float lx = d.x * cos - d.y * sin;
        float lz = d.x * sin + d.y * cos;
        return Mathf.Abs(lx) <= hw && Mathf.Abs(lz) <= hd;
    }

    private static bool IsSupportSurfaceName(string s) =>
        s.Contains("plaza") || s.Contains("courtyard") || s.Contains("forecourt") || s.Contains("plinth") ||
        s.Contains("paving") || s.Contains("floor") || s.Contains("apron") || s.Contains("bridge") ||
        s.Contains("stair") || s.Contains("medallion") || s.Contains("dock") || s.Contains("pier");

    private static bool IsIgnoredForGrounding(string name, string path) =>
        name.Contains("water") || name.Contains("lake") || name.Contains("pond") || name.Contains("camera") ||
        name.Contains("light") || name.Contains("terrain") || name.Contains("volume") || name.Contains("sky") ||
        name.Contains("mist") || name.Contains("fog") || name.Contains("cloud") || name.Contains("vfx") ||
        name.Contains("plaza") || name.Contains("courtyard") || name.Contains("forecourt") || name.Contains("medallion") ||
        path.Contains("/plazas/") || path.Contains("/water/") || path.Contains("lighting_volumes") || path.Contains("valleymist") ||
        name.Contains("ref_human");

    private static bool IsBoatName(string s) =>
        s.Contains("boat") || s.Contains("sampan") || s.Contains("ferry") || s.Contains("skiff");

    private static bool IsDockName(string s) =>
        (s.Contains("dock") || s.Contains("pier") || s.Contains("wharf") || s.Contains("quay"))
        && !s.Contains("log") && !s.Contains("prop") && !s.Contains("crate") && !s.Contains("barrel") && !s.Contains("boat");

    private static bool IsElevatedAttachment(string name, string path) =>
        name.Contains("lantern") || name.Contains("sign") || name.Contains("banner") || name.Contains("flag") ||
        name.Contains("smoke") || name.Contains("particle") || name.Contains("roof") || name.Contains("eave") ||
        name.Contains("plaque") || name.Contains("bridge") || path.Contains("/overhead/");

    private static bool IsFoliageOrRockName(string name, string path) =>
        name.Contains("tree") || name.Contains("maple") || name.Contains("peach") || name.Contains("cherry") ||
        name.Contains("grove") || name.Contains("sapling") || name.Contains("bush") || name.Contains("shrub") ||
        name.Contains("rock") || name.Contains("boulder") || path.Contains("/foliage/") || path.Contains("/trees/");

    private static void AddIssue(List<GeoQaIssue> issues, string sev, string code, string objPath, Vector3 pos, float measured, string msg)
    {
        issues.Add(new GeoQaIssue
        {
            severity = sev,
            code = code,
            objectPath = objPath,
            x = (float)Math.Round(pos.x, 2),
            y = (float)Math.Round(pos.y, 2),
            z = (float)Math.Round(pos.z, 2),
            measuredMeters = (float)Math.Round(measured, 3),
            message = msg
        });
    }

    private static string GetHierarchyPath(Transform t)
    {
        var parts = new Stack<string>();
        while (t != null) { parts.Push(t.name); t = t.parent; }
        return string.Join("/", parts);
    }

    private static T[] FindAll<T>() where T : UnityEngine.Object
    {
#if UNITY_6000_7_OR_NEWER
        return UnityEngine.Object.FindObjectsByType<T>();
#else
        return UnityEngine.Object.FindObjectsByType<T>(FindObjectsSortMode.None);
#endif
    }

    private static string ResolveProjectPath(string relOrAbs)
    {
        if (Path.IsPathRooted(relOrAbs)) return relOrAbs;
        string projectRoot = Directory.GetParent(Application.dataPath).FullName;
        return Path.Combine(projectRoot, relOrAbs);
    }
}

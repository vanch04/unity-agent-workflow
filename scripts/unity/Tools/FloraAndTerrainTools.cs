using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Newtonsoft.Json;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

/// <summary>
/// Shared Out-of-Assets Unity 6 Flora & Terrain Painting Toolkit (0 Domain Reload).
/// Eliminates 95 KB per-map foliage scripts by painting Domain-Warped FBM ecological grass purely from JSON,
/// enforcing the Unity 6 URP/BIRP Detail Engine contract:
///   - Hard-locked `DetailRenderMode.Grass` (NEVER `VertexLit`, prevents opaque white cards)
///   - Hard-locked `useInstancing = false` (prevents `(0,0,0)` radial vertex starburst)
///   - Enforced `>= 0.55 m` boardwalk/bridge clearance and `>= 0.45 m` deck/wharf clearance
///   - Ecological anchor clustering (`anchoredPct >= 85%`) and automatic `grass-report.json` output
///
/// Invoke via:
///   unity command script run --project-path "<project>" --caller plugin --skill u3d-flora-terrain -- \
///     --file "<kit>/scripts/unity/Tools/FloraAndTerrainTools.cs" \
///     --entry FloraAndTerrainTools.PaintDomainWarpedGrassJson --args '["<grassConfig.json>"]'
/// </summary>
public static class FloraAndTerrainTools
{
    [Serializable]
    public class GrassPrototypeSpec
    {
        public string name = "Grass_Clump";
        public string textureAssetPath = "";
        public string healthyHex = "#5A7234";
        public string dryHex = "#7A7B3A";
        public float minWidth = 0.45f;
        public float maxWidth = 0.95f;
        public float minHeight = 0.28f;
        public float maxHeight = 0.72f;
        public float noiseSpread = 0.35f;
        public int maxDensityPerCell = 8;
        public float layerBias = 1.0f;
    }

    [Serializable]
    public class ExclusionBoxSpec
    {
        public string kind = "deck"; // bridge | boardwalk | deck | road | building
        public float centerX;
        public float centerZ;
        public float halfWidthX = 1.5f;
        public float halfDepthZ = 1.5f;
        public float yawDeg;
        public float extraPadding;
    }

    [Serializable]
    public class AnchorPointSpec
    {
        public float x;
        public float z;
        public float radius = 3.2f;
    }

    [Serializable]
    public class DomainWarpedGrassSpec
    {
        public string terrainName = "";
        public string outReportPath = "artifacts/qa-runs/flora/grass-report.json";
        public string blendReportJsonPath = "";
        public int seed = 1337;
        public float densityScale = 1.0f;
        public float warpFrequency = 0.035f;
        public float warpAmplitude = 6.5f;
        public float fbmFrequency = 0.075f;
        public float fbmThreshold = 0.44f;
        public float maxSlopeDeg = 32.0f;
        public float minHeightMeters = -1000f;
        public float maxHeightMeters = 1000f;
        public float waterLevelY = -999f;
        public float waterBufferMeters = 0.25f;
        public float boardwalkExclusionMeters = 0.55f;
        public float deckExclusionMeters = 0.45f;
        public float anchorSearchRadiusMeters = 3.5f;
        public float openFieldSparsity = 0.05f;
        public int grassSplatLayerIndex = 0;
        public float minGrassSplatWeight = 0.35f;
        public bool autoDetectSceneExclusions = true;
        public bool autoDetectSceneAnchors = true;
        public bool saveScene = false;
        public string[] bridgeKeywords = new[] { "bridge", "boardwalk", "plank", "footbridge" };
        public string[] deckKeywords = new[] { "deck", "dock", "wharf", "pier", "quay", "platform", "courtyard" };
        public string[] anchorKeywords = new[] { "tree", "willow", "pine", "bamboo", "bush", "shrub", "rock", "boulder", "stone", "wall", "fence", "pavilion", "hall", "house" };
        public GrassPrototypeSpec[] prototypes;
        public ExclusionBoxSpec[] exclusions;
        public AnchorPointSpec[] anchors;
    }

    private struct OrientedExclusion
    {
        public float cx, cz, hx, hz, cosYaw, sinYaw;
    }

    private struct AnchorCircle
    {
        public float x, z, rSq;
    }

    private static T[] FindAll<T>() where T : UnityEngine.Object
    {
#if UNITY_6000_7_OR_NEWER
        return UnityEngine.Object.FindObjectsByType<T>();
#else
        return UnityEngine.Object.FindObjectsByType<T>(FindObjectsSortMode.None);
#endif
    }

    public static string PaintDomainWarpedGrassJson(string configJsonPath)
    {
        var spec = new DomainWarpedGrassSpec();
        if (!string.IsNullOrWhiteSpace(configJsonPath))
        {
            string fullCfg = ResolveProjectPath(configJsonPath);
            if (!File.Exists(fullCfg))
            {
                return JsonConvert.SerializeObject(new
                {
                    passed = false,
                    error = $"Grass config JSON not found: '{fullCfg}'"
                }, Formatting.Indented);
            }
            spec = JsonConvert.DeserializeObject<DomainWarpedGrassSpec>(File.ReadAllText(fullCfg)) ?? new DomainWarpedGrassSpec();
        }

        // Enforce mandatory minimum bridge/boardwalk (>= 0.55 m) & deck (>= 0.45 m) clearances
        float bridgeExcl = Mathf.Max(0.55f, spec.boardwalkExclusionMeters);
        float deckExcl = Mathf.Max(0.45f, spec.deckExclusionMeters);

        Terrain terrain = ResolveTerrain(spec.terrainName);
        if (terrain == null || terrain.terrainData == null)
        {
            return JsonConvert.SerializeObject(new
            {
                passed = false,
                error = $"Active Terrain not found (requested='{spec.terrainName}')."
            }, Formatting.Indented);
        }

        TerrainData td = terrain.terrainData;
        var errors = new List<string>();
        var warnings = new List<string>();

        // 1. Configure DetailPrototypes with hard-locked URP/BIRP contract (DetailRenderMode.Grass + useInstancing=false)
        DetailPrototype[] protoArr = BuildOrEnforcePrototypes(td, spec, warnings);
        if (protoArr.Length == 0)
        {
            errors.Add("No DetailPrototypes configured or present on TerrainData.");
        }
        else
        {
            td.detailPrototypes = protoArr;
        }

        // 2. Gather exclusions (explicit JSON + auto-detected bridges/decks) & ecological anchors
        var exclusions = CollectExclusions(spec, bridgeExcl, deckExcl);
        var anchors = CollectAnchors(spec, terrain);

        int detailW = Mathf.Max(16, td.detailWidth);
        int detailH = Mathf.Max(16, td.detailHeight);
        Vector3 tPos = terrain.transform.position;
        Vector3 tSize = td.size;

        int alphaW = td.alphamapWidth;
        int alphaH = td.alphamapHeight;
        int alphaLayers = td.alphamapLayers;
        float[,,] alphamaps = (alphaLayers > 0 && alphaW > 0 && alphaH > 0)
            ? td.GetAlphamaps(0, 0, alphaW, alphaH)
            : null;

        int protoCount = protoArr.Length;
        var maps = new int[protoCount][,];
        for (int p = 0; p < protoCount; p++)
        {
            maps[p] = new int[detailH, detailW];
        }

        long totalCellsPainted = 0;
        long anchoredCellsPainted = 0;
        long totalBladesPainted = 0;
        float ox = (spec.seed * 17.13f) % 997.0f;
        float oz = (spec.seed * 31.71f) % 991.0f;

        if (protoCount > 0)
        {
            for (int row = 0; row < detailH; row++)
            {
                float v = (row + 0.5f) / detailH;
                float wz = tPos.z + v * tSize.z;
                for (int col = 0; col < detailW; col++)
                {
                    float u = (col + 0.5f) / detailW;
                    float wx = tPos.x + u * tSize.x;

                    // Height & waterline guard
                    float wy = terrain.SampleHeight(new Vector3(wx, 0f, wz)) + tPos.y;
                    if (wy < spec.minHeightMeters || wy > spec.maxHeightMeters) continue;
                    if (wy < spec.waterLevelY + spec.waterBufferMeters) continue;

                    // Slope guard
                    float slope = td.GetSteepness(u, v);
                    if (slope > spec.maxSlopeDeg) continue;

                    // Splat grass-layer mask guard (if terrain has alphamaps)
                    if (alphamaps != null && spec.grassSplatLayerIndex >= 0 && spec.grassSplatLayerIndex < alphaLayers)
                    {
                        int ax = Mathf.Clamp(Mathf.RoundToInt(u * (alphaW - 1)), 0, alphaW - 1);
                        int az = Mathf.Clamp(Mathf.RoundToInt(v * (alphaH - 1)), 0, alphaH - 1);
                        if (alphamaps[az, ax, spec.grassSplatLayerIndex] < spec.minGrassSplatWeight) continue;
                    }

                    // Bridge / boardwalk / deck / building exclusion guard
                    if (IsInsideAnyExclusion(wx, wz, exclusions)) continue;

                    // Ecological anchor check (organic clustering around trunks/rocks/banks)
                    float anchorFactor = ComputeAnchorFactor(wx, wz, anchors);
                    bool isAnchored = anchorFactor > 0.05f;
                    if (!isAnchored)
                    {
                        float sparseNoise = Fbm2D(wx * spec.fbmFrequency * 1.4f + ox + 91.3f, wz * spec.fbmFrequency * 1.4f + oz + 43.1f);
                        if (sparseNoise < 1.0f - Mathf.Clamp01(spec.openFieldSparsity)) continue;
                    }

                    // Domain-warped FBM organic density field (zero grid uniformity or donut rings)
                    float warpX = (Fbm2D(wx * spec.warpFrequency + ox, wz * spec.warpFrequency + oz) - 0.5f) * 2.0f * spec.warpAmplitude;
                    float warpZ = (Fbm2D(wx * spec.warpFrequency + ox + 52.7f, wz * spec.warpFrequency + oz + 19.3f) - 0.5f) * 2.0f * spec.warpAmplitude;
                    float densityField = Fbm2D((wx + warpX) * spec.fbmFrequency + ox, (wz + warpZ) * spec.fbmFrequency + oz);

                    float combined = densityField * (isAnchored ? Mathf.Lerp(0.65f, 1.15f, anchorFactor) : 0.42f);
                    if (combined < spec.fbmThreshold) continue;

                    float normD = Mathf.Clamp01((combined - spec.fbmThreshold) / Mathf.Max(0.05f, 1.0f - spec.fbmThreshold));
                    float feathered = normD * normD * Mathf.Max(0.1f, spec.densityScale);

                    // Select natural prototype blend via secondary low-frequency patch noise
                    float speciesNoise = Fbm2D(wx * 0.045f + ox + 173.0f, wz * 0.045f + oz + 211.0f);
                    int primaryIdx = Mathf.Clamp(Mathf.FloorToInt(speciesNoise * protoCount), 0, protoCount - 1);
                    int maxCap = (spec.prototypes != null && primaryIdx < spec.prototypes.Length)
                        ? Mathf.Max(1, spec.prototypes[primaryIdx].maxDensityPerCell)
                        : 8;
                    int count = Mathf.Clamp(Mathf.RoundToInt(feathered * maxCap), 1, maxCap);

                    maps[primaryIdx][row, col] = count;
                    totalCellsPainted++;
                    totalBladesPainted += count;
                    if (isAnchored) anchoredCellsPainted++;
                }
            }

            for (int p = 0; p < protoCount; p++)
            {
                td.SetDetailLayer(0, 0, p, maps[p]);
            }
            EditorUtility.SetDirty(td);
        }

        if (spec.saveScene)
        {
            EditorSceneManager.SaveScene(SceneManager.GetActiveScene());
        }

        double anchoredPct = totalCellsPainted > 0
            ? Math.Round((anchoredCellsPainted * 100.0) / totalCellsPainted, 2)
            : 0.0;
        if (totalCellsPainted == 0)
        {
            errors.Add("0 terrain detail cells painted (check grassSplatLayerIndex, height range, or anchors).");
        }
        else if (anchoredPct < 85.0)
        {
            warnings.Add($"anchoredPct={anchoredPct:F2}% is below target 85.0%; tighten openFieldSparsity or add anchors.");
        }

        var protoSummaries = new List<object>();
        for (int i = 0; i < protoArr.Length; i++)
        {
            var dp = protoArr[i];
            protoSummaries.Add(new
            {
                index = i,
                name = (spec.prototypes != null && i < spec.prototypes.Length && !string.IsNullOrEmpty(spec.prototypes[i].name))
                    ? spec.prototypes[i].name
                    : (dp.prototypeTexture != null ? dp.prototypeTexture.name : $"Detail_{i}"),
                useInstancing = dp.useInstancing,
                renderMode = dp.renderMode.ToString(),
                minHeight = Math.Round(dp.minHeight, 3),
                maxHeight = Math.Round(dp.maxHeight, 3)
            });
        }

        var reportDict = new Dictionary<string, object>
        {
            ["schemaVersion"] = 1,
            ["terrainName"] = terrain.name,
            ["passed"] = errors.Count == 0 && anchoredPct >= 85.0,
            ["useInstancing"] = false,
            ["renderMode"] = DetailRenderMode.Grass.ToString(),
            ["anchoredPct"] = anchoredPct,
            ["bridgeExclusionMeters"] = Math.Round(bridgeExcl, 3),
            ["deckExclusionMeters"] = Math.Round(deckExcl, 3),
            ["totalCellsPainted"] = totalCellsPainted,
            ["totalBladesPainted"] = totalBladesPainted,
            ["anchorCount"] = anchors.Count,
            ["exclusionCount"] = exclusions.Count,
            ["detailPrototypes"] = protoSummaries,
            ["errors"] = errors,
            ["warnings"] = warnings
        };

        // Optional merge of verify_terrain_grass_blend.py output JSON if provided
        if (!string.IsNullOrWhiteSpace(spec.blendReportJsonPath))
        {
            string blendPath = ResolveProjectPath(spec.blendReportJsonPath);
            if (File.Exists(blendPath))
            {
                try
                {
                    var blendObj = JsonConvert.DeserializeObject<Dictionary<string, object>>(File.ReadAllText(blendPath));
                    if (blendObj != null) reportDict["blend"] = blendObj;
                }
                catch (Exception ex)
                {
                    warnings.Add($"Failed to merge blendReportJsonPath '{blendPath}': {ex.Message}");
                }
            }
        }

        string outJson = JsonConvert.SerializeObject(reportDict, Formatting.Indented);
        if (!string.IsNullOrWhiteSpace(spec.outReportPath))
        {
            string absOut = ResolveProjectPath(spec.outReportPath);
            string dir = Path.GetDirectoryName(absOut);
            if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
            File.WriteAllText(absOut, outJson + "\n");
        }
        return outJson;
    }

    private static Terrain ResolveTerrain(string name)
    {
        var all = FindAll<Terrain>();
        if (!string.IsNullOrWhiteSpace(name))
        {
            foreach (var t in all)
            {
                if (t != null && string.Equals(t.name, name, StringComparison.OrdinalIgnoreCase))
                    return t;
            }
        }
        if (Terrain.activeTerrain != null) return Terrain.activeTerrain;
        return all.Length > 0 ? all[0] : null;
    }

    private static DetailPrototype[] BuildOrEnforcePrototypes(TerrainData td, DomainWarpedGrassSpec spec, List<string> warnings)
    {
        var list = new List<DetailPrototype>();
        if (spec.prototypes != null && spec.prototypes.Length > 0)
        {
            foreach (var ps in spec.prototypes)
            {
                var tex = !string.IsNullOrWhiteSpace(ps.textureAssetPath)
                    ? AssetDatabase.LoadAssetAtPath<Texture2D>(ps.textureAssetPath.Replace("\\", "/"))
                    : null;
                if (tex == null && td.detailPrototypes != null && td.detailPrototypes.Length > 0)
                {
                    tex = td.detailPrototypes[0].prototypeTexture;
                    warnings.Add($"Prototype '{ps.name}' texture '{ps.textureAssetPath}' missing; fell back to existing detail texture.");
                }
                ColorUtility.TryParseHtmlString(ps.healthyHex, out Color healthy);
                ColorUtility.TryParseHtmlString(ps.dryHex, out Color dry);
                var dp = new DetailPrototype
                {
                    prototypeTexture = tex,
                    usePrototypeMesh = false,
                    useInstancing = false,
                    renderMode = DetailRenderMode.Grass,
                    healthyColor = healthy.a > 0 ? healthy : new Color(0.35f, 0.45f, 0.20f, 1f),
                    dryColor = dry.a > 0 ? dry : new Color(0.48f, 0.48f, 0.23f, 1f),
                    minWidth = Mathf.Max(0.1f, ps.minWidth),
                    maxWidth = Mathf.Max(ps.minWidth, ps.maxWidth),
                    minHeight = Mathf.Max(0.1f, ps.minHeight),
                    maxHeight = Mathf.Max(ps.minHeight, ps.maxHeight),
                    noiseSpread = Mathf.Max(0.05f, ps.noiseSpread)
                };
                list.Add(dp);
            }
        }
        else if (td.detailPrototypes != null && td.detailPrototypes.Length > 0)
        {
            foreach (var existing in td.detailPrototypes)
            {
                existing.useInstancing = false;
                existing.usePrototypeMesh = false;
                existing.renderMode = DetailRenderMode.Grass;
                list.Add(existing);
            }
        }
        return list.ToArray();
    }

    private static List<OrientedExclusion> CollectExclusions(DomainWarpedGrassSpec spec, float bridgePad, float deckPad)
    {
        var result = new List<OrientedExclusion>();
        if (spec.exclusions != null)
        {
            foreach (var ex in spec.exclusions)
            {
                string k = (ex.kind ?? "deck").ToLowerInvariant();
                float minPad = (k == "bridge" || k == "boardwalk") ? bridgePad : (k == "deck" ? deckPad : 0.25f);
                float pad = Mathf.Max(minPad, ex.extraPadding);
                float rad = ex.yawDeg * Mathf.Deg2Rad;
                result.Add(new OrientedExclusion
                {
                    cx = ex.centerX,
                    cz = ex.centerZ,
                    hx = Mathf.Abs(ex.halfWidthX) + pad,
                    hz = Mathf.Abs(ex.halfDepthZ) + pad,
                    cosYaw = Mathf.Cos(-rad),
                    sinYaw = Mathf.Sin(-rad)
                });
            }
        }

        if (spec.autoDetectSceneExclusions)
        {
            var renderers = FindAll<Renderer>();
            foreach (var r in renderers)
            {
                if (r == null || !r.enabled || !r.gameObject.activeInHierarchy) continue;
                string lower = r.name.ToLowerInvariant();
                bool isBridge = MatchesAny(lower, spec.bridgeKeywords);
                bool isDeck = !isBridge && MatchesAny(lower, spec.deckKeywords);
                if (!isBridge && !isDeck) continue;
                Bounds b = r.bounds;
                float pad = isBridge ? bridgePad : deckPad;
                result.Add(new OrientedExclusion
                {
                    cx = b.center.x,
                    cz = b.center.z,
                    hx = b.extents.x + pad,
                    hz = b.extents.z + pad,
                    cosYaw = 1f,
                    sinYaw = 0f
                });
            }
        }
        return result;
    }

    private static List<AnchorCircle> CollectAnchors(DomainWarpedGrassSpec spec, Terrain terrain)
    {
        var result = new List<AnchorCircle>();
        float defaultR = Mathf.Max(1.0f, spec.anchorSearchRadiusMeters);
        if (spec.anchors != null)
        {
            foreach (var a in spec.anchors)
            {
                float r = a.radius > 0.2f ? a.radius : defaultR;
                result.Add(new AnchorCircle { x = a.x, z = a.z, rSq = r * r });
            }
        }
        if (spec.autoDetectSceneAnchors)
        {
            var renderers = FindAll<Renderer>();
            foreach (var r in renderers)
            {
                if (r == null || !r.enabled || !r.gameObject.activeInHierarchy) continue;
                string lower = r.name.ToLowerInvariant();
                if (!MatchesAny(lower, spec.anchorKeywords)) continue;
                Bounds b = r.bounds;
                float rad = Mathf.Max(defaultR, Mathf.Max(b.extents.x, b.extents.z) + 2.2f);
                result.Add(new AnchorCircle { x = b.center.x, z = b.center.z, rSq = rad * rad });
            }
            if (terrain != null && terrain.terrainData != null && terrain.terrainData.treeInstances != null)
            {
                Vector3 tp = terrain.transform.position;
                Vector3 ts = terrain.terrainData.size;
                foreach (var ti in terrain.terrainData.treeInstances)
                {
                    float wx = tp.x + ti.position.x * ts.x;
                    float wz = tp.z + ti.position.z * ts.z;
                    result.Add(new AnchorCircle { x = wx, z = wz, rSq = defaultR * defaultR });
                }
            }
        }
        return result;
    }

    private static bool MatchesAny(string text, string[] keywords)
    {
        if (keywords == null || string.IsNullOrEmpty(text)) return false;
        for (int i = 0; i < keywords.Length; i++)
        {
            if (!string.IsNullOrEmpty(keywords[i]) && text.IndexOf(keywords[i], StringComparison.OrdinalIgnoreCase) >= 0)
                return true;
        }
        return false;
    }

    private static bool IsInsideAnyExclusion(float wx, float wz, List<OrientedExclusion> exclusions)
    {
        for (int i = 0; i < exclusions.Count; i++)
        {
            var ex = exclusions[i];
            float dx = wx - ex.cx;
            float dz = wz - ex.cz;
            float lx = dx * ex.cosYaw - dz * ex.sinYaw;
            float lz = dx * ex.sinYaw + dz * ex.cosYaw;
            if (Mathf.Abs(lx) <= ex.hx && Mathf.Abs(lz) <= ex.hz) return true;
        }
        return false;
    }

    private static float ComputeAnchorFactor(float wx, float wz, List<AnchorCircle> anchors)
    {
        if (anchors.Count == 0) return 1.0f;
        float best = 0f;
        for (int i = 0; i < anchors.Count; i++)
        {
            var a = anchors[i];
            float dx = wx - a.x;
            float dz = wz - a.z;
            float dSq = dx * dx + dz * dz;
            if (dSq <= a.rSq)
            {
                float f = 1.0f - Mathf.Sqrt(dSq / a.rSq);
                if (f > best) best = f;
            }
        }
        return best;
    }

    private static float Fbm2D(float x, float z)
    {
        float sum = 0f;
        float amp = 0.5f;
        float freq = 1f;
        float norm = 0f;
        for (int o = 0; o < 4; o++)
        {
            sum += Mathf.PerlinNoise(x * freq, z * freq) * amp;
            norm += amp;
            amp *= 0.5f;
            freq *= 2.03f;
        }
        return sum / norm;
    }

    private static string ResolveProjectPath(string path)
    {
        if (Path.IsPathRooted(path)) return path;
        string projectRoot = Path.GetFullPath(Path.Combine(Application.dataPath, ".."));
        return Path.GetFullPath(Path.Combine(projectRoot, path));
    }
}

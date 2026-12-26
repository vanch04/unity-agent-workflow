using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;

/// <summary>
/// Pipeline-Aware Budget & Hygiene Auditor (URP Mobile + BIRP PC/Mobile) kept OUTSIDE Assets/.
/// Auto-detects active Render Pipeline (URP vs BIRP) so BIRP Standard materials are validated
/// accurately on BIRP projects while still rejected on URP projects.
///
/// Run via unity-cli + com.unity.pipeline with zero Domain Reload:
///   unity command script run --project-path <project> --caller plugin --skill u3d-qa-release -- \
///     --file "<kit>/scripts/unity/Checks/AuditMobileBudget.cs" --entry AuditMobileBudget.RunJson
///
///   unity command script run --project-path <project> --caller plugin --skill u3d-qa-release -- \
///     --file "<kit>/scripts/unity/Checks/AuditMobileBudget.cs" --entry AuditMobileBudget.RunWithProfileJson \
///     --args '["auto", 250000, 15000, 2048, 4]'
/// </summary>
[Serializable]
public class AuditGroupBudgetEntry
{
    public string name;
    public int lod0Triangles;
    public int lod1Triangles;
    public int lod2Triangles;
    public int rendererCount;
    public bool hasLodGroup;
    public int lodTierCount;
    public bool lodReductionOk;
    public bool exceedsBuildingLimit;
}

[Serializable]
public class AuditTerrainEntry
{
    public string name;
    public int layerCount;
    public bool singleSplatPassOk;
    public bool drawInstanced;
    public float pixelError;
    public int heightmapResolution;
    public int alphamapResolution;
}

[Serializable]
public class AuditBudgetReportData
{
    public string sceneName;
    public string detectedPipeline;
    public string auditProfile;
    public int maxSceneLod0Tris;
    public int maxSingleAssetTris;
    public int maxTextureSize;
    public int maxTerrainLayers;
    public int totalLod0Triangles;
    public int activeRendererCount;
    public int uniqueMaterialCount;
    public int instancingDisabledMaterialCount;
    public int uniqueTextureCount;
    public int heavyMeshColliderCount;
    public int negativeScaleRendererCount;
    public bool passed;
    public string[] errors;
    public string[] warnings;
    public AuditTerrainEntry[] terrains;
    public AuditGroupBudgetEntry[] topGroups;
}

public static class AuditMobileBudget
{
    private static T[] FindAll<T>() where T : UnityEngine.Object
    {
#if UNITY_6000_7_OR_NEWER
        return UnityEngine.Object.FindObjectsByType<T>();
#else
        return UnityEngine.Object.FindObjectsByType<T>(FindObjectsSortMode.None);
#endif
    }

    public static string RunJson()
    {
        // Default mid-range Mobile 60 FPS ceiling (pipeline-agnostic: URP_Mobile or BIRP_Mobile!).
        return RunWithProfileJson("auto_mobile", 150000, 12000, 2048, 4);
    }

    public static string RunPcJson()
    {
        // Desktop/PC profile (pipeline-agnostic: URP_PC or BIRP_PC).
        return RunWithProfileJson("auto_pc", 500000, 35000, 2048, 8);
    }

    public static string RunWithLimitsJson(int maxSceneLod0Tris, int maxSingleAssetTris, int maxTextureSize)
    {
        return RunWithProfileJson("auto_mobile", maxSceneLod0Tris, maxSingleAssetTris, maxTextureSize, 4);
    }

    public static string RunWithProfileJson(
        string profile,
        int maxSceneLod0Tris,
        int maxSingleAssetTris,
        int maxTextureSize,
        int maxTerrainLayers)
    {
        string detectedPipeline = DetectActivePipeline();
        string effectiveProfile;
        if (string.IsNullOrEmpty(profile) || profile.Equals("auto", StringComparison.OrdinalIgnoreCase) || profile.Equals("auto_mobile", StringComparison.OrdinalIgnoreCase))
            effectiveProfile = detectedPipeline == "BIRP" ? "BIRP_Mobile" : "URP_Mobile";
        else if (profile.Equals("auto_pc", StringComparison.OrdinalIgnoreCase))
            effectiveProfile = detectedPipeline == "BIRP" ? "BIRP_PC" : "URP_PC";
        else
            effectiveProfile = profile;
        bool isUrp = effectiveProfile.StartsWith("URP", StringComparison.OrdinalIgnoreCase);

        var errors = new List<string>();
        var warnings = new List<string>();
        var uniqueMaterials = new HashSet<Material>();
        var uniqueTextures = new HashSet<Texture>();
        var groupStats = new Dictionary<string, (int tris, int renderers, bool hasLod, int maxTiers, int lod1Tris, int lod2Tris)>();
        int instancingDisabledMaterials = 0;
        int heavyMeshColliders = 0;
        int negativeScaleRenderers = 0;

        // Identify renderers that belong ONLY to LOD1/LOD2 so we count LOD0 accurately and track per-group LOD reduction.
        var secondaryLodRenderers = new HashSet<Renderer>();
        var lodGroupMeta = new Dictionary<string, (int maxTiers, int lod1Tris, int lod2Tris)>();
        var lodGroups = FindAll<LODGroup>();
        for (int i = 0; i < lodGroups.Length; i++)
        {
            var lods = lodGroups[i].GetLODs();
            string lgKey = GetLogicalAssetKey(lodGroups[i].transform);
            int lgL1 = 0, lgL2 = 0;
            var lod0Set = new HashSet<Renderer>();
            if (lods.Length > 0 && lods[0].renderers != null)
            {
                for (int r = 0; r < lods[0].renderers.Length; r++)
                {
                    if (lods[0].renderers[r] != null) lod0Set.Add(lods[0].renderers[r]);
                }
            }
            for (int l = 1; l < lods.Length; l++)
            {
                if (lods[l].renderers == null) continue;
                for (int r = 0; r < lods[l].renderers.Length; r++)
                {
                    var rend = lods[l].renderers[r];
                    if (rend == null) continue;
                    int rTris = CountRendererTriangles(rend);
                    if (l == 1) lgL1 += rTris;
                    else if (l == 2) lgL2 += rTris;
                    if (!lod0Set.Contains(rend))
                    {
                        secondaryLodRenderers.Add(rend);
                    }
                }
            }
            if (lodGroupMeta.TryGetValue(lgKey, out var curLg))
                lodGroupMeta[lgKey] = (Mathf.Max(curLg.maxTiers, lods.Length), curLg.lod1Tris + lgL1, curLg.lod2Tris + lgL2);
            else
                lodGroupMeta[lgKey] = (lods.Length, lgL1, lgL2);
        }

        int totalTris = 0;
        int activeRenderers = 0;
        var allRenderers = FindAll<Renderer>();

        for (int i = 0; i < allRenderers.Length; i++)
        {
            var r = allRenderers[i];
            if (!r.enabled || !r.gameObject.activeInHierarchy) continue;
            if (secondaryLodRenderers.Contains(r)) continue;

            Mesh mesh = null;
            if (r is MeshRenderer)
            {
                var mf = r.GetComponent<MeshFilter>();
                if (mf != null) mesh = mf.sharedMesh;
            }
            else if (r is SkinnedMeshRenderer smr)
            {
                mesh = smr.sharedMesh;
            }

            int tris = mesh != null ? CountTriangles(mesh) : 0;
            totalTris += tris;
            activeRenderers++;

            // L-MESH-10: Detect mirrored negative scale on active renderers (use rot Y=180 instead)
            Vector3 ls = r.transform.lossyScale;
            if (ls.x < -1e-4f || ls.y < -1e-4f || ls.z < -1e-4f)
            {
                negativeScaleRenderers++;
                warnings.Add($"Renderer '{r.name}' has negative scale ({ls.x:F2},{ls.y:F2},{ls.z:F2}); prefer positive scale + Y rotation (L-MESH-10).");
            }

            // L-REF-05: Forbid baking Study ground slabs inside Prefabs
            if ((r.name.IndexOf("StudyOnly_Y0_GroundBaseline", StringComparison.OrdinalIgnoreCase) >= 0 ||
                 r.name.IndexOf("PresentationIsland", StringComparison.OrdinalIgnoreCase) >= 0) &&
                PrefabUtility.GetOutermostPrefabInstanceRoot(r.gameObject) != null)
            {
                errors.Add($"Study helper '{r.name}' is baked inside Prefab '{PrefabUtility.GetOutermostPrefabInstanceRoot(r.gameObject).name}' (L-REF-05).");
            }

            string groupKey = GetLogicalAssetKey(r.transform);
            bool hasLod = r.GetComponentInParent<LODGroup>() != null;
            lodGroupMeta.TryGetValue(groupKey, out var lgInfo);
            if (groupStats.TryGetValue(groupKey, out var cur))
            {
                groupStats[groupKey] = (cur.tris + tris, cur.renderers + 1, cur.hasLod || hasLod, Mathf.Max(cur.maxTiers, lgInfo.maxTiers), lgInfo.lod1Tris, lgInfo.lod2Tris);
            }
            else
            {
                groupStats[groupKey] = (tris, 1, hasLod, lgInfo.maxTiers, lgInfo.lod1Tris, lgInfo.lod2Tris);
            }

            var mats = r.sharedMaterials;
            for (int mIdx = 0; mIdx < mats.Length; mIdx++)
            {
                var mat = mats[mIdx];
                if (mat == null)
                {
                    errors.Add($"Missing material on '{r.name}'.");
                    continue;
                }
                if (uniqueMaterials.Add(mat))
                {
                    if (!mat.enableInstancing) instancingDisabledMaterials++;
                    AuditMaterial(mat, isUrp, maxTextureSize, uniqueTextures, errors, warnings);
                }
            }
        }

        if (instancingDisabledMaterials > 0)
        {
            warnings.Add($"{instancingDisabledMaterials}/{uniqueMaterials.Count} unique {detectedPipeline} materials have GPU Instancing disabled (L-PBR-03).");
        }

        // Audit MeshColliders
        var meshColliders = FindAll<MeshCollider>();
        for (int i = 0; i < meshColliders.Length; i++)
        {
            var mc = meshColliders[i];
            if (!mc.enabled || !mc.gameObject.activeInHierarchy || mc.sharedMesh == null) continue;
            int colTris = CountTriangles(mc.sharedMesh);
            if (colTris > 500)
            {
                heavyMeshColliders++;
                warnings.Add($"Heavy MeshCollider ({colTris} tris) on '{mc.name}'. Prefer Box/CapsuleCollider proxy.");
            }
        }

        // Audit Unity Terrains
        var terrains = FindAll<Terrain>();
        var terrainEntries = new List<AuditTerrainEntry>();
        for (int i = 0; i < terrains.Length; i++)
        {
            var t = terrains[i];
            if (!t.enabled || !t.gameObject.activeInHierarchy || t.terrainData == null) continue;
            var td = t.terrainData;
            int layers = td.terrainLayers != null ? td.terrainLayers.Length : 0;
            bool withinCap = layers <= maxTerrainLayers;
            if (!withinCap)
            {
                errors.Add($"Terrain '{t.name}' has {layers} TerrainLayers (> {maxTerrainLayers} cap for {effectiveProfile}).");
            }
            if (!t.drawInstanced)
            {
                warnings.Add($"Terrain '{t.name}' has drawInstanced=false. Enable GPU Instancing.");
            }
            if (t.heightmapPixelError < 6f)
            {
                warnings.Add($"Terrain '{t.name}' heightmapPixelError={t.heightmapPixelError:F1} is tight (recommend 6-12).");
            }
            terrainEntries.Add(new AuditTerrainEntry
            {
                name = t.name,
                layerCount = layers,
                singleSplatPassOk = layers <= 4,
                drawInstanced = t.drawInstanced,
                pixelError = t.heightmapPixelError,
                heightmapResolution = td.heightmapResolution,
                alphamapResolution = td.alphamapResolution
            });
        }

        var topGroups = groupStats
            .Select(kv =>
            {
                int l0 = kv.Value.tris;
                int tiers = kv.Value.maxTiers;
                int l1 = kv.Value.lod1Tris;
                int l2 = kv.Value.lod2Tris;
                bool ok = l0 < 1500 || (tiers >= 2 && l1 > 0 && l1 <= Mathf.CeilToInt(l0 * 0.70f));
                return new AuditGroupBudgetEntry
                {
                    name = kv.Key,
                    lod0Triangles = l0,
                    lod1Triangles = l1,
                    lod2Triangles = l2,
                    rendererCount = kv.Value.renderers,
                    hasLodGroup = kv.Value.hasLod,
                    lodTierCount = tiers,
                    lodReductionOk = ok,
                    exceedsBuildingLimit = l0 > maxSingleAssetTris
                };
            })
            .OrderByDescending(g => g.lod0Triangles)
            .Take(20)
            .ToArray();

        for (int i = 0; i < topGroups.Length; i++)
        {
            var g = topGroups[i];
            if (g.exceedsBuildingLimit)
            {
                warnings.Add($"Asset group '{g.name}' has {g.lod0Triangles} LOD0 tris (exceeds cap {maxSingleAssetTris}).");
            }
            if (g.lod0Triangles >= 1500 && !g.hasLodGroup)
            {
                warnings.Add($"Asset group '{g.name}' ({g.lod0Triangles} tris) is missing a LODGroup.");
            }
            else if (g.lod0Triangles >= 1500 && g.lodTierCount < 2)
            {
                warnings.Add($"Asset group '{g.name}' ({g.lod0Triangles} tris) has hollow 1-tier LODGroup (add LOD1/LOD2).");
            }
            else if (g.lod0Triangles >= 1500 && !g.lodReductionOk)
            {
                warnings.Add($"Asset group '{g.name}' LOD1 ({g.lod1Triangles} tris) does not meaningfully reduce LOD0 ({g.lod0Triangles} tris).");
            }
        }

        if (totalTris > maxSceneLod0Tris)
        {
            errors.Add($"Total scene LOD0 triangles ({totalTris}) exceeded budget ({maxSceneLod0Tris}).");
        }

        var report = new AuditBudgetReportData
        {
            sceneName = SceneManager.GetActiveScene().name,
            detectedPipeline = detectedPipeline,
            auditProfile = effectiveProfile,
            maxSceneLod0Tris = maxSceneLod0Tris,
            maxSingleAssetTris = maxSingleAssetTris,
            maxTextureSize = maxTextureSize,
            maxTerrainLayers = maxTerrainLayers,
            totalLod0Triangles = totalTris,
            activeRendererCount = activeRenderers,
            uniqueMaterialCount = uniqueMaterials.Count,
            instancingDisabledMaterialCount = instancingDisabledMaterials,
            uniqueTextureCount = uniqueTextures.Count,
            heavyMeshColliderCount = heavyMeshColliders,
            negativeScaleRendererCount = negativeScaleRenderers,
            passed = errors.Count == 0,
            errors = errors.ToArray(),
            warnings = warnings.ToArray(),
            terrains = terrainEntries.ToArray(),
            topGroups = topGroups
        };

        return JsonConvert.SerializeObject(report, Formatting.Indented);
    }

    private static string DetectActivePipeline()
    {
        var rp = QualitySettings.renderPipeline != null
            ? QualitySettings.renderPipeline
            : GraphicsSettings.defaultRenderPipeline;
        if (rp == null) return "BIRP";
        string tn = rp.GetType().Name;
        if (tn.IndexOf("Universal", StringComparison.OrdinalIgnoreCase) >= 0) return "URP";
        if (tn.IndexOf("HD", StringComparison.OrdinalIgnoreCase) >= 0) return "HDRP";
        return tn;
    }

    private static void AuditMaterial(
        Material mat,
        bool isUrp,
        int maxTexSize,
        HashSet<Texture> seenTextures,
        List<string> errors,
        List<string> warnings)
    {
        string shaderName = mat.shader != null ? mat.shader.name : "<null>";
        if (shaderName == "<null>" || shaderName.Contains("InternalErrorShader"))
        {
            errors.Add($"Material '{mat.name}' uses broken/error shader '{shaderName}'.");
        }
        else if (isUrp && (shaderName == "Standard" || shaderName.StartsWith("Legacy Shaders/")))
        {
            errors.Add($"Material '{mat.name}' uses incompatible Built-in shader '{shaderName}' in URP.");
        }
        else if (!isUrp && shaderName.StartsWith("Universal Render Pipeline/"))
        {
            errors.Add($"Material '{mat.name}' uses URP shader '{shaderName}' in a BIRP project.");
        }

        var texPropIds = mat.GetTexturePropertyNameIDs();
        for (int i = 0; i < texPropIds.Length; i++)
        {
            var tex = mat.GetTexture(texPropIds[i]);
            if (tex == null || !seenTextures.Add(tex)) continue;
            if (tex is Texture2D t2d)
            {
                if (t2d.width > maxTexSize || t2d.height > maxTexSize)
                {
                    warnings.Add($"Texture '{t2d.name}' is {t2d.width}x{t2d.height} (exceeds cap {maxTexSize}).");
                }
                string path = AssetDatabase.GetAssetPath(t2d);
                if (!string.IsNullOrEmpty(path))
                {
                    var imp = AssetImporter.GetAtPath(path) as TextureImporter;
                    if (imp != null)
                    {
                        if (imp.isReadable)
                            warnings.Add($"Texture '{t2d.name}' has Read/Write Enabled.");
                        if (!imp.mipmapEnabled && t2d.width >= 256)
                            warnings.Add($"World texture '{t2d.name}' has Mipmaps disabled.");
                        if (imp.alphaIsTransparency && !imp.mipMapsPreserveCoverage && t2d.width >= 256)
                            warnings.Add($"Cutout texture '{t2d.name}' has mipMapsPreserveCoverage=false (L-FOL-01).");
                    }
                }
            }
        }
    }

    private static int CountTriangles(Mesh mesh)
    {
        int total = 0;
        for (int s = 0; s < mesh.subMeshCount; s++)
        {
            total += (int)(mesh.GetIndexCount(s) / 3);
        }
        return total;
    }

    private static int CountRendererTriangles(Renderer r)
    {
        if (r == null) return 0;
        Mesh m = null;
        if (r is MeshRenderer)
        {
            var mf = r.GetComponent<MeshFilter>();
            if (mf != null) m = mf.sharedMesh;
        }
        else if (r is SkinnedMeshRenderer smr) m = smr.sharedMesh;
        return m != null ? CountTriangles(m) : 0;
    }

    private static string GetLogicalAssetKey(Transform t)
    {
        var prefabRoot = PrefabUtility.GetOutermostPrefabInstanceRoot(t.gameObject);
        if (prefabRoot != null) return prefabRoot.name;

        Transform cur = t;
        while (cur.parent != null && cur.parent.parent != null)
        {
            cur = cur.parent;
        }
        return cur.name;
    }
}

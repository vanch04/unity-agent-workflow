using System;
using System.Collections.Generic;
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.SceneManagement;

/// <summary>
/// Mid-Range Android Mobile Budget & Hygiene Auditor kept OUTSIDE Assets/.
/// Run via unity-cli + com.unity.pipeline with zero Domain Reload:
///   unity command script run --project-path <project> --caller plugin --skill u3d-qa-release \
///     --file AgentScripts/Checks/AuditMobileBudget.cs --entry AuditMobileBudget.RunJson
///
///   unity command script run --project-path <project> --caller plugin --skill u3d-qa-release \
///     --file AgentScripts/Checks/AuditMobileBudget.cs --entry AuditMobileBudget.RunWithLimitsJson \
///     --args '[150000, 12000, 2048]'
/// </summary>
public static class AuditMobileBudget
{
    [Serializable]
    private class GroupBudgetEntry
    {
        public string name;
        public int lod0Triangles;
        public int rendererCount;
        public bool hasLodGroup;
        public bool exceedsBuildingLimit;
    }

    [Serializable]
    private class TerrainAuditEntry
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
    private class AuditReport
    {
        public string sceneName;
        public int maxSceneLod0Tris;
        public int maxSingleAssetTris;
        public int maxTextureSize;
        public int totalLod0Triangles;
        public int activeRendererCount;
        public int uniqueMaterialCount;
        public int uniqueTextureCount;
        public bool passed;
        public string[] errors;
        public string[] warnings;
        public TerrainAuditEntry[] terrains;
        public GroupBudgetEntry[] topGroups;
    }

    public static string RunJson()
    {
        // Default mid-range Android 60 FPS scene ceiling: 150k LOD0 tris, 12k Hero asset cap, 2048 max tex.
        return RunWithLimitsJson(150000, 12000, 2048);
    }

    public static string RunWithLimitsJson(int maxSceneLod0Tris, int maxSingleAssetTris, int maxTextureSize)
    {
        var errors = new List<string>();
        var warnings = new List<string>();
        var uniqueMaterials = new HashSet<Material>();
        var uniqueTextures = new HashSet<Texture>();
        var groupStats = new Dictionary<string, (int tris, int renderers, bool hasLod)>();

        // Identify renderers that belong ONLY to LOD1/LOD2 so we count LOD0 accurately (not double-counting LODs).
        var secondaryLodRenderers = new HashSet<Renderer>();
        var lodGroups = UnityEngine.Object.FindObjectsByType<LODGroup>();
        for (int i = 0; i < lodGroups.Length; i++)
        {
            var lods = lodGroups[i].GetLODs();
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
                    if (rend != null && !lod0Set.Contains(rend))
                    {
                        secondaryLodRenderers.Add(rend);
                    }
                }
            }
        }

        int totalTris = 0;
        int activeRenderers = 0;
        var allRenderers = UnityEngine.Object.FindObjectsByType<Renderer>();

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

            string groupKey = GetLogicalAssetKey(r.transform);
            bool hasLod = r.GetComponentInParent<LODGroup>() != null;
            if (groupStats.TryGetValue(groupKey, out var cur))
            {
                groupStats[groupKey] = (cur.tris + tris, cur.renderers + 1, cur.hasLod || hasLod);
            }
            else
            {
                groupStats[groupKey] = (tris, 1, hasLod);
            }

            // Audit materials & shaders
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
                    AuditMaterial(mat, maxTextureSize, uniqueTextures, errors, warnings);
                }
            }
        }

        // Audit MeshColliders on Mobile (prefer BoxCollider / CapsuleCollider)
        var meshColliders = UnityEngine.Object.FindObjectsByType<MeshCollider>();
        for (int i = 0; i < meshColliders.Length; i++)
        {
            var mc = meshColliders[i];
            if (!mc.enabled || !mc.gameObject.activeInHierarchy || mc.sharedMesh == null) continue;
            int colTris = CountTriangles(mc.sharedMesh);
            if (colTris > 500)
            {
                warnings.Add($"Heavy MeshCollider ({colTris} tris) on '{mc.name}'. Replace with Box/CapsuleCollider proxy for Mobile.");
            }
        }

        // Audit Unity Terrains (must stay <= 4 TerrainLayers for 1-pass mobile splatting)
        var terrains = UnityEngine.Object.FindObjectsByType<Terrain>();
        var terrainEntries = new List<TerrainAuditEntry>();
        for (int i = 0; i < terrains.Length; i++)
        {
            var t = terrains[i];
            if (!t.enabled || !t.gameObject.activeInHierarchy || t.terrainData == null) continue;
            var td = t.terrainData;
            int layers = td.terrainLayers != null ? td.terrainLayers.Length : 0;
            bool singlePass = layers <= 4;
            if (!singlePass)
            {
                errors.Add($"Terrain '{t.name}' has {layers} TerrainLayers (> 4 causes expensive multi-pass splatting on Mobile Android).");
            }
            if (!t.drawInstanced)
            {
                warnings.Add($"Terrain '{t.name}' has drawInstanced=false. Enable GPU Instancing for URP Mobile.");
            }
            if (t.heightmapPixelError < 6f)
            {
                warnings.Add($"Terrain '{t.name}' heightmapPixelError={t.heightmapPixelError:F1} is tight for Mobile (recommend 8-12).");
            }
            terrainEntries.Add(new TerrainAuditEntry
            {
                name = t.name,
                layerCount = layers,
                singleSplatPassOk = singlePass,
                drawInstanced = t.drawInstanced,
                pixelError = t.heightmapPixelError,
                heightmapResolution = td.heightmapResolution,
                alphamapResolution = td.alphamapResolution
            });
        }

        // Evaluate per-group triangle ceilings
        var topGroups = groupStats
            .Select(kv => new GroupBudgetEntry
            {
                name = kv.Key,
                lod0Triangles = kv.Value.tris,
                rendererCount = kv.Value.renderers,
                hasLodGroup = kv.Value.hasLod,
                exceedsBuildingLimit = kv.Value.tris > maxSingleAssetTris
            })
            .OrderByDescending(g => g.lod0Triangles)
            .Take(20)
            .ToArray();

        for (int i = 0; i < topGroups.Length; i++)
        {
            var g = topGroups[i];
            if (g.exceedsBuildingLimit)
            {
                warnings.Add($"Asset group '{g.name}' has {g.lod0Triangles} LOD0 tris (exceeds single-asset cap {maxSingleAssetTris}). Decompose or push detail to Normal/Trim maps.");
            }
            if (g.lod0Triangles >= 1500 && !g.hasLodGroup)
            {
                warnings.Add($"Asset group '{g.name}' ({g.lod0Triangles} tris) is missing a LODGroup.");
            }
        }

        if (totalTris > maxSceneLod0Tris)
        {
            errors.Add($"Total scene LOD0 triangles ({totalTris}) exceeded Mobile budget ({maxSceneLod0Tris}).");
        }

        var report = new AuditReport
        {
            sceneName = SceneManager.GetActiveScene().name,
            maxSceneLod0Tris = maxSceneLod0Tris,
            maxSingleAssetTris = maxSingleAssetTris,
            maxTextureSize = maxTextureSize,
            totalLod0Triangles = totalTris,
            activeRendererCount = activeRenderers,
            uniqueMaterialCount = uniqueMaterials.Count,
            uniqueTextureCount = uniqueTextures.Count,
            passed = errors.Count == 0,
            errors = errors.ToArray(),
            warnings = warnings.ToArray(),
            terrains = terrainEntries.ToArray(),
            topGroups = topGroups
        };

        return JsonUtility.ToJson(report, true);
    }

    private static void AuditMaterial(Material mat, int maxTexSize, HashSet<Texture> seenTextures, List<string> errors, List<string> warnings)
    {
        string shaderName = mat.shader != null ? mat.shader.name : "<null>";
        if (shaderName == "Standard" || shaderName.StartsWith("Legacy Shaders/") || shaderName.Contains("InternalErrorShader"))
        {
            errors.Add($"Material '{mat.name}' uses incompatible Built-in/Error shader '{shaderName}' in URP.");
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
                    warnings.Add($"Texture '{t2d.name}' is {t2d.width}x{t2d.height} (exceeds Mobile cap {maxTexSize}).");
                }
                string path = AssetDatabase.GetAssetPath(t2d);
                if (!string.IsNullOrEmpty(path))
                {
                    var imp = AssetImporter.GetAtPath(path) as TextureImporter;
                    if (imp != null)
                    {
                        if (imp.isReadable)
                            warnings.Add($"Texture '{t2d.name}' has Read/Write Enabled (doubles RAM on Android). Disable unless sampled on CPU.");
                        if (!imp.mipmapEnabled && t2d.width >= 256)
                            warnings.Add($"World texture '{t2d.name}' has Mipmaps disabled (causes shimmer & cache misses on Mobile).");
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

    private static string GetLogicalAssetKey(Transform t)
    {
        // Prefer nearest Prefab root; otherwise group at depth 1 under scene root so buildings report individually.
        var prefabRoot = PrefabUtility.GetNearestPrefabInstanceRoot(t.gameObject);
        if (prefabRoot != null) return prefabRoot.name;

        Transform cur = t;
        while (cur.parent != null && cur.parent.parent != null)
        {
            cur = cur.parent;
        }
        return cur.name;
    }
}

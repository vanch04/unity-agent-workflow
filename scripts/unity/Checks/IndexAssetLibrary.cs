using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using Newtonsoft.Json;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>
/// Non-Destructive Read-Only Asset Library Indexer & Offscreen Thumbnail Renderer kept OUTSIDE Assets/.
///
/// Anti-Context-Overflow & Incremental Indexing Architecture (Layers 1 + 3):
///   - Stores Unity GUID + AssetDatabase.GetAssetDependencyHash(path) per asset so re-indexing skips
///     unchanged assets (0 LoadAssetAtPath / 0 Instantiate) and preserves any existing semantic tags.
///   - Calls EditorUtility.UnloadUnusedAssetsImmediate() every 100 freshly inspected assets to keep
///     Unity Editor memory flat even on 5,000+ asset libraries.
///   - Emits TWO files:
///       1. Full machine DB (`asset-library-catalog.json`) — NEVER read raw into LLM context; query via
///          `<kit>/scripts/python/query_asset_catalog.py` to return Top-K candidates (< 500 tokens).
///       2. Ultra-compact summary (`asset-library-summary.json`, ~1-3 KB / < 800 tokens) — always safe
///          for the AI agent to read at session start regardless of library size.
///
/// Usage:
///   unity command script run --project-path <project> --caller plugin --skill u3d-asset-library-ops -- \
///     --file "<kit>/scripts/unity/Checks/IndexAssetLibrary.cs" \
///     --entry IndexAssetLibrary.IndexToJson \
///     --args '["Assets/ArtResources/Environment/SM", "Assets/_AI_Generated/Data/Catalogs/asset-library-catalog.json"]'
///
///   # Force full rebuild (ignore Hash128 cache):
///   unity command script run --project-path <project> --caller plugin --skill u3d-asset-library-ops -- \
///     --file "<kit>/scripts/unity/Checks/IndexAssetLibrary.cs" \
///     --entry IndexAssetLibrary.IndexIncrementalToJson \
///     --args '["Assets/ArtResources/Environment/SM", "Assets/_AI_Generated/Data/Catalogs/asset-library-catalog.json", true]'
///
///   # Render 1 visual contact sheet for the exact Top-K candidates returned by query_asset_catalog.py --format paths:
///   unity command script run --project-path <project> --caller plugin --skill u3d-asset-library-ops -- \
///     --file "<kit>/scripts/unity/Checks/IndexAssetLibrary.cs" \
///     --entry IndexAssetLibrary.RenderSpecificPathsJson \
///     --args '["Assets/.../A.fbx,Assets/.../B.fbx", "artifacts/catalog/candidates.png", 4, 224]'
/// </summary>
[Serializable]
public class AssetLibraryEntry
{
    public string guid;
    public string dependencyHash;
    public string assetPath;
    public string name;
    public string assetType;
    public string category;
    public string regionTag;
    public float globalScale;
    public float width;
    public float depth;
    public float height;
    public float pivotMinY;
    public float centerX;
    public float centerZ;
    public int lod0Triangles;
    public int rendererCount;
    public int lodTierCount;
    public bool hasLodGroup;
    public bool hasMeshCollider;
    public bool hasPrimitiveCollider;
    public int uniqueMaterialCount;
    public bool allMaterialsInstanced;
    public int maxTextureSize;
    public string[] shaders;
    public string semanticRole;
    public string[] semanticTags;
}

[Serializable]
public class TerrainLayerCatalogEntry
{
    public string guid;
    public string assetPath;
    public string name;
    public float tileSizeX;
    public float tileSizeY;
    public string diffuseTexture;
    public string normalTexture;
}

[Serializable]
public class AssetLibraryCatalogData
{
    public int schemaVersion;
    public string generatedUtc;
    public string unityVersion;
    public string rootFolder;
    public string activePipeline;
    public string summaryPath;
    public int totalAssets;
    public int totalTerrainLayers;
    public AssetLibraryEntry[] assets;
    public TerrainLayerCatalogEntry[] terrainLayers;
}

[Serializable]
public class CategorySummaryData
{
    public string category;
    public int count;
    public float minWidthM;
    public float maxWidthM;
    public float minHeightM;
    public float maxHeightM;
    public int avgTris;
    public int maxTris;
    public int withLodCount;
    public int withMeshColliderCount;
    public int instancedCount;
}

[Serializable]
public class CategoryRegionSummaryData
{
    public string category;
    public string regionTag;
    public int count;
    public float minHeightM;
    public float maxHeightM;
    public int maxTris;
}

[Serializable]
public class TerrainLayerGroupSummaryData
{
    public string folder;
    public int count;
    public string[] sampleNames;
}

[Serializable]
public class AssetLibrarySummaryData
{
    public int schemaVersion;
    public string generatedUtc;
    public string unityVersion;
    public string rootFolder;
    public string activePipeline;
    public string fullCatalogPath;
    public string agentRule;
    public string queryExample;
    public int totalAssets;
    public int totalTerrainLayers;
    public int taggedAssetsCount;
    public int reusedFromCacheCount;
    public int inspectedFreshCount;
    public long elapsedMs;
    public CategorySummaryData[] byCategory;
    public CategoryRegionSummaryData[] byCategoryRegion;
    public TerrainLayerGroupSummaryData[] terrainLayerGroups;
}

[Serializable]
public class ThumbnailItemData
{
    public int index;
    public int col;
    public int row;
    public string name;
    public string assetPath;
    public string sizeMeters;
    public int tris;
}

[Serializable]
public class ThumbnailSheetSummaryData
{
    public string outputPng;
    public string outputManifestJson;
    public int renderedCount;
    public int cols;
    public int rows;
    public int tileSize;
    public ThumbnailItemData[] items;
}

[Serializable]
public class IndexSummaryData
{
    public string outJsonPath;
    public string summaryJsonPath;
    public string activePipeline;
    public string unityVersion;
    public int totalAssets;
    public int totalTerrainLayers;
    public int reusedFromCacheCount;
    public int inspectedFreshCount;
    public int removedFromCacheCount;
    public long elapsedMs;
    public long catalogSizeBytes;
    public long summarySizeBytes;
}

public static class IndexAssetLibrary
{
    private const int UnloadInterval = 100;
    private static readonly UTF8Encoding Utf8NoBom = new UTF8Encoding(false);

    public static string IndexToJson(string rootFolder, string outJsonPath)
    {
        return IndexIncrementalToJson(rootFolder, outJsonPath, false);
    }

    public static string IndexIncrementalToJson(string rootFolder, string outJsonPath, bool forceFullRebuild)
    {
        var sw = System.Diagnostics.Stopwatch.StartNew();
        if (string.IsNullOrEmpty(rootFolder)) rootFolder = "Assets/ArtResources/Environment/SM";
        if (string.IsNullOrEmpty(outJsonPath)) outJsonPath = "Assets/_AI_Generated/Data/Catalogs/asset-library-catalog.json";
        rootFolder = NormalizePath(rootFolder);
        outJsonPath = NormalizePath(outJsonPath);
        string summaryJsonPath = DeriveSummaryPath(outJsonPath);

        string fullOut = ResolveProjectPath(outJsonPath);
        string fullSummaryOut = ResolveProjectPath(summaryJsonPath);

        // Load existing catalog cache keyed by GUID (fallback assetPath) so unchanged assets
        // skip LoadAssetAtPath/Instantiate and preserve any prior semanticRole/semanticTags.
        var cacheByGuid = new Dictionary<string, AssetLibraryEntry>(StringComparer.OrdinalIgnoreCase);
        var cacheByPath = new Dictionary<string, AssetLibraryEntry>(StringComparer.OrdinalIgnoreCase);
        int previousCount = 0;

        if (File.Exists(fullOut))
        {
            try
            {
                var prev = JsonConvert.DeserializeObject<AssetLibraryCatalogData>(File.ReadAllText(fullOut, Encoding.UTF8));
                if (prev != null && prev.assets != null)
                {
                    previousCount = prev.assets.Length;
                    foreach (var a in prev.assets)
                    {
                        if (a == null) continue;
                        if (!string.IsNullOrEmpty(a.guid)) cacheByGuid[a.guid] = a;
                        if (!string.IsNullOrEmpty(a.assetPath)) cacheByPath[NormalizePath(a.assetPath)] = a;
                    }
                }
            }
            catch (Exception ex)
            {
                Debug.LogWarning($"[IndexAssetLibrary] Could not read previous catalog cache '{outJsonPath}': {ex.Message}");
            }
        }

        var entries = new List<AssetLibraryEntry>();
        var seenPaths = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        int reusedCount = 0;
        int freshCount = 0;

        if (AssetDatabase.IsValidFolder(rootFolder))
        {
            string[] modelGuids = AssetDatabase.FindAssets("t:Model", new[] { rootFolder });
            string[] prefabGuids = AssetDatabase.FindAssets("t:Prefab", new[] { rootFolder });

            foreach (var guid in modelGuids.Concat(prefabGuids))
            {
                string path = NormalizePath(AssetDatabase.GUIDToAssetPath(guid));
                if (string.IsNullOrEmpty(path) || !seenPaths.Add(path)) continue;
                string ext = Path.GetExtension(path).ToLowerInvariant();
                if (ext != ".fbx" && ext != ".prefab" && ext != ".obj" && ext != ".glb") continue;

                string depHash = AssetDatabase.GetAssetDependencyHash(path).ToString();
                AssetLibraryEntry prevEntry = null;
                if (!string.IsNullOrEmpty(guid)) cacheByGuid.TryGetValue(guid, out prevEntry);
                if (prevEntry == null) cacheByPath.TryGetValue(path, out prevEntry);

                bool cacheHit = !forceFullRebuild
                    && prevEntry != null
                    && !string.IsNullOrEmpty(prevEntry.dependencyHash)
                    && !string.IsNullOrEmpty(depHash)
                    && string.Equals(prevEntry.dependencyHash, depHash, StringComparison.Ordinal)
                    && string.Equals(NormalizePath(prevEntry.assetPath), path, StringComparison.OrdinalIgnoreCase);

                if (cacheHit)
                {
                    if (string.IsNullOrEmpty(prevEntry.guid)) prevEntry.guid = guid;
                    if (prevEntry.semanticTags == null) prevEntry.semanticTags = Array.Empty<string>();
                    if (prevEntry.semanticRole == null) prevEntry.semanticRole = "";
                    entries.Add(prevEntry);
                    reusedCount++;
                    continue;
                }

                var entry = InspectAssetReadOnly(path, guid, depHash, prevEntry);
                if (entry != null)
                {
                    entries.Add(entry);
                    freshCount++;
                    if (freshCount % UnloadInterval == 0)
                    {
                        EditorUtility.UnloadUnusedAssetsImmediate();
                    }
                }
            }
        }

        if (freshCount > 0)
        {
            EditorUtility.UnloadUnusedAssetsImmediate();
        }

        entries.Sort((a, b) => string.CompareOrdinal(a.assetPath, b.assetPath));

        // Also index all TerrainLayers in project (read-only, excluding Assets/_AI_Generated/)
        var tlEntries = new List<TerrainLayerCatalogEntry>();
        foreach (var guid in AssetDatabase.FindAssets("t:TerrainLayer"))
        {
            string path = NormalizePath(AssetDatabase.GUIDToAssetPath(guid));
            if (string.IsNullOrEmpty(path) || path.StartsWith("Assets/_AI_Generated/", StringComparison.OrdinalIgnoreCase))
                continue;
            var tl = AssetDatabase.LoadAssetAtPath<TerrainLayer>(path);
            if (tl == null) continue;
            tlEntries.Add(new TerrainLayerCatalogEntry
            {
                guid = guid,
                assetPath = path,
                name = tl.name,
                tileSizeX = tl.tileSize.x,
                tileSizeY = tl.tileSize.y,
                diffuseTexture = tl.diffuseTexture != null ? NormalizePath(AssetDatabase.GetAssetPath(tl.diffuseTexture)) : "",
                normalTexture = tl.normalMapTexture != null ? NormalizePath(AssetDatabase.GetAssetPath(tl.normalMapTexture)) : ""
            });
        }
        tlEntries.Sort((a, b) => string.CompareOrdinal(a.assetPath, b.assetPath));

        sw.Stop();
        string nowUtc = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ");
        string activePipeline = DetectActivePipeline();

        var catalog = new AssetLibraryCatalogData
        {
            schemaVersion = 2,
            generatedUtc = nowUtc,
            unityVersion = Application.unityVersion,
            rootFolder = rootFolder,
            activePipeline = activePipeline,
            summaryPath = summaryJsonPath,
            totalAssets = entries.Count,
            totalTerrainLayers = tlEntries.Count,
            assets = entries.ToArray(),
            terrainLayers = tlEntries.ToArray()
        };

        var summary = BuildCompactSummary(
            catalog,
            outJsonPath,
            reusedCount,
            freshCount,
            sw.ElapsedMilliseconds);

        Directory.CreateDirectory(Path.GetDirectoryName(fullOut));
        string catalogJson = JsonConvert.SerializeObject(catalog, Formatting.Indented);
        File.WriteAllText(fullOut, catalogJson, Utf8NoBom);

        Directory.CreateDirectory(Path.GetDirectoryName(fullSummaryOut));
        string summaryJson = JsonConvert.SerializeObject(summary, Formatting.Indented);
        File.WriteAllText(fullSummaryOut, summaryJson, Utf8NoBom);

        if (outJsonPath.StartsWith("Assets/", StringComparison.OrdinalIgnoreCase))
            AssetDatabase.ImportAsset(outJsonPath);
        if (summaryJsonPath.StartsWith("Assets/", StringComparison.OrdinalIgnoreCase))
            AssetDatabase.ImportAsset(summaryJsonPath);

        int removedCount = Math.Max(0, previousCount - reusedCount - Math.Min(freshCount, Math.Max(0, previousCount - reusedCount)));
        if (cacheByPath.Count > 0)
        {
            removedCount = cacheByPath.Keys.Count(p => !seenPaths.Contains(p));
        }

        return JsonConvert.SerializeObject(new IndexSummaryData
        {
            outJsonPath = outJsonPath,
            summaryJsonPath = summaryJsonPath,
            activePipeline = activePipeline,
            unityVersion = Application.unityVersion,
            totalAssets = catalog.totalAssets,
            totalTerrainLayers = catalog.totalTerrainLayers,
            reusedFromCacheCount = reusedCount,
            inspectedFreshCount = freshCount,
            removedFromCacheCount = removedCount,
            elapsedMs = sw.ElapsedMilliseconds,
            catalogSizeBytes = Encoding.UTF8.GetByteCount(catalogJson),
            summarySizeBytes = Encoding.UTF8.GetByteCount(summaryJson)
        }, Formatting.Indented);
    }

    private static AssetLibrarySummaryData BuildCompactSummary(
        AssetLibraryCatalogData catalog,
        string fullCatalogRelPath,
        int reusedCount,
        int freshCount,
        long elapsedMs)
    {
        var byCat = catalog.assets
            .GroupBy(a => a.category ?? "Other")
            .OrderByDescending(g => g.Count())
            .Select(g => new CategorySummaryData
            {
                category = g.Key,
                count = g.Count(),
                minWidthM = (float)Math.Round(g.Min(x => x.width), 2),
                maxWidthM = (float)Math.Round(g.Max(x => x.width), 2),
                minHeightM = (float)Math.Round(g.Min(x => x.height), 2),
                maxHeightM = (float)Math.Round(g.Max(x => x.height), 2),
                avgTris = (int)Math.Round(g.Average(x => x.lod0Triangles)),
                maxTris = g.Max(x => x.lod0Triangles),
                withLodCount = g.Count(x => x.hasLodGroup),
                withMeshColliderCount = g.Count(x => x.hasMeshCollider),
                instancedCount = g.Count(x => x.allMaterialsInstanced)
            })
            .ToArray();

        var byCatReg = catalog.assets
            .GroupBy(a => new { Category = a.category ?? "Other", Region = a.regionTag ?? "Shared" })
            .OrderBy(g => g.Key.Category, StringComparer.OrdinalIgnoreCase)
            .ThenByDescending(g => g.Count())
            .Select(g => new CategoryRegionSummaryData
            {
                category = g.Key.Category,
                regionTag = g.Key.Region,
                count = g.Count(),
                minHeightM = (float)Math.Round(g.Min(x => x.height), 2),
                maxHeightM = (float)Math.Round(g.Max(x => x.height), 2),
                maxTris = g.Max(x => x.lod0Triangles)
            })
            .ToArray();

        var tlGroups = catalog.terrainLayers
            .GroupBy(t =>
            {
                string dir = NormalizePath(Path.GetDirectoryName(t.assetPath) ?? "");
                return string.IsNullOrEmpty(dir) ? "(root)" : dir;
            })
            .OrderByDescending(g => g.Count())
            .Select(g => new TerrainLayerGroupSummaryData
            {
                folder = g.Key,
                count = g.Count(),
                sampleNames = g.Select(x => x.name).Take(6).ToArray()
            })
            .ToArray();

        int taggedCount = catalog.assets.Count(a =>
            !string.IsNullOrEmpty(a.semanticRole) || (a.semanticTags != null && a.semanticTags.Length > 0));

        return new AssetLibrarySummaryData
        {
            schemaVersion = 2,
            generatedUtc = catalog.generatedUtc,
            unityVersion = catalog.unityVersion,
            rootFolder = catalog.rootFolder,
            activePipeline = catalog.activePipeline,
            fullCatalogPath = fullCatalogRelPath,
            agentRule = "NEVER read_file fullCatalogPath directly (100K-1M+ tokens). Query Top-K candidates offline via scripts/python/query_asset_catalog.py, then visually verify 1 contact sheet via RenderSpecificPathsJson.",
            queryExample = $"python -B <kit>/scripts/python/query_asset_catalog.py \"{fullCatalogRelPath}\" --category Architecture --target-size 10x8x6 --top 15",
            totalAssets = catalog.totalAssets,
            totalTerrainLayers = catalog.totalTerrainLayers,
            taggedAssetsCount = taggedCount,
            reusedFromCacheCount = reusedCount,
            inspectedFreshCount = freshCount,
            elapsedMs = elapsedMs,
            byCategory = byCat,
            byCategoryRegion = byCatReg,
            terrainLayerGroups = tlGroups
        };
    }

    public static string RenderThumbnailsJson(
        string catalogJsonPath,
        string filterCsv,
        string outPngPath,
        int cols,
        int tileSize,
        int maxItems)
    {
        string fullCat = ResolveProjectPath(catalogJsonPath);
        if (!File.Exists(fullCat))
            throw new FileNotFoundException("Catalog JSON not found", fullCat);

        var catalog = JsonConvert.DeserializeObject<AssetLibraryCatalogData>(File.ReadAllText(fullCat, Encoding.UTF8));
        var filters = (filterCsv ?? "")
            .Split(new[] { ',', ';' }, StringSplitOptions.RemoveEmptyEntries)
            .Select(s => s.Trim())
            .Where(s => s.Length > 0)
            .ToArray();

        var selected = new List<AssetLibraryEntry>();
        foreach (var a in catalog.assets)
        {
            if (a.lod0Triangles <= 0) continue;
            if (filters.Length == 0 || filters.Any(f => a.assetPath.IndexOf(f, StringComparison.OrdinalIgnoreCase) >= 0))
            {
                selected.Add(a);
                if (maxItems > 0 && selected.Count >= maxItems) break;
            }
        }

        return RenderAssetListSheet(selected, outPngPath, cols, tileSize);
    }

    public static string RenderSpecificPathsJson(
        string pathsCsv,
        string outPngPath,
        int cols,
        int tileSize)
    {
        var paths = (pathsCsv ?? "")
            .Split(new[] { ',', ';', '|' }, StringSplitOptions.RemoveEmptyEntries)
            .Select(s => NormalizePath(s.Trim()))
            .Where(s => s.Length > 0)
            .ToArray();

        var selected = new List<AssetLibraryEntry>();
        foreach (var p in paths)
        {
            string guid = AssetDatabase.AssetPathToGUID(p);
            string depHash = AssetDatabase.GetAssetDependencyHash(p).ToString();
            var e = InspectAssetReadOnly(p, guid, depHash, null);
            if (e != null) selected.Add(e);
        }
        return RenderAssetListSheet(selected, outPngPath, cols, tileSize);
    }

    private static string RenderAssetListSheet(List<AssetLibraryEntry> selected, string outPngPath, int cols, int tileSize)
    {
        if (cols < 1) cols = 6;
        if (tileSize < 64) tileSize = 192;
        int count = selected.Count;
        int rows = Mathf.Max(1, Mathf.CeilToInt((float)count / cols));
        int sheetW = cols * tileSize;
        int sheetH = rows * tileSize;

        var sheet = new Texture2D(sheetW, sheetH, TextureFormat.RGB24, false);
        var bg = Enumerable.Repeat(new Color32(38, 42, 48, 255), sheetW * sheetH).ToArray();
        sheet.SetPixels32(bg);

        // Create temporary offscreen preview stage on layer 31 far away from world origin
        const int previewLayer = 31;
        Vector3 stageOrigin = new Vector3(0f, -5000f, 0f);
        var stageRoot = new GameObject("__TmpThumbnailStage__") { hideFlags = HideFlags.HideAndDontSave };
        var camGo = new GameObject("__TmpThumbCam__") { hideFlags = HideFlags.HideAndDontSave };
        camGo.transform.SetParent(stageRoot.transform, false);
        var cam = camGo.AddComponent<Camera>();
        cam.clearFlags = CameraClearFlags.SolidColor;
        cam.backgroundColor = new Color(0.24f, 0.27f, 0.31f, 1f);
        cam.cullingMask = 1 << previewLayer;
        cam.orthographic = true;
        cam.nearClipPlane = 0.05f;
        cam.farClipPlane = 500f;

        var lightGo = new GameObject("__TmpThumbLight__") { hideFlags = HideFlags.HideAndDontSave };
        lightGo.transform.SetParent(stageRoot.transform, false);
        lightGo.transform.rotation = Quaternion.Euler(42f, -35f, 0f);
        var dl = lightGo.AddComponent<Light>();
        dl.type = LightType.Directional;
        dl.intensity = 1.2f;
        dl.color = new Color(1f, 0.97f, 0.92f);
        dl.cullingMask = 1 << previewLayer;

        // 1.70m orange human scale post placed right next to every rendered asset
        var refPost = GameObject.CreatePrimitive(PrimitiveType.Cube);
        refPost.hideFlags = HideFlags.HideAndDontSave;
        refPost.transform.SetParent(stageRoot.transform, false);
        refPost.transform.localScale = new Vector3(0.35f, 1.70f, 0.35f);
        UnityEngine.Object.DestroyImmediate(refPost.GetComponent<Collider>());
        var refMat = new Material(Shader.Find(DetectActivePipeline() == "URP" ? "Universal Render Pipeline/Lit" : "Standard"))
        {
            color = new Color(0.95f, 0.42f, 0.12f),
            hideFlags = HideFlags.HideAndDontSave
        };
        refPost.GetComponent<Renderer>().sharedMaterial = refMat;
        SetLayerRecursive(refPost, previewLayer);

        var rt = new RenderTexture(tileSize, tileSize, 24, RenderTextureFormat.ARGB32);
        var tileTex = new Texture2D(tileSize, tileSize, TextureFormat.RGB24, false);
        var prevActive = RenderTexture.active;

        var items = new List<ThumbnailItemData>();

        try
        {
            cam.targetTexture = rt;

            for (int i = 0; i < count; i++)
            {
                var entry = selected[i];
                var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(entry.assetPath);
                if (prefab == null) continue;

                GameObject inst = null;
                try
                {
                    inst = UnityEngine.Object.Instantiate(prefab, stageOrigin, prefab.transform.localRotation);
                    inst.hideFlags = HideFlags.HideAndDontSave;
                    SetLayerRecursive(inst, previewLayer);

                    // Disable secondary LODs so LOD0 renders cleanly
                    var lodg = inst.GetComponentInChildren<LODGroup>();
                    if (lodg != null) lodg.ForceLOD(0);

                    if (!TryComputeWorldBounds(inst, out Bounds wb))
                    {
                        wb = new Bounds(stageOrigin + Vector3.up * 0.5f, Vector3.one);
                    }

                    // Frame 3/4 isometric view
                    Vector3 viewDir = new Vector3(1f, 0.72f, -1f).normalized;
                    Vector3 fwdXZ = new Vector3(-viewDir.x, 0f, -viewDir.z).normalized;
                    Vector3 camRight = Vector3.Cross(Vector3.up, fwdXZ).normalized;

                    // Position 1.70m scale post strictly to screen-right of asset (never along viewDir in front of it)
                    float rightExtent = Mathf.Abs(wb.extents.x * camRight.x) + Mathf.Abs(wb.extents.z * camRight.z);
                    float lateralOffset = rightExtent + 0.25f + Mathf.Max(0.20f, rightExtent * 0.12f);
                    refPost.transform.position = new Vector3(
                        wb.center.x + camRight.x * lateralOffset,
                        wb.min.y + 0.85f,
                        wb.center.z + camRight.z * lateralOffset
                    );

                    float radius = Mathf.Max(wb.extents.magnitude, 0.75f);
                    Vector3 frameCenter = wb.center + camRight * (lateralOffset * 0.12f);
                    camGo.transform.position = frameCenter + viewDir * (radius * 4.5f + 5f);
                    camGo.transform.LookAt(frameCenter, Vector3.up);
                    cam.orthographicSize = Mathf.Max(radius * 1.02f, lateralOffset * 0.88f + 0.30f, 1.15f);

                    cam.Render();
                    RenderTexture.active = rt;
                    tileTex.ReadPixels(new Rect(0, 0, tileSize, tileSize), 0, 0);
                    tileTex.Apply();

                    int col = i % cols;
                    int row = i / cols;
                    int px = col * tileSize;
                    int py = (rows - 1 - row) * tileSize; // Row 0 at top of PNG
                    sheet.SetPixels(px, py, tileSize, tileSize, tileTex.GetPixels());

                    // Draw subtle 1px border around tile
                    for (int k = 0; k < tileSize; k++)
                    {
                        sheet.SetPixel(px + k, py, new Color(0.14f, 0.16f, 0.18f));
                        sheet.SetPixel(px, py + k, new Color(0.14f, 0.16f, 0.18f));
                    }

                    items.Add(new ThumbnailItemData
                    {
                        index = i,
                        col = col,
                        row = row,
                        name = entry.name,
                        assetPath = entry.assetPath,
                        sizeMeters = $"{entry.width:F1}x{entry.depth:F1}x{entry.height:F1}m",
                        tris = entry.lod0Triangles
                    });
                }
                finally
                {
                    if (inst != null) UnityEngine.Object.DestroyImmediate(inst);
                }
            }

            sheet.Apply();
            string fullPng = ResolveProjectPath(outPngPath);
            Directory.CreateDirectory(Path.GetDirectoryName(fullPng));
            File.WriteAllBytes(fullPng, sheet.EncodeToPNG());

            string manifestPath = Path.ChangeExtension(outPngPath, ".json");
            var summary = new ThumbnailSheetSummaryData
            {
                outputPng = NormalizePath(outPngPath),
                outputManifestJson = NormalizePath(manifestPath),
                renderedCount = items.Count,
                cols = cols,
                rows = rows,
                tileSize = tileSize,
                items = items.ToArray()
            };
            File.WriteAllText(ResolveProjectPath(manifestPath), JsonConvert.SerializeObject(summary, Formatting.Indented), Utf8NoBom);
            return JsonConvert.SerializeObject(summary, Formatting.Indented);
        }
        finally
        {
            RenderTexture.active = prevActive;
            cam.targetTexture = null;
            rt.Release();
            UnityEngine.Object.DestroyImmediate(rt);
            UnityEngine.Object.DestroyImmediate(tileTex);
            UnityEngine.Object.DestroyImmediate(sheet);
            UnityEngine.Object.DestroyImmediate(refMat);
            UnityEngine.Object.DestroyImmediate(stageRoot);
        }
    }

    private static AssetLibraryEntry InspectAssetReadOnly(
        string assetPath,
        string guid,
        string dependencyHash,
        AssetLibraryEntry previousEntry)
    {
        var go = AssetDatabase.LoadAssetAtPath<GameObject>(assetPath);
        if (go == null) return null;

        var importer = AssetImporter.GetAtPath(assetPath) as ModelImporter;
        float gScale = importer != null ? importer.globalScale : 1f;

        // Compute true post-scale bounds via temporary hidden instance (destroyed immediately; zero asset mutation)
        Bounds bounds = new Bounds(Vector3.zero, Vector3.zero);
        int lod0Tris = 0;
        int rendererCount = 0;
        int lodTierCount = 0;
        bool hasLodGroup = false;
        bool hasMeshCol = false;
        bool hasPrimCol = false;
        var uniqueMats = new HashSet<Material>();
        var shaderNames = new HashSet<string>();
        bool allInstanced = true;
        int maxTexSize = 0;

        GameObject inst = null;
        try
        {
            inst = UnityEngine.Object.Instantiate(go, Vector3.zero, go.transform.localRotation);
            inst.hideFlags = HideFlags.HideAndDontSave;

            var secondaryLodRenderers = new HashSet<Renderer>();
            var lodGroups = inst.GetComponentsInChildren<LODGroup>(true);
            hasLodGroup = lodGroups.Length > 0;
            foreach (var lg in lodGroups)
            {
                var lods = lg.GetLODs();
                lodTierCount = Mathf.Max(lodTierCount, lods.Length);
                var lod0Set = new HashSet<Renderer>();
                if (lods.Length > 0 && lods[0].renderers != null)
                {
                    foreach (var r0 in lods[0].renderers) if (r0 != null) lod0Set.Add(r0);
                }
                for (int l = 1; l < lods.Length; l++)
                {
                    if (lods[l].renderers == null) continue;
                    foreach (var rl in lods[l].renderers)
                        if (rl != null && !lod0Set.Contains(rl)) secondaryLodRenderers.Add(rl);
                }
            }

            bool hasBounds = false;
            var renderers = inst.GetComponentsInChildren<Renderer>(true);
            foreach (var r in renderers)
            {
                if (secondaryLodRenderers.Contains(r)) continue;
                Mesh m = null;
                if (r is MeshRenderer)
                {
                    var mf = r.GetComponent<MeshFilter>();
                    if (mf != null) m = mf.sharedMesh;
                }
                else if (r is SkinnedMeshRenderer smr)
                {
                    m = smr.sharedMesh;
                }

                if (m != null)
                {
                    lod0Tris += CountTriangles(m);
                    rendererCount++;
                    if (!hasBounds) { bounds = r.bounds; hasBounds = true; }
                    else bounds.Encapsulate(r.bounds);
                }

                foreach (var mat in r.sharedMaterials)
                {
                    if (mat == null) continue;
                    if (uniqueMats.Add(mat))
                    {
                        if (mat.shader != null) shaderNames.Add(mat.shader.name);
                        if (!mat.enableInstancing) allInstanced = false;
                        foreach (var pid in mat.GetTexturePropertyNameIDs())
                        {
                            var tex = mat.GetTexture(pid) as Texture2D;
                            if (tex != null)
                            {
                                maxTexSize = Mathf.Max(maxTexSize, Mathf.Max(tex.width, tex.height));
                            }
                        }
                    }
                }
            }

            foreach (var col in inst.GetComponentsInChildren<Collider>(true))
            {
                if (col is MeshCollider) hasMeshCol = true;
                else hasPrimCol = true;
            }
        }
        finally
        {
            if (inst != null) UnityEngine.Object.DestroyImmediate(inst);
        }

        ParseCategoryAndRegion(assetPath, out string category, out string regionTag);
        return new AssetLibraryEntry
        {
            guid = guid ?? "",
            dependencyHash = dependencyHash ?? "",
            assetPath = assetPath,
            name = Path.GetFileNameWithoutExtension(assetPath),
            assetType = Path.GetExtension(assetPath).TrimStart('.').ToUpperInvariant(),
            category = category,
            regionTag = regionTag,
            globalScale = (float)Math.Round(gScale, 4),
            width = (float)Math.Round(bounds.size.x, 3),
            depth = (float)Math.Round(bounds.size.z, 3),
            height = (float)Math.Round(bounds.size.y, 3),
            pivotMinY = (float)Math.Round(bounds.min.y, 3),
            centerX = (float)Math.Round(bounds.center.x, 3),
            centerZ = (float)Math.Round(bounds.center.z, 3),
            lod0Triangles = lod0Tris,
            rendererCount = rendererCount,
            lodTierCount = lodTierCount,
            hasLodGroup = hasLodGroup,
            hasMeshCollider = hasMeshCol,
            hasPrimitiveCollider = hasPrimCol,
            uniqueMaterialCount = uniqueMats.Count,
            allMaterialsInstanced = uniqueMats.Count > 0 && allInstanced,
            maxTextureSize = maxTexSize,
            shaders = shaderNames.OrderBy(s => s).ToArray(),
            semanticRole = previousEntry != null ? (previousEntry.semanticRole ?? "") : "",
            semanticTags = previousEntry != null && previousEntry.semanticTags != null
                ? previousEntry.semanticTags
                : Array.Empty<string>()
        };
    }

    private static string DeriveSummaryPath(string catalogPath)
    {
        if (catalogPath.EndsWith("-catalog.json", StringComparison.OrdinalIgnoreCase))
            return catalogPath.Substring(0, catalogPath.Length - "-catalog.json".Length) + "-summary.json";
        if (catalogPath.EndsWith(".json", StringComparison.OrdinalIgnoreCase))
            return catalogPath.Substring(0, catalogPath.Length - ".json".Length) + "-summary.json";
        return catalogPath + "-summary.json";
    }

    private static void ParseCategoryAndRegion(string assetPath, out string category, out string regionTag)
    {
        string norm = NormalizePath(assetPath);
        category = "Other";
        if (norm.IndexOf("1_Architecture", StringComparison.OrdinalIgnoreCase) >= 0) category = "Architecture";
        else if (norm.IndexOf("2_Ground", StringComparison.OrdinalIgnoreCase) >= 0) category = "Ground";
        else if (norm.IndexOf("3_Nature", StringComparison.OrdinalIgnoreCase) >= 0) category = "Nature";
        else if (norm.IndexOf("4_Props", StringComparison.OrdinalIgnoreCase) >= 0) category = "Props";
        else if (norm.IndexOf("Character", StringComparison.OrdinalIgnoreCase) >= 0) category = "Character";

        regionTag = "Shared";
        var parts = norm.Split('/');
        for (int i = 0; i < parts.Length - 1; i++)
        {
            if (parts[i].StartsWith("1_") || parts[i].StartsWith("2_") || parts[i].StartsWith("3_") || parts[i].StartsWith("4_"))
            {
                if (i + 1 < parts.Length - 1) regionTag = parts[i + 1];
                break;
            }
        }
    }

    private static bool TryComputeWorldBounds(GameObject root, out Bounds combined)
    {
        combined = new Bounds();
        bool init = false;
        foreach (var r in root.GetComponentsInChildren<Renderer>(true))
        {
            if (!r.enabled) continue;
            if (!init) { combined = r.bounds; init = true; }
            else combined.Encapsulate(r.bounds);
        }
        return init;
    }

    private static void SetLayerRecursive(GameObject go, int layer)
    {
        go.layer = layer;
        foreach (Transform child in go.transform)
            SetLayerRecursive(child.gameObject, layer);
    }

    private static int CountTriangles(Mesh mesh)
    {
        int total = 0;
        for (int s = 0; s < mesh.subMeshCount; s++)
            total += (int)(mesh.GetIndexCount(s) / 3);
        return total;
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

    private static string NormalizePath(string p) => (p ?? "").Replace("\\", "/");

    private static string ResolveProjectPath(string relOrAbs)
    {
        if (Path.IsPathRooted(relOrAbs)) return relOrAbs;
        string projectRoot = Directory.GetParent(Application.dataPath).FullName;
        return Path.Combine(projectRoot, relOrAbs);
    }
}

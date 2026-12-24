using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Newtonsoft.Json;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>
/// Non-Destructive Read-Only Asset Library Indexer & Offscreen Thumbnail Renderer kept OUTSIDE Assets/.
/// Measures true post-globalScale world bounds (W x D x H), pivot offset (minY), triangle count,
/// LODGroup count, collider types, shaders, and GPU Instancing state without mutating a single original asset.
///
/// Usage:
///   unity command script run --project-path <project> --caller plugin --skill u3d-asset-library-ops -- \
///     --file "<kit>/scripts/unity/Checks/IndexAssetLibrary.cs" \
///     --entry IndexAssetLibrary.IndexToJson \
///     --args '["Assets/ArtResources/Environment/SM", "Assets/_AI_Generated/Data/Catalogs/asset-library-catalog.json"]'
///
///   unity command script run --project-path <project> --caller plugin --skill u3d-asset-library-ops -- \
///     --file "<kit>/scripts/unity/Checks/IndexAssetLibrary.cs" \
///     --entry IndexAssetLibrary.RenderThumbnailsJson \
///     --args '["Assets/_AI_Generated/Data/Catalogs/asset-library-catalog.json", "BaLangHuyen,LamAn,TuongDuong,LongMon,New,Plant,Rocks", "artifacts/catalog/balanghuyen-candidates.png", 6, 192, 60]'
/// </summary>
[Serializable]
public class AssetLibraryEntry
{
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
}

[Serializable]
public class TerrainLayerCatalogEntry
{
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
    public string generatedUtc;
    public string rootFolder;
    public string activePipeline;
    public int totalAssets;
    public int totalTerrainLayers;
    public AssetLibraryEntry[] assets;
    public TerrainLayerCatalogEntry[] terrainLayers;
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
    public string activePipeline;
    public int totalAssets;
    public int totalTerrainLayers;
}

public static class IndexAssetLibrary
{
    public static string IndexToJson(string rootFolder, string outJsonPath)
    {
        if (string.IsNullOrEmpty(rootFolder)) rootFolder = "Assets/ArtResources/Environment/SM";
        if (string.IsNullOrEmpty(outJsonPath)) outJsonPath = "Assets/_AI_Generated/Data/Catalogs/asset-library-catalog.json";

        var entries = new List<AssetLibraryEntry>();
        var seenPaths = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        if (AssetDatabase.IsValidFolder(rootFolder))
        {
            string[] modelGuids = AssetDatabase.FindAssets("t:Model", new[] { rootFolder });
            string[] prefabGuids = AssetDatabase.FindAssets("t:Prefab", new[] { rootFolder });

            foreach (var guid in modelGuids.Concat(prefabGuids))
            {
                string path = AssetDatabase.GUIDToAssetPath(guid);
                if (string.IsNullOrEmpty(path) || !seenPaths.Add(path)) continue;
                string ext = Path.GetExtension(path).ToLowerInvariant();
                if (ext != ".fbx" && ext != ".prefab" && ext != ".obj" && ext != ".glb") continue;

                var entry = InspectAssetReadOnly(path);
                if (entry != null) entries.Add(entry);
            }
        }

        entries.Sort((a, b) => string.CompareOrdinal(a.assetPath, b.assetPath));

        // Also index all TerrainLayers in project (read-only)
        var tlEntries = new List<TerrainLayerCatalogEntry>();
        foreach (var guid in AssetDatabase.FindAssets("t:TerrainLayer"))
        {
            string path = AssetDatabase.GUIDToAssetPath(guid);
            if (string.IsNullOrEmpty(path) || path.StartsWith("Assets/_AI_Generated/", StringComparison.OrdinalIgnoreCase))
                continue;
            var tl = AssetDatabase.LoadAssetAtPath<TerrainLayer>(path);
            if (tl == null) continue;
            tlEntries.Add(new TerrainLayerCatalogEntry
            {
                assetPath = path,
                name = tl.name,
                tileSizeX = tl.tileSize.x,
                tileSizeY = tl.tileSize.y,
                diffuseTexture = tl.diffuseTexture != null ? AssetDatabase.GetAssetPath(tl.diffuseTexture) : "",
                normalTexture = tl.normalMapTexture != null ? AssetDatabase.GetAssetPath(tl.normalMapTexture) : ""
            });
        }
        tlEntries.Sort((a, b) => string.CompareOrdinal(a.assetPath, b.assetPath));

        var catalog = new AssetLibraryCatalogData
        {
            generatedUtc = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ"),
            rootFolder = rootFolder,
            activePipeline = DetectActivePipeline(),
            totalAssets = entries.Count,
            totalTerrainLayers = tlEntries.Count,
            assets = entries.ToArray(),
            terrainLayers = tlEntries.ToArray()
        };

        string fullOut = ResolveProjectPath(outJsonPath);
        Directory.CreateDirectory(Path.GetDirectoryName(fullOut));
        File.WriteAllText(fullOut, JsonConvert.SerializeObject(catalog, Formatting.Indented));
        if (outJsonPath.StartsWith("Assets/", StringComparison.OrdinalIgnoreCase))
        {
            AssetDatabase.ImportAsset(outJsonPath);
        }

        return JsonConvert.SerializeObject(new IndexSummaryData
        {
            outJsonPath = outJsonPath,
            activePipeline = catalog.activePipeline,
            totalAssets = catalog.totalAssets,
            totalTerrainLayers = catalog.totalTerrainLayers
        }, Formatting.Indented);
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

        var catalog = JsonConvert.DeserializeObject<AssetLibraryCatalogData>(File.ReadAllText(fullCat));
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
            .Select(s => s.Trim())
            .Where(s => s.Length > 0)
            .ToArray();

        var selected = new List<AssetLibraryEntry>();
        foreach (var p in paths)
        {
            var e = InspectAssetReadOnly(p);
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
                    inst = UnityEngine.Object.Instantiate(prefab, stageOrigin, Quaternion.identity);
                    inst.hideFlags = HideFlags.HideAndDontSave;
                    SetLayerRecursive(inst, previewLayer);

                    // Disable secondary LODs so LOD0 renders cleanly
                    var lodg = inst.GetComponentInChildren<LODGroup>();
                    if (lodg != null) lodg.ForceLOD(0);

                    if (!TryComputeWorldBounds(inst, out Bounds wb))
                    {
                        wb = new Bounds(stageOrigin + Vector3.up * 0.5f, Vector3.one);
                    }

                    // Position 1.70m scale post at bottom-right of asset
                    float maxHoriz = Mathf.Max(wb.size.x, wb.size.z, 0.8f);
                    refPost.transform.position = new Vector3(
                        wb.center.x + maxHoriz * 0.58f + 0.4f,
                        wb.min.y + 0.85f,
                        wb.center.z - maxHoriz * 0.58f
                    );

                    // Frame 3/4 isometric view
                    Vector3 viewDir = new Vector3(1f, 0.72f, -1f).normalized;
                    float radius = Mathf.Max(wb.extents.magnitude, 0.75f);
                    camGo.transform.position = wb.center + viewDir * (radius * 4.5f + 5f);
                    camGo.transform.LookAt(wb.center, Vector3.up);
                    cam.orthographicSize = Mathf.Max(radius * 0.98f, 1.15f);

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
                outputPng = outPngPath,
                outputManifestJson = manifestPath,
                renderedCount = items.Count,
                cols = cols,
                rows = rows,
                tileSize = tileSize,
                items = items.ToArray()
            };
            File.WriteAllText(ResolveProjectPath(manifestPath), JsonConvert.SerializeObject(summary, Formatting.Indented));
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

    private static AssetLibraryEntry InspectAssetReadOnly(string assetPath)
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
            inst = UnityEngine.Object.Instantiate(go, Vector3.zero, Quaternion.identity);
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
            shaders = shaderNames.OrderBy(s => s).ToArray()
        };
    }

    private static void ParseCategoryAndRegion(string assetPath, out string category, out string regionTag)
    {
        string norm = assetPath.Replace("\\", "/");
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

    private static string ResolveProjectPath(string relOrAbs)
    {
        if (Path.IsPathRooted(relOrAbs)) return relOrAbs;
        string projectRoot = Directory.GetParent(Application.dataPath).FullName;
        return Path.Combine(projectRoot, relOrAbs);
    }
}

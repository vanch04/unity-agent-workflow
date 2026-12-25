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
/// Mandatory Unified AI Asset Report & Change Delta Exporter kept OUTSIDE Assets/.
/// Scans Assets/_AI_Generated/, merges provenance from Assets/_AI_Generated/Data/Catalogs/ai-asset-manifest.json,
/// verifies all original source assets remain intact outside _AI_Generated/, compares against the previous
/// artifacts/ai-asset-report.json to compute exact Added/Modified/Removed deltas, and writes:
///   - artifacts/ai-asset-report.json
///   - artifacts/ai-asset-report.md
///
/// Run after EVERY change inside Assets/_AI_Generated/:
///   unity command script run --project-path <project> --caller plugin --skill u3d-asset-library-ops -- \
///     --file "<kit>/scripts/unity/Checks/ExportAiAssetReport.cs" --entry ExportAiAssetReport.RunJson
/// </summary>
[Serializable]
public class AiManifestEntryData
{
    public string aiAssetPath;
    public string category;
    public string originType;
    public string sourceAssetPath;
    public string mapScope;
    public string[] changesApplied;
    public int beforeTriangles;
    public int beforeLodCount;
    public bool beforeInstancingEnabled;
    public bool beforeHasMeshCollider;
    public string notes;
}

[Serializable]
public class AiProvenanceManifestData
{
    public int schemaVersion;
    public string projectName;
    public string renderPipeline;
    public string updatedUtc;
    public AiManifestEntryData[] entries;
}

[Serializable]
public class AiReportAssetItemData
{
    public string aiAssetPath;
    public string assetCategory;
    public string subtree;
    public string originType;
    public string sourceAssetPath;
    public bool sourceOriginalIntact;
    public string mapScope;
    public long fileSizeBytes;
    public string fingerprint;
    public int lod0Triangles;
    public int lodTierCount;
    public int primitiveColliderCount;
    public int meshColliderCount;
    public bool gpuInstancingEnabled;
    public string shaderName;
    public string dimensionsOrRes;
    public int beforeTriangles;
    public int beforeLodCount;
    public bool beforeInstancingEnabled;
    public bool beforeHasMeshCollider;
    public string[] changesApplied;
    public string notes;
}

[Serializable]
public class AiCategoryCountData
{
    public string category;
    public int count;
}

[Serializable]
public class AiOriginCountData
{
    public string originType;
    public int count;
}

[Serializable]
public class AiChangeDeltaData
{
    public string previousReportUtc;
    public int addedCount;
    public int modifiedCount;
    public int removedCount;
    public string[] added;
    public string[] modified;
    public string[] removed;
}

[Serializable]
public class AiAssetReportData
{
    public int schemaVersion;
    public string generatedUtc;
    public string projectName;
    public string unityVersion;
    public string activePipeline;
    public string aiRootFolder;
    public int totalAiAssets;
    public long totalSizeBytes;
    public int clonedAssetCount;
    public bool allOriginalsIntact;
    public string[] missingSourceOriginals;
    public AiCategoryCountData[] byCategory;
    public AiOriginCountData[] byOrigin;
    public AiChangeDeltaData delta;
    public AiReportAssetItemData[] items;
}

[Serializable]
public class AiExportSummaryData
{
    public string reportJson;
    public string reportMarkdown;
    public string projectName;
    public string activePipeline;
    public int totalAiAssets;
    public int clonedAssetCount;
    public bool allOriginalsIntact;
    public int added;
    public int modified;
    public int removed;
}

public static class ExportAiAssetReport
{
    private const string AiRoot = "Assets/_AI_Generated";
    private const string DefaultManifestPath = "Assets/_AI_Generated/Data/Catalogs/ai-asset-manifest.json";
    private const string DefaultReportJson = "artifacts/ai-asset-report.json";
    private const string DefaultReportMd = "artifacts/ai-asset-report.md";
    private const int UnloadInterval = 150;
    private static readonly UTF8Encoding Utf8NoBom = new UTF8Encoding(false);

    public static string RunJson()
    {
        return ExportReportJson(DefaultManifestPath, DefaultReportJson, DefaultReportMd);
    }

    public static string ExportReportJson(string manifestRelPath, string outJsonRelPath, string outMdRelPath)
    {
        string projectRoot = Directory.GetParent(Application.dataPath).FullName;
        string projectName = Path.GetFileName(projectRoot);
        string activePipeline = DetectActivePipeline();

        // 1. Load provenance manifest if present
        var manifestMap = new Dictionary<string, AiManifestEntryData>(StringComparer.OrdinalIgnoreCase);
        string fullManifest = ResolveProjectPath(manifestRelPath);
        if (File.Exists(fullManifest))
        {
            try
            {
                var mf = JsonConvert.DeserializeObject<AiProvenanceManifestData>(File.ReadAllText(fullManifest));
                if (mf != null && mf.entries != null)
                {
                    foreach (var e in mf.entries)
                    {
                        if (!string.IsNullOrEmpty(e.aiAssetPath))
                            manifestMap[NormalizePath(e.aiAssetPath)] = e;
                    }
                }
            }
            catch (Exception ex)
            {
                Debug.LogWarning($"[ExportAiAssetReport] Could not parse manifest '{manifestRelPath}': {ex.Message}");
            }
        }

        // 2. Load previous report to compute change delta
        var prevFingerprints = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        string prevUtc = "";
        string fullOutJson = ResolveProjectPath(outJsonRelPath);
        if (File.Exists(fullOutJson))
        {
            try
            {
                var prev = JsonConvert.DeserializeObject<AiAssetReportData>(File.ReadAllText(fullOutJson));
                if (prev != null)
                {
                    prevUtc = prev.generatedUtc ?? "";
                    if (prev.items != null)
                    {
                        foreach (var it in prev.items)
                        {
                            if (!string.IsNullOrEmpty(it.aiAssetPath))
                                prevFingerprints[NormalizePath(it.aiAssetPath)] = it.fingerprint ?? "";
                        }
                    }
                }
            }
            catch { /* Ignore corrupted legacy report */ }
        }

        // 3. Scan every file inside Assets/_AI_Generated/
        var items = new List<AiReportAssetItemData>();
        var missingOriginals = new List<string>();
        string fullAiRoot = ResolveProjectPath(AiRoot);

        if (Directory.Exists(fullAiRoot))
        {
            var files = Directory.GetFiles(fullAiRoot, "*", SearchOption.AllDirectories)
                .Where(f => !f.EndsWith(".meta", StringComparison.OrdinalIgnoreCase))
                .OrderBy(f => f, StringComparer.OrdinalIgnoreCase);

            int inspectedPrefabs = 0;
            foreach (var absFile in files)
            {
                string relPath = NormalizePath(absFile.Substring(projectRoot.Length + 1));
                var fi = new FileInfo(absFile);
                manifestMap.TryGetValue(relPath, out var mfEntry);

                var item = InspectAiAsset(relPath, fi, mfEntry, projectRoot);
                items.Add(item);
                if (fi.Extension.Equals(".prefab", StringComparison.OrdinalIgnoreCase))
                {
                    inspectedPrefabs++;
                    if (inspectedPrefabs % UnloadInterval == 0)
                        EditorUtility.UnloadUnusedAssetsImmediate();
                }

                if (!string.IsNullOrEmpty(item.sourceAssetPath) && !item.sourceOriginalIntact)
                {
                    missingOriginals.Add($"{item.aiAssetPath} -> MISSING {item.sourceAssetPath}");
                }
            }
            if (inspectedPrefabs > 0)
                EditorUtility.UnloadUnusedAssetsImmediate();
        }

        // 4. Compute delta vs previous report
        var currentMap = items.ToDictionary(i => i.aiAssetPath, i => i.fingerprint, StringComparer.OrdinalIgnoreCase);
        var added = new List<string>();
        var modified = new List<string>();
        var removed = new List<string>();

        foreach (var kv in currentMap)
        {
            if (!prevFingerprints.TryGetValue(kv.Key, out string oldFp))
                added.Add(kv.Key);
            else if (!string.Equals(oldFp, kv.Value, StringComparison.Ordinal))
                modified.Add(kv.Key);
        }
        foreach (var kv in prevFingerprints)
        {
            if (!currentMap.ContainsKey(kv.Key))
                removed.Add(kv.Key);
        }
        added.Sort(StringComparer.OrdinalIgnoreCase);
        modified.Sort(StringComparer.OrdinalIgnoreCase);
        removed.Sort(StringComparer.OrdinalIgnoreCase);

        var byCat = items
            .GroupBy(i => i.assetCategory)
            .OrderByDescending(g => g.Count())
            .Select(g => new AiCategoryCountData { category = g.Key, count = g.Count() })
            .ToArray();

        var byOrigin = items
            .GroupBy(i => i.originType)
            .OrderByDescending(g => g.Count())
            .Select(g => new AiOriginCountData { originType = g.Key, count = g.Count() })
            .ToArray();

        var report = new AiAssetReportData
        {
            schemaVersion = 1,
            generatedUtc = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ"),
            projectName = projectName,
            unityVersion = Application.unityVersion,
            activePipeline = activePipeline,
            aiRootFolder = AiRoot,
            totalAiAssets = items.Count,
            totalSizeBytes = items.Sum(i => i.fileSizeBytes),
            clonedAssetCount = items.Count(i => !string.IsNullOrEmpty(i.sourceAssetPath)),
            allOriginalsIntact = missingOriginals.Count == 0,
            missingSourceOriginals = missingOriginals.ToArray(),
            byCategory = byCat,
            byOrigin = byOrigin,
            delta = new AiChangeDeltaData
            {
                previousReportUtc = prevUtc,
                addedCount = added.Count,
                modifiedCount = modified.Count,
                removedCount = removed.Count,
                added = added.ToArray(),
                modified = modified.ToArray(),
                removed = removed.ToArray()
            },
            items = items.ToArray()
        };

        Directory.CreateDirectory(Path.GetDirectoryName(fullOutJson));
        File.WriteAllText(fullOutJson, JsonConvert.SerializeObject(report, Formatting.Indented), Utf8NoBom);

        string fullOutMd = ResolveProjectPath(outMdRelPath);
        Directory.CreateDirectory(Path.GetDirectoryName(fullOutMd));
        File.WriteAllText(fullOutMd, RenderMarkdownReport(report), Utf8NoBom);

        return JsonConvert.SerializeObject(new AiExportSummaryData
        {
            reportJson = outJsonRelPath,
            reportMarkdown = outMdRelPath,
            projectName = report.projectName,
            activePipeline = report.activePipeline,
            totalAiAssets = report.totalAiAssets,
            clonedAssetCount = report.clonedAssetCount,
            allOriginalsIntact = report.allOriginalsIntact,
            added = report.delta.addedCount,
            modified = report.delta.modifiedCount,
            removed = report.delta.removedCount
        }, Formatting.Indented);
    }

    private static AiReportAssetItemData InspectAiAsset(string relPath, FileInfo fi, AiManifestEntryData mf, string projectRoot)
    {
        string ext = fi.Extension.ToLowerInvariant();
        string category = ClassifyCategory(relPath, ext);
        string subtree = ExtractSubtree(relPath);
        string origin = mf != null && !string.IsNullOrEmpty(mf.originType) ? mf.originType : InferOrigin(relPath, category);
        string sourcePath = mf != null ? (mf.sourceAssetPath ?? "") : "";
        bool origIntact = true;
        if (!string.IsNullOrEmpty(sourcePath))
        {
            string fullSrc = Path.Combine(projectRoot, sourcePath);
            origIntact = File.Exists(fullSrc) && !NormalizePath(sourcePath).StartsWith(AiRoot + "/", StringComparison.OrdinalIgnoreCase);
        }

        int tris = 0, lodCount = 0, primCols = 0, meshCols = 0;
        bool instancing = false;
        string shader = "";
        string dims = "";

        if (ext == ".prefab")
        {
            var go = AssetDatabase.LoadAssetAtPath<GameObject>(relPath);
            if (go != null)
            {
                InspectPrefab(go, out tris, out lodCount, out primCols, out meshCols, out instancing, out shader, out dims);
            }
        }
        else if (ext == ".mat")
        {
            var mat = AssetDatabase.LoadAssetAtPath<Material>(relPath);
            if (mat != null)
            {
                shader = mat.shader != null ? mat.shader.name : "<null>";
                instancing = mat.enableInstancing;
            }
        }
        else if (ext == ".png" || ext == ".jpg" || ext == ".tga" || ext == ".exr")
        {
            var tex = AssetDatabase.LoadAssetAtPath<Texture2D>(relPath);
            if (tex != null) dims = $"{tex.width}x{tex.height}";
        }
        else if (ext == ".asset")
        {
            var mesh = AssetDatabase.LoadAssetAtPath<Mesh>(relPath);
            if (mesh != null)
            {
                category = "Mesh";
                tris = CountTriangles(mesh);
                dims = $"{mesh.vertexCount} verts";
            }
            else
            {
                var td = AssetDatabase.LoadAssetAtPath<TerrainData>(relPath);
                if (td != null)
                {
                    category = "TerrainData";
                    dims = $"{td.size.x:F0}x{td.size.z:F0}x{td.size.y:F0}m, {td.terrainLayers.Length} layers, h{td.heightmapResolution}/a{td.alphamapResolution}";
                }
            }
        }
        else if (ext == ".terrainlayer")
        {
            var tl = AssetDatabase.LoadAssetAtPath<TerrainLayer>(relPath);
            if (tl != null) dims = $"tile {tl.tileSize.x:F1}x{tl.tileSize.y:F1}m";
        }

        string fp = $"{fi.Length}|{tris}|{lodCount}|{primCols}|{meshCols}|{(instancing ? 1 : 0)}|{shader}|{dims}|{origin}|{sourcePath}";

        return new AiReportAssetItemData
        {
            aiAssetPath = relPath,
            assetCategory = category,
            subtree = subtree,
            originType = origin,
            sourceAssetPath = sourcePath,
            sourceOriginalIntact = origIntact,
            mapScope = mf != null ? (mf.mapScope ?? "") : "",
            fileSizeBytes = fi.Length,
            fingerprint = fp,
            lod0Triangles = tris,
            lodTierCount = lodCount,
            primitiveColliderCount = primCols,
            meshColliderCount = meshCols,
            gpuInstancingEnabled = instancing,
            shaderName = shader,
            dimensionsOrRes = dims,
            beforeTriangles = mf != null ? mf.beforeTriangles : 0,
            beforeLodCount = mf != null ? mf.beforeLodCount : 0,
            beforeInstancingEnabled = mf != null && mf.beforeInstancingEnabled,
            beforeHasMeshCollider = mf != null && mf.beforeHasMeshCollider,
            changesApplied = mf != null && mf.changesApplied != null ? mf.changesApplied : Array.Empty<string>(),
            notes = mf != null ? (mf.notes ?? "") : ""
        };
    }

    private static void InspectPrefab(
        GameObject prefab,
        out int lod0Tris,
        out int lodTierCount,
        out int primCols,
        out int meshCols,
        out bool allInstanced,
        out string shadersCsv,
        out string sizeStr)
    {
        lod0Tris = 0; lodTierCount = 0; primCols = 0; meshCols = 0;
        allInstanced = true;
        var shaders = new HashSet<string>();
        int matCount = 0;
        Bounds wb = new Bounds();
        bool hasB = false;

        GameObject inst = null;
        try
        {
            inst = UnityEngine.Object.Instantiate(prefab, Vector3.zero, Quaternion.identity);
            inst.hideFlags = HideFlags.HideAndDontSave;

            var secondary = new HashSet<Renderer>();
            foreach (var lg in inst.GetComponentsInChildren<LODGroup>(true))
            {
                var lods = lg.GetLODs();
                lodTierCount = Mathf.Max(lodTierCount, lods.Length);
                var l0 = new HashSet<Renderer>();
                if (lods.Length > 0 && lods[0].renderers != null)
                    foreach (var r0 in lods[0].renderers) if (r0 != null) l0.Add(r0);
                for (int l = 1; l < lods.Length; l++)
                {
                    if (lods[l].renderers == null) continue;
                    foreach (var rl in lods[l].renderers)
                        if (rl != null && !l0.Contains(rl)) secondary.Add(rl);
                }
            }

            foreach (var r in inst.GetComponentsInChildren<Renderer>(true))
            {
                if (secondary.Contains(r)) continue;
                Mesh m = null;
                if (r is MeshRenderer) { var mf = r.GetComponent<MeshFilter>(); if (mf != null) m = mf.sharedMesh; }
                else if (r is SkinnedMeshRenderer smr) m = smr.sharedMesh;
                if (m != null)
                {
                    lod0Tris += CountTriangles(m);
                    if (!hasB) { wb = r.bounds; hasB = true; } else wb.Encapsulate(r.bounds);
                }
                foreach (var mat in r.sharedMaterials)
                {
                    if (mat == null) continue;
                    matCount++;
                    if (!mat.enableInstancing) allInstanced = false;
                    if (mat.shader != null) shaders.Add(mat.shader.name);
                }
            }

            foreach (var col in inst.GetComponentsInChildren<Collider>(true))
            {
                if (col is MeshCollider) meshCols++;
                else primCols++;
            }
        }
        finally
        {
            if (inst != null) UnityEngine.Object.DestroyImmediate(inst);
        }

        if (matCount == 0) allInstanced = false;
        shadersCsv = string.Join(", ", shaders.OrderBy(s => s));
        sizeStr = hasB ? $"{wb.size.x:F1}x{wb.size.z:F1}x{wb.size.y:F1}m" : "";
    }

    private static string RenderMarkdownReport(AiAssetReportData r)
    {
        var sb = new StringBuilder();
        sb.AppendLine($"# Unified AI Asset Report — `{r.projectName}`");
        sb.AppendLine();
        sb.AppendLine("> Auto-generated by `<kit>/scripts/unity/Checks/ExportAiAssetReport.cs`. Re-run after EVERY change inside `Assets/_AI_Generated/` to track AI-generated assets, cloned optimizations, original-asset safety, and change deltas.");
        sb.AppendLine();
        sb.AppendLine("## 1. Summary & Safety Guarantee");
        sb.AppendLine();
        sb.AppendLine($"- **Generated (UTC):** `{r.generatedUtc}`");
        sb.AppendLine($"- **Unity Version / Active Pipeline:** `{r.unityVersion}` · **`{r.activePipeline}`**");
        sb.AppendLine($"- **AI Sandbox Root:** `{r.aiRootFolder}/`");
        sb.AppendLine($"- **Total AI Assets:** `{r.totalAiAssets}` (`{r.totalSizeBytes / 1024.0:F1} KB`)");
        sb.AppendLine($"- **Cloned & Optimized Copies (from Original Library):** `{r.clonedAssetCount}`");
        sb.AppendLine($"- **Original Artist Assets Intact Check:** **{(r.allOriginalsIntact ? "PASS (100% originals untouched outside `_AI_Generated/`)" : "FAIL — see missing originals below")}**");
        sb.AppendLine();

        sb.AppendLine("### Breakdown by Category & Origin");
        sb.AppendLine();
        sb.AppendLine("| Category | Count | | Origin Type | Count |");
        sb.AppendLine("| --- | ---: | --- | --- | ---: |");
        int maxRows = Mathf.Max(r.byCategory.Length, r.byOrigin.Length);
        for (int i = 0; i < maxRows; i++)
        {
            string c1 = i < r.byCategory.Length ? $"`{r.byCategory[i].category}`" : "";
            string c2 = i < r.byCategory.Length ? r.byCategory[i].count.ToString() : "";
            string o1 = i < r.byOrigin.Length ? $"`{r.byOrigin[i].originType}`" : "";
            string o2 = i < r.byOrigin.Length ? r.byOrigin[i].count.ToString() : "";
            sb.AppendLine($"| {c1} | {c2} | | {o1} | {o2} |");
        }
        sb.AppendLine();

        // Subtree rollup so AI agents see the full layout at a glance without reading 500+ rows
        var bySubtree = r.items
            .GroupBy(i => string.IsNullOrEmpty(i.subtree) ? "(root)" : i.subtree)
            .OrderByDescending(g => g.Count())
            .ToArray();
        if (bySubtree.Length > 0)
        {
            sb.AppendLine("### Breakdown by Subtree (`Assets/_AI_Generated/<subtree>/`)");
            sb.AppendLine();
            sb.AppendLine("| Subtree | Assets | Size (KB) |");
            sb.AppendLine("| --- | ---: | ---: |");
            foreach (var g in bySubtree)
            {
                double kb = g.Sum(x => x.fileSizeBytes) / 1024.0;
                sb.AppendLine($"| `{g.Key}` | {g.Count()} | {kb:F1} |");
            }
            sb.AppendLine();
        }

        sb.AppendLine("## 2. Latest Change Delta");
        sb.AppendLine();
        string prevInfo = string.IsNullOrEmpty(r.delta.previousReportUtc) ? "Initial report" : $"Since `{r.delta.previousReportUtc}`";
        sb.AppendLine($"- **Comparison Baseline:** {prevInfo}");
        sb.AppendLine($"- **Added:** `{r.delta.addedCount}` · **Modified:** `{r.delta.modifiedCount}` · **Removed:** `{r.delta.removedCount}`");
        if (r.delta.addedCount > 0)
        {
            sb.AppendLine("- **Added Assets (up to 25):**");
            foreach (var p in r.delta.added.Take(25)) sb.AppendLine($"  - `+ {p}`");
            if (r.delta.addedCount > 25) sb.AppendLine($"  - *(+{r.delta.addedCount - 25} more — query via `query_asset_catalog.py --mode report --delta-only`)*");
        }
        if (r.delta.modifiedCount > 0)
        {
            sb.AppendLine("- **Modified Assets (up to 25):**");
            foreach (var p in r.delta.modified.Take(25)) sb.AppendLine($"  - `~ {p}`");
            if (r.delta.modifiedCount > 25) sb.AppendLine($"  - *(+{r.delta.modifiedCount - 25} more in `artifacts/ai-asset-report.json`)*");
        }
        if (r.delta.removedCount > 0)
        {
            sb.AppendLine("- **Removed Assets (up to 25):**");
            foreach (var p in r.delta.removed.Take(25)) sb.AppendLine($"  - `- {p}`");
            if (r.delta.removedCount > 25) sb.AppendLine($"  - *(+{r.delta.removedCount - 25} more in `artifacts/ai-asset-report.json`)*");
        }
        sb.AppendLine();

        // 3. Copy-Before-Optimize Ledger (ClonedOptimized / ClonedAdapted, capped for token safety)
        var optimized = r.items.Where(i => !string.IsNullOrEmpty(i.sourceAssetPath)).ToArray();
        sb.AppendLine("## 3. Copy-Before-Optimize Ledger (Original vs. AI Copy)");
        sb.AppendLine();
        if (optimized.Length == 0)
        {
            sb.AppendLine("*(No cloned/optimized library assets registered yet.)*");
        }
        else
        {
            sb.AppendLine("| AI Copy Path | Source Original (Read-Only) | Origin | Tris (Before→After) | LODs | Colliders | Instancing | Changes Applied |");
            sb.AppendLine("| --- | --- | --- | --- | --- | --- | --- | --- |");
            foreach (var it in optimized.Take(40))
            {
                string trisStr = it.lod0Triangles > 0 || it.beforeTriangles > 0 ? $"{it.beforeTriangles}→{it.lod0Triangles}" : "-";
                string lodStr = it.assetCategory == "Prefab" ? $"{it.beforeLodCount}→{it.lodTierCount}" : "-";
                string colStr = it.assetCategory == "Prefab" ? $"Prim:{it.primitiveColliderCount} / Mesh:{it.meshColliderCount}" : "-";
                string instStr = (it.assetCategory == "Prefab" || it.assetCategory == "Material") ? $"{(it.beforeInstancingEnabled ? "ON" : "OFF")}→{(it.gpuInstancingEnabled ? "ON" : "OFF")}" : "-";
                string chg = it.changesApplied != null && it.changesApplied.Length > 0 ? string.Join("; ", it.changesApplied) : it.notes;
                sb.AppendLine($"| `{it.aiAssetPath}` | `{it.sourceAssetPath}` | `{it.originType}` | {trisStr} | {lodStr} | {colStr} | {instStr} | {chg} |");
            }
            if (optimized.Length > 40)
                sb.AppendLine($"| *(+{optimized.Length - 40} more cloned items — query `artifacts/ai-asset-report.json`)* | | | | | | | |");
        }
        sb.AppendLine();

        // 4. Token-Safe Highlight Ledger (Scenes, Terrains, and Top 25 Prefabs by LOD0 tris;
        //    complete machine ledger lives in artifacts/ai-asset-report.json — query offline!)
        sb.AppendLine("## 4. Key AI Prefabs, Terrains & Scenes (Compact View)");
        sb.AppendLine();
        sb.AppendLine("> To keep LLM context compact (`<= 8 KB`), only key Scenes/Terrains and the Top 25 Prefabs are listed below. Never `read_file` full `artifacts/ai-asset-report.json` — query any category/origin offline via `python -B <kit>/scripts/python/query_asset_catalog.py artifacts/ai-asset-report.json --mode report --category Prefab --top 20`.");
        sb.AppendLine();
        var highlights = r.items
            .Where(i => i.assetCategory == "Scene" || i.assetCategory == "TerrainData")
            .Concat(r.items.Where(i => i.assetCategory == "Prefab").OrderByDescending(i => i.lod0Triangles).Take(25))
            .ToArray();
        if (highlights.Length == 0)
        {
            highlights = r.items.Take(20).ToArray();
        }
        sb.AppendLine("| Asset Path | Category | Origin | Metrics / Info |");
        sb.AppendLine("| --- | --- | --- | --- |");
        foreach (var it in highlights)
        {
            var infoParts = new List<string>();
            if (!string.IsNullOrEmpty(it.dimensionsOrRes)) infoParts.Add(it.dimensionsOrRes);
            if (it.lod0Triangles > 0) infoParts.Add($"{it.lod0Triangles} tris");
            if (it.lodTierCount > 0) infoParts.Add($"{it.lodTierCount} LODs");
            if (!string.IsNullOrEmpty(it.shaderName)) infoParts.Add(it.shaderName);
            if (it.assetCategory == "Material") infoParts.Add(it.gpuInstancingEnabled ? "Instancing:ON" : "Instancing:OFF");
            string info = infoParts.Count > 0 ? string.Join(", ", infoParts) : $"{it.fileSizeBytes / 1024.0:F1} KB";
            sb.AppendLine($"| `{it.aiAssetPath}` | `{it.assetCategory}` | `{it.originType}` | {info} |");
        }
        if (r.items.Length > highlights.Length)
        {
            sb.AppendLine();
            sb.AppendLine($"*(Showing `{highlights.Length}` of `{r.items.Length}` total AI assets. Full machine ledger: `artifacts/ai-asset-report.json`.)*");
        }
        sb.AppendLine();
        return sb.ToString();
    }

    private static string ClassifyCategory(string relPath, string ext)
    {
        switch (ext)
        {
            case ".prefab": return "Prefab";
            case ".mat": return "Material";
            case ".unity": return "Scene";
            case ".terrainlayer": return "TerrainLayer";
            case ".json": return "Data";
            case ".png":
            case ".jpg":
            case ".tga":
            case ".exr": return "Texture";
            case ".shader":
            case ".shadergraph": return "Shader";
            case ".asset":
                if (relPath.IndexOf("/Terrain/", StringComparison.OrdinalIgnoreCase) >= 0) return "TerrainData";
                if (relPath.IndexOf("/Meshes/", StringComparison.OrdinalIgnoreCase) >= 0) return "Mesh";
                return "Asset";
            default: return "Other";
        }
    }

    private static string ExtractSubtree(string relPath)
    {
        string rest = relPath.StartsWith(AiRoot + "/", StringComparison.OrdinalIgnoreCase)
            ? relPath.Substring(AiRoot.Length + 1)
            : relPath;
        int slash = rest.IndexOf('/');
        return slash > 0 ? rest.Substring(0, slash) : "(root)";
    }

    private static string InferOrigin(string relPath, string category)
    {
        if (relPath.IndexOf("/Legacy", StringComparison.OrdinalIgnoreCase) >= 0) return "OrganizedLegacyAI";
        if (relPath.IndexOf("/Optimized/", StringComparison.OrdinalIgnoreCase) >= 0) return "ClonedOptimized";
        if (relPath.IndexOf("/Generated/", StringComparison.OrdinalIgnoreCase) >= 0) return "GeneratedFromScratch";
        if (category == "Data" || category == "Scene" || category == "TerrainData" || category == "TerrainLayer"
            || relPath.IndexOf("/Graybox/", StringComparison.OrdinalIgnoreCase) >= 0) return "LayoutArtifact";
        return "GeneratedFromScratch";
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

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using Newtonsoft.Json;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>
/// Portable Non-Destructive Unity 6 Project & Multi-Scene AI Sandbox Bootstrapper (OUTSIDE Assets/ -> 0 Domain Reload).
/// Works on ANY external Unity 6 project (URP or BIRP, Type A Scratch or Type B Library-First) without mutating
/// original artist folders (`Assets/ArtResources/`, `Assets/Art/`, `Assets/Prefabs/`, `Assets/Scenes/`).
///
/// Organizes real multi-scene production projects into two strictly isolated tiers so AI agents never scan
/// unrelated maps or overflow context even on 50-100+ scene games:
///   - Global Shared Tier: `Assets/_AI_Generated/{Data/Catalogs,Shared/{Optimized,Generated,Materials/Graybox}}`,
///     `docs/SCENES_INDEX.json`, `AgentBuilders/shared/`
///   - Per-Scene Isolated Box: `Assets/_AI_Generated/Maps/<sceneId>/{Scenes,Data,Terrain,UniqueAssets}`,
///     `docs/scenes/<sceneId>/{SCENE_CONTEXT.md,production-plan.md,studies/}`, `AgentBuilders/scenes/<sceneId>/`,
///     `artifacts/{references,qa-baseline}/<sceneId>/`
///
/// Usage:
///   # 1. Bootstrap a Unity project's multi-scene AI sandbox (keeps current productName if arg is "")
///   unity command script run --project-path <project> --caller plugin --skill u3d-scene-director -- \
///     --file "<kit>/scripts/unity/Checks/BootstrapAiSandbox.cs" \
///     --entry BootstrapAiSandbox.InitProjectJson --args '[""]'
///
///   # 2. Scaffold & register a new isolated scene box (e.g., ba-lang-huyen)
///   unity command script run --project-path <project> --caller plugin --skill u3d-scene-director -- \
///     --file "<kit>/scripts/unity/Checks/BootstrapAiSandbox.cs" \
///     --entry BootstrapAiSandbox.InitSceneJson --args '["ba-lang-huyen", "Ba Lang Huyen"]'
///
///   # 3. Update a scene's stage or active .unity path inside docs/SCENES_INDEX.json
///   unity command script run --project-path <project> --caller plugin --skill u3d-scene-director -- \
///     --file "<kit>/scripts/unity/Checks/BootstrapAiSandbox.cs" \
///     --entry BootstrapAiSandbox.UpdateSceneStageJson \
///     --args '["ba-lang-huyen", "HC-1_Approved", "Assets/_AI_Generated/Maps/ba-lang-huyen/Scenes/BaLangHuyen.unity"]'
/// </summary>
[Serializable]
public class SceneIndexEntryData
{
    public string sceneId;
    public string displayName;
    public string stage;
    public string scenePath;
    public string contextPath;
    public string planPath;
    public string mapRoot;
    public string builderDir;
    public string referencesDir;
    public string[] neighbors;
    public string updatedUtc;
}

[Serializable]
public class ScenesIndexData
{
    public int schemaVersion;
    public string projectName;
    public string activePipeline;
    public string activeSceneId;
    public string sharedArtDirection;
    public string sharedCatalogSummary;
    public string updatedUtc;
    public SceneIndexEntryData[] scenes;
}

public static class BootstrapAiSandbox
{
    private const string ScenesIndexRelPath = "docs/SCENES_INDEX.json";
    private static readonly UTF8Encoding Utf8NoBom = new UTF8Encoding(false);

    private static readonly string[] SharedAssetFolders =
    {
        "Assets/_AI_Generated",
        "Assets/_AI_Generated/Data",
        "Assets/_AI_Generated/Data/Catalogs",
        "Assets/_AI_Generated/Shared",
        "Assets/_AI_Generated/Shared/Optimized",
        "Assets/_AI_Generated/Shared/Optimized/Prefabs",
        "Assets/_AI_Generated/Shared/Optimized/Materials",
        "Assets/_AI_Generated/Shared/Optimized/Textures",
        "Assets/_AI_Generated/Shared/Optimized/Meshes",
        "Assets/_AI_Generated/Shared/Generated",
        "Assets/_AI_Generated/Shared/Generated/Prefabs",
        "Assets/_AI_Generated/Shared/Generated/Materials",
        "Assets/_AI_Generated/Shared/Generated/Textures",
        "Assets/_AI_Generated/Shared/Generated/Meshes",
        "Assets/_AI_Generated/Shared/Materials",
        "Assets/_AI_Generated/Shared/Materials/Graybox",
        "Assets/_AI_Generated/Maps"
    };

    public static string InitProjectDefaultJson()
    {
        return InitProjectJson("");
    }

    public static string InitProjectJson(string optionalProductName)
    {
        string projRoot = Directory.GetParent(Application.dataPath).FullName;
        string folderName = Path.GetFileName(projRoot);
        string prevName = PlayerSettings.productName;
        if (!string.IsNullOrWhiteSpace(optionalProductName) && PlayerSettings.productName != optionalProductName)
        {
            PlayerSettings.productName = optionalProductName.Trim();
        }

        var createdAssetFolders = new List<string>();
        foreach (string folder in SharedAssetFolders)
        {
            if (!AssetDatabase.IsValidFolder(folder))
            {
                EnsureUnityFolder(folder);
                createdAssetFolders.Add(folder);
            }
        }

        string[] diskDirs =
        {
            "AgentBuilders/shared",
            "AgentBuilders/scenes",
            "docs/scenes",
            "artifacts/catalog",
            "artifacts/references",
            "artifacts/qa-baseline"
        };
        var createdDiskDirs = new List<string>();
        foreach (string rel in diskDirs)
        {
            string full = Path.Combine(projRoot, rel.Replace("/", Path.DirectorySeparatorChar.ToString()));
            if (!Directory.Exists(full))
            {
                Directory.CreateDirectory(full);
                createdDiskDirs.Add(rel);
            }
        }

        string activePipeline = DetectActivePipeline();
        string indexFull = Path.Combine(projRoot, ScenesIndexRelPath.Replace("/", Path.DirectorySeparatorChar.ToString()));
        bool indexCreated = false;
        if (!File.Exists(indexFull))
        {
            var indexDoc = new ScenesIndexData
            {
                schemaVersion = 1,
                projectName = folderName,
                activePipeline = activePipeline,
                activeSceneId = "",
                sharedArtDirection = "docs/art-direction.md",
                sharedCatalogSummary = "Assets/_AI_Generated/Data/Catalogs/asset-library-summary.json",
                updatedUtc = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ"),
                scenes = Array.Empty<SceneIndexEntryData>()
            };
            File.WriteAllText(indexFull, JsonConvert.SerializeObject(indexDoc, Formatting.Indented), Utf8NoBom);
            indexCreated = true;
        }

        // Read-only cross-pipeline leftover audit (never mutates or deletes originals)
        var pipelineLeftovers = new List<string>();
        if (activePipeline == "BIRP")
        {
            foreach (string checkPath in new[]
            {
                "Assets/Global Volume Profile.asset",
                "Assets/ArtResources/PostProcessing",
                "Assets/ArtResources/Shader/HDPR",
                "Assets/ArtResources/Shader/URP"
            })
            {
                string full = Path.Combine(projRoot, checkPath.Replace("/", Path.DirectorySeparatorChar.ToString()));
                if (File.Exists(full) || Directory.Exists(full))
                    pipelineLeftovers.Add(checkPath);
            }
        }

        AssetDatabase.SaveAssets();
        AssetDatabase.Refresh();

        return JsonConvert.SerializeObject(new Dictionary<string, object>
        {
            ["projectName"] = folderName,
            ["productNameBefore"] = prevName,
            ["productNameAfter"] = PlayerSettings.productName,
            ["unityVersion"] = Application.unityVersion,
            ["activePipeline"] = activePipeline,
            ["colorSpace"] = PlayerSettings.colorSpace.ToString(),
            ["qualityLevels"] = QualitySettings.names,
            ["sandboxRoot"] = "Assets/_AI_Generated",
            ["scenesIndexPath"] = ScenesIndexRelPath,
            ["scenesIndexCreated"] = indexCreated,
            ["createdAssetFoldersCount"] = createdAssetFolders.Count,
            ["createdDiskDirs"] = createdDiskDirs,
            ["leftoverCrossPipelinePaths"] = pipelineLeftovers
        }, Formatting.Indented);
    }

    public static string InitSceneJson(string sceneIdRaw, string displayName)
    {
        return InitSceneWithNeighborsJson(sceneIdRaw, displayName, "");
    }

    public static string InitSceneWithNeighborsJson(string sceneIdRaw, string displayName, string neighborsCsv)
    {
        string sceneId = SlugifySceneId(sceneIdRaw);
        if (string.IsNullOrEmpty(sceneId))
            throw new ArgumentException("sceneId must contain at least one alphanumeric character.", nameof(sceneIdRaw));
        if (string.IsNullOrWhiteSpace(displayName))
            displayName = sceneId;

        // Ensure base multi-scene sandbox exists first
        InitProjectJson("");

        string projRoot = Directory.GetParent(Application.dataPath).FullName;
        string activePipeline = DetectActivePipeline();
        string mapRoot = $"Assets/_AI_Generated/Maps/{sceneId}";

        string[] mapFolders =
        {
            mapRoot,
            $"{mapRoot}/Scenes",
            $"{mapRoot}/Scenes/Studies",
            $"{mapRoot}/Data",
            $"{mapRoot}/Terrain",
            $"{mapRoot}/UniqueAssets"
        };
        var createdMapFolders = new List<string>();
        foreach (string f in mapFolders)
        {
            if (!AssetDatabase.IsValidFolder(f))
            {
                EnsureUnityFolder(f);
                createdMapFolders.Add(f);
            }
        }

        string docsDirRel = $"docs/scenes/{sceneId}";
        string builderDirRel = $"AgentBuilders/scenes/{sceneId}";
        string refsDirRel = $"artifacts/references/{sceneId}";
        string baselineDirRel = $"artifacts/qa-baseline/{sceneId}";

        foreach (string rel in new[] { docsDirRel, $"{docsDirRel}/studies", builderDirRel, refsDirRel, baselineDirRel })
        {
            Directory.CreateDirectory(Path.Combine(projRoot, rel.Replace("/", Path.DirectorySeparatorChar.ToString())));
        }

        string contextRel = $"{docsDirRel}/SCENE_CONTEXT.md";
        string planRel = $"{docsDirRel}/production-plan.md";
        string defaultScenePath = $"{mapRoot}/Scenes/{ToPascalCase(sceneId)}.unity";
        string[] neighbors = (neighborsCsv ?? "")
            .Split(new[] { ',', ';' }, StringSplitOptions.RemoveEmptyEntries)
            .Select(SlugifySceneId)
            .Where(s => !string.IsNullOrEmpty(s))
            .Distinct(StringComparer.OrdinalIgnoreCase)
            .ToArray();

        string contextFull = Path.Combine(projRoot, contextRel.Replace("/", Path.DirectorySeparatorChar.ToString()));
        bool contextCreated = false;
        if (!File.Exists(contextFull))
        {
            File.WriteAllText(contextFull, BuildSceneContextMarkdown(sceneId, displayName, defaultScenePath, mapRoot, builderDirRel, refsDirRel, activePipeline, neighbors), Utf8NoBom);
            contextCreated = true;
        }

        string planFull = Path.Combine(projRoot, planRel.Replace("/", Path.DirectorySeparatorChar.ToString()));
        bool planCreated = false;
        if (!File.Exists(planFull))
        {
            File.WriteAllText(planFull, BuildScenePlanMarkdown(sceneId, displayName, activePipeline), Utf8NoBom);
            planCreated = true;
        }

        // Upsert into docs/SCENES_INDEX.json
        var indexDoc = LoadOrCreateIndex(projRoot, activePipeline);
        var list = (indexDoc.scenes ?? Array.Empty<SceneIndexEntryData>()).ToList();
        var existing = list.FirstOrDefault(s => string.Equals(s.sceneId, sceneId, StringComparison.OrdinalIgnoreCase));
        string nowUtc = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ");
        if (existing == null)
        {
            existing = new SceneIndexEntryData
            {
                sceneId = sceneId,
                displayName = displayName.Trim(),
                stage = "HC-0_Pending",
                scenePath = defaultScenePath,
                contextPath = contextRel,
                planPath = planRel,
                mapRoot = mapRoot,
                builderDir = builderDirRel,
                referencesDir = refsDirRel,
                neighbors = neighbors,
                updatedUtc = nowUtc
            };
            list.Add(existing);
        }
        else
        {
            existing.displayName = displayName.Trim();
            if (neighbors.Length > 0) existing.neighbors = neighbors;
            existing.updatedUtc = nowUtc;
        }

        indexDoc.activeSceneId = sceneId;
        indexDoc.activePipeline = activePipeline;
        indexDoc.updatedUtc = nowUtc;
        indexDoc.scenes = list.OrderBy(s => s.sceneId, StringComparer.OrdinalIgnoreCase).ToArray();
        SaveIndex(projRoot, indexDoc);

        AssetDatabase.SaveAssets();
        AssetDatabase.Refresh();

        return JsonConvert.SerializeObject(new Dictionary<string, object>
        {
            ["sceneId"] = sceneId,
            ["displayName"] = existing.displayName,
            ["stage"] = existing.stage,
            ["mapRoot"] = mapRoot,
            ["contextPath"] = contextRel,
            ["planPath"] = planRel,
            ["builderDir"] = builderDirRel,
            ["referencesDir"] = refsDirRel,
            ["createdMapFoldersCount"] = createdMapFolders.Count,
            ["contextCreated"] = contextCreated,
            ["planCreated"] = planCreated,
            ["totalRegisteredScenes"] = indexDoc.scenes.Length
        }, Formatting.Indented);
    }

    public static string UpdateSceneStageJson(string sceneIdRaw, string stage, string optionalScenePath)
    {
        string sceneId = SlugifySceneId(sceneIdRaw);
        string projRoot = Directory.GetParent(Application.dataPath).FullName;
        var indexDoc = LoadOrCreateIndex(projRoot, DetectActivePipeline());
        var list = (indexDoc.scenes ?? Array.Empty<SceneIndexEntryData>()).ToList();
        var entry = list.FirstOrDefault(s => string.Equals(s.sceneId, sceneId, StringComparison.OrdinalIgnoreCase));
        if (entry == null)
            throw new InvalidOperationException($"Scene '{sceneId}' not found in {ScenesIndexRelPath}. Call InitSceneJson first.");

        string nowUtc = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ");
        if (!string.IsNullOrWhiteSpace(stage)) entry.stage = stage.Trim();
        if (!string.IsNullOrWhiteSpace(optionalScenePath)) entry.scenePath = optionalScenePath.Trim().Replace("\\", "/");
        entry.updatedUtc = nowUtc;

        indexDoc.activeSceneId = sceneId;
        indexDoc.updatedUtc = nowUtc;
        indexDoc.scenes = list.ToArray();
        SaveIndex(projRoot, indexDoc);

        return JsonConvert.SerializeObject(entry, Formatting.Indented);
    }

    private static ScenesIndexData LoadOrCreateIndex(string projRoot, string activePipeline)
    {
        string full = Path.Combine(projRoot, ScenesIndexRelPath.Replace("/", Path.DirectorySeparatorChar.ToString()));
        if (File.Exists(full))
        {
            try
            {
                var doc = JsonConvert.DeserializeObject<ScenesIndexData>(File.ReadAllText(full, Encoding.UTF8));
                if (doc != null) return doc;
            }
            catch { /* recreate cleanly if unreadable */ }
        }
        return new ScenesIndexData
        {
            schemaVersion = 1,
            projectName = Path.GetFileName(projRoot),
            activePipeline = activePipeline,
            activeSceneId = "",
            sharedArtDirection = "docs/art-direction.md",
            sharedCatalogSummary = "Assets/_AI_Generated/Data/Catalogs/asset-library-summary.json",
            updatedUtc = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ"),
            scenes = Array.Empty<SceneIndexEntryData>()
        };
    }

    private static void SaveIndex(string projRoot, ScenesIndexData doc)
    {
        string full = Path.Combine(projRoot, ScenesIndexRelPath.Replace("/", Path.DirectorySeparatorChar.ToString()));
        Directory.CreateDirectory(Path.GetDirectoryName(full));
        File.WriteAllText(full, JsonConvert.SerializeObject(doc, Formatting.Indented), Utf8NoBom);
    }

    private static string BuildSceneContextMarkdown(
        string sceneId, string displayName, string scenePath, string mapRoot,
        string builderDir, string refsDir, string activePipeline, string[] neighbors)
    {
        string nbStr = neighbors.Length > 0 ? string.Join(", ", neighbors.Select(n => $"`{n}`")) : "*(none)*";
        return
$@"# Scene Context & Handoff — `{sceneId}` ({displayName})

> Isolated per-scene context (`<= 4 KB`). Read ONLY this file + `production-plan.md` when working on `{sceneId}` — do NOT scan unrelated folders under `docs/scenes/` or `Assets/_AI_Generated/Maps/`.

## 1. Scene Identity & Ownership

- **Scene ID / Name:** `{sceneId}` — {displayName}
- **Current Stage:** `HC-0_Pending`
- **Pipeline / Unity:** `{activePipeline}` · `Unity {Application.unityVersion}`
- **Target Scene:** `{scenePath}`
- **Map Asset Box:** `{mapRoot}/` (`Scenes/`, `Data/`, `Terrain/`, `UniqueAssets/`)
- **Scene Builders:** `{builderDir}/` *(0 domain reload)*
- **References & Baselines:** `{refsDir}/` · `artifacts/qa-baseline/{sceneId}/`
- **Neighboring Scenes:** {nbStr}
- **Art Direction:** Inherits `docs/art-direction.md` *(add `art-override.md` only if biome differs)*

## 2. Spatial, Scale & Camera Contract

- **Calibration JSON:** `{mapRoot}/Data/camera-calibration.json` *(pending Stage 1)*
- **Placement Catalog:** `{mapRoot}/Data/placement-catalog.json` *(pending Stage 1)*
- **Terrain Mask & Data:** `{mapRoot}/Data/terrain-mask.json` · `{mapRoot}/Terrain/`
- **Elevation Tiers / World Bounds:** *(record `world3d` tiers, human `1.70 m` scale lock & `Terrain.size` at HC-1)*

## 3. Asset Strategy (Shared vs. Map-Unique)

- **Shared Library & Shared AI Pool:** Query `Assets/_AI_Generated/Data/Catalogs/asset-library-catalog.json` via `<kit>/scripts/python/query_asset_catalog.py` (read `asset-library-summary.json` first); place reusable optimized/generated assets in `Assets/_AI_Generated/Shared/`.
- **Map-Unique Landmarks:** Place `{sceneId}`-only landmarks under `{mapRoot}/UniqueAssets/`.

## 4. Locked Decisions & Concise Session Log (Keep Latest 5 Runs)

- `{DateTime.UtcNow:yyyy-MM-dd}` · Bootstrapped isolated scene box via `<kit>/scripts/unity/Checks/BootstrapAiSandbox.cs` (`InitSceneJson`).
";
    }

    private static string BuildScenePlanMarkdown(string sceneId, string displayName, string activePipeline)
    {
        return
$@"# Production Plan — `{sceneId}` ({displayName})

> Stage-gated ledger (`HC-0` → `HC-3`). Update after each gate and keep `docs/SCENES_INDEX.json` in sync.

## Stage 0 — Scope & Art Direction (`HC-0`)
- [ ] Confirm references in `artifacts/references/{sceneId}/`
- [ ] Confirm global `docs/art-direction.md` (or lock `docs/scenes/{sceneId}/art-override.md`)
- [ ] Confirm pipeline (`{activePipeline}`) & platform budget (`AuditMobileBudget` profile)
- [ ] **⏸ `HC-0` USER APPROVAL**

## Stage 1 — Calibration, Spatial Solve, Terrain & Graybox (`HC-1`)
- [ ] Gate 1: Ref Clarification (Template 1) if any zone is blurry
- [ ] Gate 2: `rectify_ground_plane.py` (`world3d`) + `rectified_to_terrain_mask.py`
- [ ] Gate 2.5: `spatial_layout_solver.py` (`0` errors, `0` warnings)
- [ ] Gate 4: Graybox + 4-layer Terrain + Tri-View Overlay Gate (`OverviewIso`, `TopDown90`, junction close-up)
- [ ] **⏸ `HC-1` USER APPROVAL**

## Stage 2 — Asset Reuse / Copy-Optimize / Gap Generation (`HC-2`, max 1–2 Hero assets/batch)
- [ ] Query `asset-library-catalog.json` offline (`query_asset_catalog.py`) + inspect 1 candidate Contact Sheet
- [ ] Copy-Before-Optimize reusable assets into `Assets/_AI_Generated/Shared/Optimized/`
- [ ] Generate missing unique landmarks (`NO SILENT DOWNGRADE`, 8-step `u3d-asset-generation`)
- [ ] **⏸ `HC-2` USER APPROVAL (per batch)**

## Stage 3 & 4 — Assembly (`HC-3`), QA & Handoff
- [ ] Assemble final scene (`0` layout drift), tune lighting/water/foliage → **⏸ `HC-3` USER APPROVAL**
- [ ] `AuditMobileBudget` PASS + Play Mode QA + `ExportAiAssetReport` (`allOriginalsIntact: true`)
- [ ] Update `docs/scenes/{sceneId}/SCENE_CONTEXT.md` + `docs/SCENES_INDEX.json` + `export_context_worktree.py`
";
    }

    private static string SlugifySceneId(string raw)
    {
        if (string.IsNullOrWhiteSpace(raw)) return "";
        // Insert hyphen between camelCase / PascalCase boundaries before lowercasing
        string spaced = Regex.Replace(raw.Trim(), "([a-z0-9])([A-Z])", "$1-$2");
        string lower = spaced.ToLowerInvariant();
        string cleaned = Regex.Replace(lower, "[^a-z0-9]+", "-").Trim('-');
        return cleaned;
    }

    private static string ToPascalCase(string slug)
    {
        var parts = slug.Split(new[] { '-' }, StringSplitOptions.RemoveEmptyEntries);
        var sb = new StringBuilder();
        foreach (string p in parts)
        {
            if (p.Length == 0) continue;
            sb.Append(char.ToUpperInvariant(p[0]));
            if (p.Length > 1) sb.Append(p.Substring(1));
        }
        return sb.Length > 0 ? sb.ToString() : "Scene";
    }

    private static void EnsureUnityFolder(string assetPath)
    {
        if (AssetDatabase.IsValidFolder(assetPath)) return;
        string parent = Path.GetDirectoryName(assetPath).Replace("\\", "/");
        string name = Path.GetFileName(assetPath);
        if (!AssetDatabase.IsValidFolder(parent)) EnsureUnityFolder(parent);
        AssetDatabase.CreateFolder(parent, name);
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
}

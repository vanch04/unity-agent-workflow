using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using Newtonsoft.Json;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;

/// <summary>
/// Read-only Unity 6 Play Mode verification probe kept OUTSIDE Assets/ (0 domain reload, zero debug hooks in production).
/// Run via unity-cli + com.unity.pipeline:
///   unity command script run --project-path "<project>" \
///     --file "<kit>/scripts/unity/Checks/SampleSceneProbe.cs" --entry SampleSceneProbe.SnapshotJson
///
///   unity command script run --project-path "<project>" \
///     --file "<kit>/scripts/unity/Checks/SampleSceneProbe.cs" --entry SampleSceneProbe.AuditGroundingJson \
///     --args '["DirectPlaced_Slots", 0.005]'
/// </summary>
public static class SampleSceneProbe
{
    [Serializable]
    private class SnapshotPayload
    {
        public string unityVersion;
        public string graphicsDeviceType;
        public string qualityTier;
        public bool isPlaying;
        public int frameCount;
        public float timeSeconds;
        public int screenWidth;
        public int screenHeight;
        public string[] loadedScenes;
        public int activeRendererCount;
        public CameraPose camera;
        public LookdevIntegrity lookdev;
    }

    [Serializable]
    private class LookdevIntegrity
    {
        public int volumeCount;
        public int volumeNonNullComponents;
        public int volumeNullComponents;
        public bool hasAcesTonemapping;
        public float sunIntensity;
        public float sunShadowStrength;
        public float ambientSkyLuma;
        public float ambientGroundLuma;
        public float colorContrast;
        public float colorSaturation;
        public float smhShadowsW;
        public bool gradingBlackCrushSafe;
        public string[] doubleDarkenedMaterials;
        public string[] glossyPlasticMaterials;
        public string[] recalculatedNormalMapMeshes;
        public float shadowDistance;
        public float cascade0RangeMeters;
        public float orthoCameraDistance;
        public bool orthoShadowReachable;
        public bool fogEnabled;
        public string fogMode;
        public float fogStartDistance;
        public float fogEndDistance;
        public bool orthoFogSafe;
        public int terrainCount;
        public string[] terrainAntiTileMissingKeywords;
        public bool passed;
        public string[] issues;
    }

    [Serializable]
    private class Vec3Dto
    {
        public float x;
        public float y;
        public float z;
        public static Vec3Dto From(Vector3 v) => new Vec3Dto { x = v.x, y = v.y, z = v.z };
    }

    [Serializable]
    private class CameraPose
    {
        public string name;
        public bool orthographic;
        public float orthographicSize;
        public float fieldOfView;
        public Vec3Dto position;
        public Vec3Dto eulerAngles;
    }

    [Serializable]
    private class GroundingEntry
    {
        public string name;
        public Vec3Dto position;
        public float maxGapMeters;
        public bool passed;
        public string hitSurface;
    }

    [Serializable]
    private class GroundingReport
    {
        public string rootName;
        public float maxAllowedGapMeters;
        public int checkedCount;
        public int failedCount;
        public bool passed;
        public GroundingEntry[] entries;
    }

    /// <summary>
    /// Captures a comparable Play Mode RuntimeMetrics snapshot (`playmode-snapshot.json` for qa_precheck.py / qa-level).
    /// </summary>
    public static string SnapshotJson()
    {
        var scenes = new List<string>();
        for (int i = 0; i < SceneManager.sceneCount; i++)
        {
            var s = SceneManager.GetSceneAt(i);
            if (s.isLoaded) scenes.Add(s.name);
        }

#if UNITY_6000_7_OR_NEWER
        var renderers = UnityEngine.Object.FindObjectsByType<Renderer>();
#else
        var renderers = UnityEngine.Object.FindObjectsByType<Renderer>(FindObjectsSortMode.None);
#endif
        int activeRenderers = 0;
        for (int i = 0; i < renderers.Length; i++)
        {
            if (renderers[i].enabled && renderers[i].gameObject.activeInHierarchy)
            {
                activeRenderers++;
            }
        }

        var cam = Camera.main;
        var pose = cam != null
            ? new CameraPose
            {
                name = cam.name,
                orthographic = cam.orthographic,
                orthographicSize = cam.orthographicSize,
                fieldOfView = cam.fieldOfView,
                position = Vec3Dto.From(cam.transform.position),
                eulerAngles = Vec3Dto.From(cam.transform.eulerAngles)
            }
            : new CameraPose { name = "<none>" };

        var qualityNames = QualitySettings.names;
        var qualityIdx = QualitySettings.GetQualityLevel();
        var qualityTier = (qualityIdx >= 0 && qualityIdx < qualityNames.Length)
            ? qualityNames[qualityIdx]
            : qualityIdx.ToString();

        var lookdev = InspectLookdevIntegrity(cam);

        var payload = new SnapshotPayload
        {
            unityVersion = Application.unityVersion,
            graphicsDeviceType = SystemInfo.graphicsDeviceType.ToString(),
            qualityTier = qualityTier,
            isPlaying = EditorApplication.isPlaying,
            frameCount = Time.frameCount,
            timeSeconds = Time.time,
            screenWidth = Screen.width,
            screenHeight = Screen.height,
            loadedScenes = scenes.ToArray(),
            activeRendererCount = activeRenderers,
            camera = pose,
            lookdev = lookdev
        };

        return JsonConvert.SerializeObject(payload, Formatting.Indented);
    }

    /// <summary>
    /// Standalone 0-token LookDev integrity audit (VolumeProfile sub-asset persistence, URP/BIRP ortho shadow reach,
    /// ortho linear fog clearance, anti-black-crush daylight lighting/grading bounds, and Anti-Tile terrain keywords).
    /// </summary>
    public static string AuditLookdevJson()
    {
        return JsonConvert.SerializeObject(InspectLookdevIntegrity(Camera.main, "daylight"), Formatting.Indented);
    }

    public static string AuditLookdevForMoodJson(string mood)
    {
        return JsonConvert.SerializeObject(InspectLookdevIntegrity(Camera.main, string.IsNullOrEmpty(mood) ? "daylight" : mood), Formatting.Indented);
    }

    private static float ColorLuma(Color c)
    {
        return 0.299f * c.r + 0.587f * c.g + 0.114f * c.b;
    }

    private static bool TryReadVolumeParam<T>(object comp, string fieldName, out T value)
    {
        value = default(T);
        if (comp == null) return false;
        var f = comp.GetType().GetField(fieldName, BindingFlags.Public | BindingFlags.Instance);
        var param = f != null ? f.GetValue(comp) : null;
        if (param == null) return false;
        var ovProp = param.GetType().GetProperty("overrideState", BindingFlags.Public | BindingFlags.Instance);
        var ovField = param.GetType().GetField("overrideState", BindingFlags.Public | BindingFlags.Instance);
        bool overridden = ovProp != null ? (bool)ovProp.GetValue(param, null) : (ovField != null && (bool)ovField.GetValue(param));
        if (!overridden) return false;
        var valProp = param.GetType().GetProperty("value", BindingFlags.Public | BindingFlags.Instance);
        var valField = param.GetType().GetField("value", BindingFlags.Public | BindingFlags.Instance);
        object raw = valProp != null ? valProp.GetValue(param, null) : (valField != null ? valField.GetValue(param) : null);
        if (raw is T typed)
        {
            value = typed;
            return true;
        }
        return false;
    }

    private static LookdevIntegrity InspectLookdevIntegrity(Camera cam, string mood = "daylight")
    {
        var issues = new List<string>();
        bool isDarkMood = !string.IsNullOrEmpty(mood) &&
            (mood.IndexOf("night", StringComparison.OrdinalIgnoreCase) >= 0 ||
             mood.IndexOf("dark", StringComparison.OrdinalIgnoreCase) >= 0 ||
             mood.IndexOf("dungeon", StringComparison.OrdinalIgnoreCase) >= 0);

        int volCount = 0;
        int volNonNull = 0;
        int volNull = 0;
        bool hasAces = false;
        float colorContrast = 0f;
        float colorSaturation = 0f;
        float smhShadowsW = 0f;
        float smhShadowsRgbMin = 1f;
        bool hasSmhShadows = false;

        // Inspect URP/HDRP Global/Local Volumes via reflection (keeps this probe 100% pipeline-agnostic for BIRP + URP).
        var volType = Type.GetType("UnityEngine.Rendering.Volume, Unity.RenderPipelines.Core.Runtime");
        if (volType != null)
        {
#if UNITY_6000_7_OR_NEWER
            var vols = UnityEngine.Object.FindObjectsByType(volType);
#else
            var vols = UnityEngine.Object.FindObjectsByType(volType, FindObjectsSortMode.None);
#endif
            var profProp = volType.GetProperty("sharedProfile", BindingFlags.Public | BindingFlags.Instance);
            var profField = volType.GetField("sharedProfile", BindingFlags.Public | BindingFlags.Instance);
            foreach (var v in vols)
            {
                if (v == null) continue;
                var comp = v as Behaviour;
                if (comp != null && (!comp.enabled || !comp.gameObject.activeInHierarchy)) continue;
                volCount++;
                var prof = profProp != null ? profProp.GetValue(v, null) : (profField != null ? profField.GetValue(v) : null);
                if (prof == null) continue;
                var compsField = prof.GetType().GetField("components", BindingFlags.Public | BindingFlags.Instance);
                var compsProp = prof.GetType().GetProperty("components", BindingFlags.Public | BindingFlags.Instance);
                var compsList = (compsField != null ? compsField.GetValue(prof) : compsProp?.GetValue(prof, null)) as IList;
                if (compsList == null) continue;
                for (int i = 0; i < compsList.Count; i++)
                {
                    var item = compsList[i];
                    if (item == null || item.Equals(null))
                    {
                        volNull++;
                    }
                    else
                    {
                        volNonNull++;
                        string tname = item.GetType().Name;
                        if (tname.IndexOf("Tonemapping", StringComparison.OrdinalIgnoreCase) >= 0)
                        {
                            var modeField = item.GetType().GetField("mode", BindingFlags.Public | BindingFlags.Instance);
                            var modeParam = modeField != null ? modeField.GetValue(item) : null;
                            var valProp = modeParam != null ? modeParam.GetType().GetProperty("value", BindingFlags.Public | BindingFlags.Instance) : null;
                            var val = valProp != null ? valProp.GetValue(modeParam, null) : null;
                            if (val != null && val.ToString().IndexOf("ACES", StringComparison.OrdinalIgnoreCase) >= 0)
                                hasAces = true;
                        }
                        else if (tname.IndexOf("ColorAdjustments", StringComparison.OrdinalIgnoreCase) >= 0)
                        {
                            if (TryReadVolumeParam<float>(item, "contrast", out float cVal))
                                colorContrast = cVal;
                            if (TryReadVolumeParam<float>(item, "saturation", out float sVal))
                                colorSaturation = sVal;
                        }
                        else if (tname.IndexOf("ShadowsMidtonesHighlights", StringComparison.OrdinalIgnoreCase) >= 0)
                        {
                            if (TryReadVolumeParam<Vector4>(item, "shadows", out Vector4 shVal))
                            {
                                hasSmhShadows = true;
                                smhShadowsW = shVal.w;
                                smhShadowsRgbMin = Mathf.Min(shVal.x, Mathf.Min(shVal.y, shVal.z));
                            }
                        }
                    }
                }
            }
        }
        if (volNull > 0 || (volCount > 0 && volNonNull == 0))
            issues.Add($"Broken/empty VolumeProfile detected ({volNonNull} non-null, {volNull} null sub-assets). Call AssetDatabase.AddObjectToAsset(comp, profile) before AssetDatabase.SaveAssets().");
        else if (volType != null && (QualitySettings.renderPipeline != null || GraphicsSettings.currentRenderPipeline != null) && volCount == 0)
            issues.Add("No active Volume component found in scene (Global Volume missing or disabled) -> ACES Tonemapping & color grading inactive.");

        // Anti-black-crush daylight lighting & post-processing bounds (L-PBR-10)
        Light sunLight = RenderSettings.sun;
        if (sunLight == null || !sunLight.enabled || !sunLight.gameObject.activeInHierarchy)
        {
#if UNITY_6000_7_OR_NEWER
            var lights = UnityEngine.Object.FindObjectsByType<Light>();
#else
            var lights = UnityEngine.Object.FindObjectsByType<Light>(FindObjectsSortMode.None);
#endif
            float bestInt = -1f;
            foreach (var l in lights)
            {
                if (l != null && l.enabled && l.gameObject.activeInHierarchy && l.type == LightType.Directional && l.intensity > bestInt)
                {
                    bestInt = l.intensity;
                    sunLight = l;
                }
            }
        }
        float sunIntensity = sunLight != null ? sunLight.intensity : 0f;
        float sunShadowStrength = (sunLight != null && sunLight.shadows != LightShadows.None) ? sunLight.shadowStrength : 0f;

        Color skyCol = RenderSettings.ambientMode == AmbientMode.Flat ? RenderSettings.ambientLight : RenderSettings.ambientSkyColor;
        Color gndCol = RenderSettings.ambientMode == AmbientMode.Flat ? RenderSettings.ambientLight : RenderSettings.ambientGroundColor;
        float ambientSkyLuma = ColorLuma(skyCol);
        float ambientGroundLuma = ColorLuma(gndCol);

        var blackCrushIssues = new List<string>();
        if (!isDarkMood)
        {
            if (sunShadowStrength > 0.78f)
                blackCrushIssues.Add($"Directional sun.shadowStrength={sunShadowStrength:F2} (> 0.78) crushes cast tree/arch shadows to ink-black (target 0.50..0.68).");
            if (RenderSettings.ambientMode != AmbientMode.Skybox && ambientSkyLuma < 0.42f)
                blackCrushIssues.Add($"Ambient sky luma={ambientSkyLuma:F2} (< 0.42) starves shaded faces of daylight sky fill (target >= 0.52).");
            if (RenderSettings.ambientMode == AmbientMode.Trilight && ambientGroundLuma < 0.22f)
                blackCrushIssues.Add($"Ambient ground luma={ambientGroundLuma:F2} (< 0.22) crushes undersides/boulders/trunks to dead black (target >= 0.28).");
            if (hasAces && colorContrast > 16f)
                blackCrushIssues.Add($"ColorAdjustments.contrast={colorContrast:F1} (> 16) stacked over ACES tonemapping crushes mid-shadows to charcoal (target 0..12).");
            if (colorSaturation < -14f)
                blackCrushIssues.Add($"ColorAdjustments.saturation={colorSaturation:F1} (< -14) globally desaturates the entire scene into muddy grey-brown (fix individual terrain/plate textures instead of global negative saturation).");
            if (hasSmhShadows && (smhShadowsW < -0.06f || smhShadowsRgbMin < 0.85f))
                blackCrushIssues.Add($"ShadowsMidtonesHighlights.shadows=({smhShadowsRgbMin:F2} minRGB, w={smhShadowsW:F2}) crushes shadows black (target RGB >= 0.92, w >= -0.02).");
        }
        bool gradingBlackCrushSafe = blackCrushIssues.Count == 0;
        foreach (var bci in blackCrushIssues) issues.Add(bci);

        // Detect double-darkened textured materials, glossy/plastic matte materials, misconfigured _WaterLevel wet gloss,
        // AND baked-normal-map FBX meshes mistakenly imported with Calculate Normals instead of Import (breaks tangent-space baking!).
        var doubleDarkList = new List<string>();
        var glossyPlasticList = new List<string>();
        var recalcNormalList = new List<string>();
        var seenMats = new HashSet<Material>();
        var seenNormalAssets = new HashSet<string>();
        string[] matteTokens = { "stone", "granite", "plaster", "cliff", "rock", "karst", "bark", "dirt", "grass", "moss", "plinth", "slab", "quay", "wall", "slate" };
        string[] woodTokens = { "wood", "timber", "lacquer", "frieze", "trim", "bridge", "door", "plank" };
#if UNITY_6000_7_OR_NEWER
        var allMrs = UnityEngine.Object.FindObjectsByType<MeshRenderer>();
#else
        var allMrs = UnityEngine.Object.FindObjectsByType<MeshRenderer>(FindObjectsSortMode.None);
#endif
        foreach (var mr in allMrs)
        {
            if (mr == null || !mr.enabled || !mr.gameObject.activeInHierarchy) continue;
            var mats = mr.sharedMaterials;
            if (mats == null) continue;
            bool hasNormalMap = false;
            float objY = mr.bounds.center.y;
            for (int mi = 0; mi < mats.Length; mi++)
            {
                var mat = mats[mi];
                if (mat != null && mat.HasProperty("_BumpMap") && mat.GetTexture("_BumpMap") != null)
                    hasNormalMap = true;
                if (mat == null || !seenMats.Add(mat) || mat.shader == null) continue;
                string shN = mat.shader.name ?? "";
                bool isWeathered = shN.IndexOf("WeatheredArch", StringComparison.OrdinalIgnoreCase) >= 0;
                bool isLit = shN.IndexOf("Universal Render Pipeline/Lit", StringComparison.OrdinalIgnoreCase) >= 0 ||
                             shN.IndexOf("Standard", StringComparison.OrdinalIgnoreCase) == 0;
                if (!isWeathered && !isLit) continue;
                string mName = mat.name ?? "";
                string lowName = mName.ToLowerInvariant();
                if (lowName.Contains("shadow") || lowName.Contains("proxy") || lowName.StartsWith("gb_") || lowName.Contains("glow"))
                    continue;
                Texture baseTex = mat.HasProperty("_BaseMap") ? mat.GetTexture("_BaseMap")
                    : (mat.HasProperty("_MainTex") ? mat.GetTexture("_MainTex") : null);
                if (baseTex != null)
                {
                    Color bc = mat.HasProperty("_BaseColor") ? mat.GetColor("_BaseColor")
                        : (mat.HasProperty("_Color") ? mat.GetColor("_Color") : Color.white);
                    float bcLuma = ColorLuma(bc);
                    if (bcLuma < 0.44f)
                        doubleDarkList.Add($"{mName}(luma={bcLuma:F2})");
                }
                // Matte/wood specular & underwater wet-gloss guard (L-PBR-10)
                float sm = mat.HasProperty("_Smoothness") ? mat.GetFloat("_Smoothness") : 0f;
                float met = mat.HasProperty("_Metallic") ? mat.GetFloat("_Metallic") : 0f;
                bool isMatteCat = false;
                for (int ti = 0; ti < matteTokens.Length; ti++) if (lowName.Contains(matteTokens[ti])) { isMatteCat = true; break; }
                bool isWoodCat = false;
                for (int ti = 0; ti < woodTokens.Length; ti++) if (lowName.Contains(woodTokens[ti])) { isWoodCat = true; break; }
                if (met < 0.15f && isMatteCat && sm > 0.34f)
                    glossyPlasticList.Add($"{mName}(matte _Smoothness={sm:F2}>0.34)");
                else if (met < 0.15f && isWoodCat && sm > 0.44f)
                    glossyPlasticList.Add($"{mName}(wood _Smoothness={sm:F2}>0.44)");
                if (isWeathered && mat.HasProperty("_WaterLevel") && mat.HasProperty("_WetStrength") && mat.HasProperty("_WetSmoothnessBoost"))
                {
                    float wl = mat.GetFloat("_WaterLevel");
                    float ws = mat.GetFloat("_WetStrength");
                    float wsb = mat.GetFloat("_WetSmoothnessBoost");
                    if (ws > 0.30f && wsb > 0.16f && objY < wl - 0.5f && !lowName.Contains("submerged") && !lowName.Contains("quay"))
                        glossyPlasticList.Add($"{mName}(dry mesh Y={objY:F1}m < _WaterLevel={wl:F1}m gets +{wsb:F2} wet gloss)");
                }
            }
            if (hasNormalMap)
            {
                var mf = mr.GetComponent<MeshFilter>();
                if (mf != null && mf.sharedMesh != null)
                {
                    string meshPath = AssetDatabase.GetAssetPath(mf.sharedMesh);
                    if (!string.IsNullOrEmpty(meshPath) && meshPath.EndsWith(".fbx", StringComparison.OrdinalIgnoreCase) && seenNormalAssets.Add(meshPath))
                    {
                        var imp = AssetImporter.GetAtPath(meshPath) as ModelImporter;
                        if (imp != null && imp.importNormals != ModelImporterNormals.Import)
                            recalcNormalList.Add($"{System.IO.Path.GetFileName(meshPath)}(importNormals={imp.importNormals})");
                    }
                }
            }
        }
        // Check TerrainLayer excessive smoothness (> 0.18 on matte ground)
        var terrains = Terrain.activeTerrains ?? Array.Empty<Terrain>();
        for (int i = 0; i < terrains.Length; i++)
        {
            var t = terrains[i];
            if (t == null || t.terrainData == null || t.terrainData.terrainLayers == null) continue;
            var tls = t.terrainData.terrainLayers;
            for (int l = 0; l < tls.Length; l++)
            {
                if (tls[l] == null) continue;
                string tln = tls[l].name ?? "";
                string lowTl = tln.ToLowerInvariant();
                if (lowTl.Contains("ice") || lowTl.Contains("water")) continue;
                if (tls[l].smoothness > 0.18f || tls[l].maskMapRemapMax.w > 0.22f)
                    glossyPlasticList.Add($"TerrainLayer:{tln}(sm={tls[l].smoothness:F2},remapMaxW={tls[l].maskMapRemapMax.w:F2})");
            }
        }
        if (!isDarkMood && doubleDarkList.Count > 0)
        {
            gradingBlackCrushSafe = false;
            issues.Add($"Double-darkened textured material(s) with _BaseColor luma < 0.44 on top of _BaseMap: {string.Join(", ", doubleDarkList.GetRange(0, Math.Min(6, doubleDarkList.Count)))} -> raises risk of charcoal/black meshes.");
        }
        if (glossyPlasticList.Count > 0)
        {
            issues.Add($"Overly glossy/plastic matte material(s) or dry meshes below _WaterLevel: {string.Join(", ", glossyPlasticList.GetRange(0, Math.Min(6, glossyPlasticList.Count)))} -> calibrate matte smoothness (stone/plaster <= 0.18, terrain <= 0.14, wood <= 0.28) and keep _WaterLevel at shoreline only.");
        }
        if (recalcNormalList.Count > 0)
        {
            issues.Add($"Normal-mapped FBX imported with Calculate Normals instead of Import (breaks Cycles tangent-space baking!): {string.Join(", ", recalcNormalList.GetRange(0, Math.Min(6, recalcNormalList.Count)))} -> set ModelImporter.importNormals = Import.");
        }

        // Resolve active shadowDistance & Cascade 0 range (URP asset via reflection, fallback QualitySettings.shadowDistance for BIRP).
        float shadowDist = QualitySettings.shadowDistance;
        float cascade0Range = shadowDist;
        var activeRp = QualitySettings.renderPipeline != null ? QualitySettings.renderPipeline : GraphicsSettings.currentRenderPipeline;
        if (activeRp != null)
        {
            var sdProp = activeRp.GetType().GetProperty("shadowDistance", BindingFlags.Public | BindingFlags.Instance);
            if (sdProp != null && sdProp.PropertyType == typeof(float))
                shadowDist = (float)sdProp.GetValue(activeRp, null);
            var ccProp = activeRp.GetType().GetProperty("shadowCascadeCount", BindingFlags.Public | BindingFlags.Instance);
            var c4Prop = activeRp.GetType().GetProperty("cascade4Split", BindingFlags.Public | BindingFlags.Instance);
            if (ccProp != null && (int)ccProp.GetValue(activeRp, null) == 4 && c4Prop != null && c4Prop.PropertyType == typeof(Vector3))
            {
                Vector3 c4 = (Vector3)c4Prop.GetValue(activeRp, null);
                cascade0Range = shadowDist * c4.x;
                if (shadowDist >= 200f && cascade0Range > 60f)
                    issues.Add($"URP 4-cascade shadow Cascade 0 stretches {cascade0Range:F1}m ({shadowDist:F0}m * {c4.x:F2} > 60m) -> close-up shadows wash out; tighten cascade4Split.x to 0.03..0.06.");
            }
        }

        // Compute distance from Orthographic Main Camera to terrain center (or world origin).
        Vector3 focusPt = Vector3.zero;
        if (terrains.Length > 0 && terrains[0] != null && terrains[0].terrainData != null)
        {
            Vector3 tp = terrains[0].transform.position;
            Vector3 ts = terrains[0].terrainData.size;
            focusPt = new Vector3(tp.x + ts.x * 0.5f, tp.y + ts.y * 0.35f, tp.z + ts.z * 0.5f);
        }
        float orthoCamDist = (cam != null && cam.orthographic) ? Vector3.Distance(cam.transform.position, focusPt) : 0f;
        bool orthoShadowOk = (cam == null || !cam.orthographic) || (shadowDist >= orthoCamDist * 0.90f);
        if (!orthoShadowOk)
            issues.Add($"Orthographic camera distance ({orthoCamDist:F1}m) exceeds shadowDistance ({shadowDist:F1}m) -> 0% directional shadows in isometric views.");

        bool fogOn = RenderSettings.fog;
        string fogModeStr = RenderSettings.fogMode.ToString();
        float fogStart = RenderSettings.fogStartDistance;
        float fogEnd = RenderSettings.fogEndDistance;
        bool orthoFogOk = !fogOn || cam == null || !cam.orthographic || RenderSettings.fogMode != FogMode.Linear || (fogStart >= orthoCamDist * 1.15f);
        if (!orthoFogOk)
            issues.Add($"Linear fog starts at {fogStart:F1}m while Orthographic camera is {orthoCamDist:F1}m away -> grey fog veil washes over playable terrain.");

        // Check Anti-Tile terrain materials have _NORMALMAP and _MASKMAP enabled (prevents flat normal-less ground).
        var missingKws = new List<string>();
        for (int i = 0; i < terrains.Length; i++)
        {
            var t = terrains[i];
            if (t == null || t.materialTemplate == null || t.terrainData == null) continue;
            var mat = t.materialTemplate;
            string shName = mat.shader != null ? mat.shader.name : "";
            if (shName.IndexOf("AntiTile", StringComparison.OrdinalIgnoreCase) < 0) continue;

            bool anyNormal = false;
            bool anyMask = false;
            var tls = t.terrainData.terrainLayers;
            if (tls != null)
            {
                for (int l = 0; l < tls.Length; l++)
                {
                    if (tls[l] == null) continue;
                    if (tls[l].normalMapTexture != null) anyNormal = true;
                    if (tls[l].maskMapTexture != null) anyMask = true;
                }
            }
            if (anyNormal && !mat.IsKeywordEnabled("_NORMALMAP"))
                missingKws.Add($"{mat.name}:_NORMALMAP");
            if (anyMask && !mat.IsKeywordEnabled("_MASKMAP"))
                missingKws.Add($"{mat.name}:_MASKMAP");
            if (t.drawInstanced && shName.IndexOf("URP", StringComparison.OrdinalIgnoreCase) >= 0 && !mat.IsKeywordEnabled("_TERRAIN_INSTANCED_PERPIXEL_NORMAL"))
                missingKws.Add($"{mat.name}:_TERRAIN_INSTANCED_PERPIXEL_NORMAL");
        }
        if (missingKws.Count > 0)
            issues.Add($"Anti-Tile terrain material missing shader keywords ({string.Join(", ", missingKws)}) -> terrain normals/AO compiled out.");

        return new LookdevIntegrity
        {
            volumeCount = volCount,
            volumeNonNullComponents = volNonNull,
            volumeNullComponents = volNull,
            hasAcesTonemapping = hasAces,
            sunIntensity = (float)Math.Round(sunIntensity, 2),
            sunShadowStrength = (float)Math.Round(sunShadowStrength, 2),
            ambientSkyLuma = (float)Math.Round(ambientSkyLuma, 3),
            ambientGroundLuma = (float)Math.Round(ambientGroundLuma, 3),
            colorContrast = (float)Math.Round(colorContrast, 1),
            colorSaturation = (float)Math.Round(colorSaturation, 1),
            smhShadowsW = (float)Math.Round(smhShadowsW, 3),
            gradingBlackCrushSafe = gradingBlackCrushSafe,
            doubleDarkenedMaterials = doubleDarkList.ToArray(),
            glossyPlasticMaterials = glossyPlasticList.ToArray(),
            recalculatedNormalMapMeshes = recalcNormalList.ToArray(),
            shadowDistance = (float)Math.Round(shadowDist, 2),
            cascade0RangeMeters = (float)Math.Round(cascade0Range, 2),
            orthoCameraDistance = (float)Math.Round(orthoCamDist, 2),
            orthoShadowReachable = orthoShadowOk,
            fogEnabled = fogOn,
            fogMode = fogModeStr,
            fogStartDistance = (float)Math.Round(fogStart, 2),
            fogEndDistance = (float)Math.Round(fogEnd, 2),
            orthoFogSafe = orthoFogOk,
            terrainCount = terrains.Length,
            terrainAntiTileMissingKeywords = missingKws.ToArray(),
            passed = issues.Count == 0,
            issues = issues.ToArray()
        };
    }

    /// <summary>
    /// Audits vertical ground contact under each direct child of rootObjectName using downward Physics.Raycasts
    /// (verifies building plinths/props sit cleanly on terrain or slabs within maxGapMeters, default 5 mm = 0.005 m).
    /// </summary>
    public static string AuditGroundingJson(string rootObjectName, float maxGapMeters)
    {
        var root = GameObject.Find(rootObjectName);
        if (root == null)
        {
            throw new ArgumentException($"Root GameObject '{rootObjectName}' not found in loaded scenes.");
        }

        var entries = new List<GroundingEntry>();
        int failed = 0;

        foreach (Transform child in root.transform)
        {
            var renderers = child.GetComponentsInChildren<Renderer>();
            if (renderers.Length == 0) continue;

            var bounds = renderers[0].bounds;
            for (int i = 1; i < renderers.Length; i++)
            {
                bounds.Encapsulate(renderers[i].bounds);
            }

            // Sample center + left/right base offsets for multi-point plinth/prop grounding.
            var footprintOffset = Mathf.Min(bounds.extents.x, bounds.extents.z) * 0.45f;
            var samples = new[]
            {
                new Vector3(bounds.center.x, bounds.min.y, bounds.center.z),
                new Vector3(bounds.center.x - footprintOffset, bounds.min.y, bounds.center.z),
                new Vector3(bounds.center.x + footprintOffset, bounds.min.y, bounds.center.z)
            };

            float worstGap = 0f;
            string hitSurface = "<miss>";
            bool anyHit = false;

            for (int s = 0; s < samples.Length; s++)
            {
                var origin = samples[s] + Vector3.up * 0.5f;
                var hits = Physics.RaycastAll(origin, Vector3.down, 2.0f);
                float bestDist = float.MaxValue;
                RaycastHit? groundHit = null;

                for (int h = 0; h < hits.Length; h++)
                {
                    if (hits[h].transform.IsChildOf(child)) continue;
                    if (hits[h].distance < bestDist)
                    {
                        bestDist = hits[h].distance;
                        groundHit = hits[h];
                    }
                }

                if (groundHit.HasValue)
                {
                    anyHit = true;
                    hitSurface = groundHit.Value.collider.name;
                    float gap = Mathf.Abs(samples[s].y - groundHit.Value.point.y);
                    if (gap > worstGap) worstGap = gap;
                }
                else
                {
                    worstGap = float.PositiveInfinity;
                }
            }

            bool ok = anyHit && worstGap <= maxGapMeters;
            if (!ok) failed++;

            entries.Add(new GroundingEntry
            {
                name = child.name,
                position = Vec3Dto.From(child.position),
                maxGapMeters = float.IsInfinity(worstGap) ? -1f : (float)Math.Round(worstGap, 4),
                passed = ok,
                hitSurface = hitSurface
            });
        }

        var report = new GroundingReport
        {
            rootName = rootObjectName,
            maxAllowedGapMeters = maxGapMeters,
            checkedCount = entries.Count,
            failedCount = failed,
            passed = failed == 0,
            entries = entries.ToArray()
        };

        return JsonConvert.SerializeObject(report, Formatting.Indented);
    }
}

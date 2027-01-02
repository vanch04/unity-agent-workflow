using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;

/// <summary>
/// Deterministic Unity LookDev & Shared Material Library Engine (Kit v6.0 — 0 AI tokens).
/// Replaces ad-hoc per-map lighting/shader C# builders with one pipeline-agnostic data-driven engine:
///   1. Locks Sun Directional Light & Trilight Ambient from lookdev-profile.json
///   2. Locks URP Shadow Cascades (Cascade 0 <= cascade0MaxMeters) + URP Renderer SSAO (SerializedObject persistent)
///   3. Creates/updates a persistent VolumeProfile asset with ACES Tonemapping, ColorAdjustments, SMH & Bloom (0 null components)
///   4. Generates/updates SharedPlates .mat assets from material-library.json with clean weathering defaults & WorldSpaceUV
///
/// Compiles cleanly in BOTH URP 6 and BIRP (uses reflection for URP types, zero fragile #if directives).
/// </summary>
public static class LookdevPresetEngine
{
    public static string ApplyProfileJson(string profilePathRel)
    {
        string projectRoot = Directory.GetParent(Application.dataPath).FullName;
        string fullPath = Path.IsPathRooted(profilePathRel) ? profilePathRel : Path.Combine(projectRoot, profilePathRel);
        if (!File.Exists(fullPath))
            return JsonConvert.SerializeObject(new { passed = false, error = $"LookDev profile not found: {fullPath}" }, Formatting.Indented);

        var profile = JObject.Parse(File.ReadAllText(fullPath));
        bool isUrp = GraphicsSettings.currentRenderPipeline != null &&
                     GraphicsSettings.currentRenderPipeline.GetType().Name.IndexOf("Universal", StringComparison.OrdinalIgnoreCase) >= 0;

        string scenePath = profile["scenePath"]?.Value<string>();
        if (!string.IsNullOrEmpty(scenePath) && File.Exists(Path.Combine(projectRoot, scenePath)))
        {
            if (SceneManager.GetActiveScene().path != scenePath.Replace("\\", "/"))
                EditorSceneManager.OpenScene(scenePath.Replace("\\", "/"), OpenSceneMode.Single);
        }

        var notes = new List<string>();
        var warnings = new List<string>();

        // 1. Directional Sun & Trilight Ambient
        ApplyLightingAndAmbient(profile, notes);

        // 2. URP Shadow Cascades + SSAO + Persistent ACES VolumeProfile
        float cascade0Meters = 0f;
        int volumeComponents = 0;
        if (isUrp)
        {
            cascade0Meters = ApplyUrpShadowCascades(profile, notes, warnings);
            ApplyUrpSsao(profile, notes, warnings);
            volumeComponents = ApplyUrpVolumeProfile(profile, notes, warnings);
        }
        else
        {
            notes.Add("BIRP active: skipped URP cascade/Volume setup; applied Sun & Trilight Ambient.");
        }

        // 3. Shared Material Library Factory
        int matsBuilt = BuildSharedMaterials(profile, isUrp, projectRoot, notes, warnings);

        AssetDatabase.SaveAssets();
        var activeScene = SceneManager.GetActiveScene();
        if (activeScene.IsValid() && !string.IsNullOrEmpty(activeScene.path))
        {
            EditorSceneManager.MarkSceneDirty(activeScene);
            EditorSceneManager.SaveScene(activeScene);
        }

        return JsonConvert.SerializeObject(new
        {
            passed = true,
            pipeline = isUrp ? "URP" : "BIRP",
            scenePath = activeScene.path,
            cascade0RangeMeters = Math.Round(cascade0Meters, 2),
            volumeComponents = volumeComponents,
            sharedMaterialsProcessed = matsBuilt,
            notes,
            warnings
        }, Formatting.Indented);
    }

    private static void ApplyLightingAndAmbient(JObject profile, List<string> notes)
    {
        var sunCfg = profile["sun"] as JObject;
        Light sun = RenderSettings.sun;
        if (sun == null)
        {
            sun = UnityEngine.Object.FindObjectsByType<Light>()
                .FirstOrDefault(l => l.type == LightType.Directional && l.gameObject.activeInHierarchy);
        }
        if (sun == null)
        {
            var go = new GameObject("Directional Light");
            sun = go.AddComponent<Light>();
            sun.type = LightType.Directional;
        }
        RenderSettings.sun = sun;

        if (sunCfg != null)
        {
            var rot = ReadVec3(sunCfg["rotationEuler"], new Vector3(44f, -38f, 0f));
            sun.transform.rotation = Quaternion.Euler(rot);
            sun.color = ReadColor(sunCfg["color"], new Color(1.0f, 0.96f, 0.88f, 1f));
            sun.intensity = sunCfg["intensity"]?.Value<float>() ?? 1.65f;
            sun.shadows = LightShadows.Soft;
            sun.shadowStrength = sunCfg["shadowStrength"]?.Value<float>() ?? 0.68f;
            sun.shadowBias = sunCfg["shadowBias"]?.Value<float>() ?? 0.05f;
            sun.shadowNormalBias = sunCfg["shadowNormalBias"]?.Value<float>() ?? 0.14f;
            EditorUtility.SetDirty(sun);
            notes.Add($"Sun '{sun.name}' locked (int={sun.intensity:F2}, shStr={sun.shadowStrength:F2}, rot={rot}).");
        }

        var ambCfg = profile["ambient"] as JObject;
        if (ambCfg != null)
        {
            RenderSettings.ambientMode = AmbientMode.Trilight;
            RenderSettings.ambientSkyColor = ReadColor(ambCfg["skyColor"], new Color(0.58f, 0.67f, 0.74f, 1f));
            RenderSettings.ambientEquatorColor = ReadColor(ambCfg["equatorColor"], new Color(0.48f, 0.52f, 0.50f, 1f));
            RenderSettings.ambientGroundColor = ReadColor(ambCfg["groundColor"], new Color(0.29f, 0.30f, 0.27f, 1f));
            notes.Add("Trilight ambient locked.");
        }

        var fogCfg = profile["fog"] as JObject;
        if (fogCfg != null)
        {
            RenderSettings.fog = fogCfg["enabled"]?.Value<bool>() ?? false;
            if (RenderSettings.fog)
            {
                RenderSettings.fogMode = FogMode.Linear;
                RenderSettings.fogColor = ReadColor(fogCfg["color"], new Color(0.75f, 0.84f, 0.88f, 1f));
                RenderSettings.fogStartDistance = fogCfg["startDistance"]?.Value<float>() ?? 550f;
                RenderSettings.fogEndDistance = fogCfg["endDistance"]?.Value<float>() ?? 1200f;
            }
        }
    }

    private static float ApplyUrpShadowCascades(JObject profile, List<string> notes, List<string> warnings)
    {
        var rpAsset = QualitySettings.renderPipeline ?? GraphicsSettings.defaultRenderPipeline;
        if (rpAsset == null)
        {
            warnings.Add("No active URP asset found.");
            return 0f;
        }
        var shCfg = profile["shadows"] as JObject;
        float shadowDist = shCfg?["shadowDistance"]?.Value<float>() ?? 650f;
        float c0Max = shCfg?["cascade0MaxMeters"]?.Value<float>() ?? 36f;
        Vector3 splits = ReadVec3(shCfg?["cascade4Split"], new Vector3(0.045f, 0.14f, 0.38f));

        // Clamp Cascade 0 split mathematically so Cascade 0 NEVER exceeds c0Max!
        float maxX = Mathf.Clamp(c0Max / Mathf.Max(50f, shadowDist), 0.02f, 0.25f);
        if (splits.x > maxX) splits.x = maxX;
        splits.y = Mathf.Max(splits.y, splits.x + 0.07f);
        splits.z = Mathf.Max(splits.z, splits.y + 0.16f);

        var so = new SerializedObject(rpAsset);
        var pDist = so.FindProperty("m_ShadowDistance");
        if (pDist != null) pDist.floatValue = shadowDist;
        var pCount = so.FindProperty("m_ShadowCascadeCount");
        if (pCount != null) pCount.intValue = 4;
        var pSplit = so.FindProperty("m_Cascade4Split");
        if (pSplit != null) pSplit.vector3Value = splits;
        so.ApplyModifiedPropertiesWithoutUndo();
        EditorUtility.SetDirty(rpAsset);

        float actualC0 = shadowDist * splits.x;
        notes.Add($"URP '{rpAsset.name}' shadows locked (dist={shadowDist:F0}m, 4 cascades, C0={actualC0:F1}m <= {c0Max:F0}m).");
        return actualC0;
    }

    private static void ApplyUrpSsao(JObject profile, List<string> notes, List<string> warnings)
    {
        var ssaoCfg = profile["ssao"] as JObject;
        if (ssaoCfg == null) return;
        bool wantEnabled = ssaoCfg["enabled"]?.Value<bool>() ?? true;
        float intensity = ssaoCfg["intensity"]?.Value<float>() ?? 0.80f;
        float radius = ssaoCfg["radius"]?.Value<float>() ?? 0.52f;
        float directStr = ssaoCfg["directLightingStrength"]?.Value<float>() ?? 0.35f;

        var rpAsset = QualitySettings.renderPipeline ?? GraphicsSettings.defaultRenderPipeline;
        if (rpAsset == null) return;
        var soRp = new SerializedObject(rpAsset);
        var rList = soRp.FindProperty("m_RendererDataList");
        if (rList == null || !rList.isArray) return;

        int updated = 0;
        for (int i = 0; i < rList.arraySize; i++)
        {
            var rData = rList.GetArrayElementAtIndex(i).objectReferenceValue;
            if (rData == null) continue;
            var soRd = new SerializedObject(rData);
            var feats = soRd.FindProperty("m_RendererFeatures");
            if (feats == null || !feats.isArray) continue;
            for (int f = 0; f < feats.arraySize; f++)
            {
                var feat = feats.GetArrayElementAtIndex(f).objectReferenceValue;
                if (feat == null || feat.GetType().Name.IndexOf("AmbientOcclusion", StringComparison.OrdinalIgnoreCase) < 0)
                    continue;
                var soF = new SerializedObject(feat);
                var pAct = soF.FindProperty("m_Active");
                if (pAct != null) pAct.boolValue = wantEnabled;
                var pSet = soF.FindProperty("m_Settings");
                if (pSet != null)
                {
                    var pInt = pSet.FindPropertyRelative("Intensity");
                    var pRad = pSet.FindPropertyRelative("Radius");
                    var pDir = pSet.FindPropertyRelative("DirectLightingStrength");
                    if (pInt != null) pInt.floatValue = intensity;
                    if (pRad != null) pRad.floatValue = radius;
                    if (pDir != null) pDir.floatValue = directStr;
                }
                soF.ApplyModifiedPropertiesWithoutUndo();
                EditorUtility.SetDirty(feat);
                EditorUtility.SetDirty(rData);
                updated++;
            }
        }
        if (updated > 0)
            notes.Add($"URP SSAO locked on {updated} renderer feature(s) (int={intensity:F2}, rad={radius:F2}, dir={directStr:F2}).");
        else
            warnings.Add("No ScreenSpaceAmbientOcclusion RendererFeature found on active URP RendererData.");
    }

    private static int ApplyUrpVolumeProfile(JObject profile, List<string> notes, List<string> warnings)
    {
        var ppCfg = profile["postProcessing"] as JObject;
        if (ppCfg == null) return 0;

        string volPath = (profile["volumeProfilePath"]?.Value<string>() ?? "Assets/_AI_Generated/LookDev/VOL_Default.asset").Replace("\\", "/");
        EnsureAssetFolder(Path.GetDirectoryName(volPath)?.Replace("\\", "/") ?? "Assets/_AI_Generated");

        var volProfile = AssetDatabase.LoadAssetAtPath<VolumeProfile>(volPath);
        if (volProfile == null)
        {
            volProfile = ScriptableObject.CreateInstance<VolumeProfile>();
            AssetDatabase.CreateAsset(volProfile, volPath);
        }

        // Purge any broken/null components first
        volProfile.components.RemoveAll(c => c == null);

        Type toneType = FindType("UnityEngine.Rendering.Universal.Tonemapping");
        Type colorType = FindType("UnityEngine.Rendering.Universal.ColorAdjustments");
        Type smhType = FindType("UnityEngine.Rendering.Universal.ShadowsMidtonesHighlights");
        Type bloomType = FindType("UnityEngine.Rendering.Universal.Bloom");

        if (toneType != null && (ppCfg["acesTonemapping"]?.Value<bool>() ?? true))
        {
            var comp = GetOrAddVolumeComponent(volProfile, toneType);
            SetVolumeParam(comp, "mode", 2); // TonemappingMode.ACES == 2
        }
        if (colorType != null)
        {
            var comp = GetOrAddVolumeComponent(volProfile, colorType);
            SetVolumeParam(comp, "postExposure", ppCfg["postExposure"]?.Value<float>() ?? 0.05f);
            SetVolumeParam(comp, "contrast", ppCfg["contrast"]?.Value<float>() ?? 8.0f);
            SetVolumeParam(comp, "saturation", ppCfg["saturation"]?.Value<float>() ?? -4.0f);
        }
        if (smhType != null)
        {
            var comp = GetOrAddVolumeComponent(volProfile, smhType);
            float shW = Mathf.Max(0.0f, ppCfg["shadowsLiftW"]?.Value<float>() ?? 0.01f);
            SetVolumeParam(comp, "shadows", new Vector4(1f, 1f, 1f, shW));
        }
        if (bloomType != null)
        {
            var comp = GetOrAddVolumeComponent(volProfile, bloomType);
            SetVolumeParam(comp, "intensity", ppCfg["bloomIntensity"]?.Value<float>() ?? 0.16f);
            SetVolumeParam(comp, "threshold", ppCfg["bloomThreshold"]?.Value<float>() ?? 1.05f);
        }

        EditorUtility.SetDirty(volProfile);

        // Bind to Global Volume in active scene
        var vol = UnityEngine.Object.FindObjectsByType<Volume>().FirstOrDefault(v => v.isGlobal);
        if (vol == null)
        {
            var go = new GameObject("Global Volume");
            vol = go.AddComponent<Volume>();
            vol.isGlobal = true;
            vol.priority = 10f;
        }
        vol.sharedProfile = volProfile;
        EditorUtility.SetDirty(vol);

        // Ensure Main Camera has post-processing enabled
        var mainCam = Camera.main;
        if (mainCam != null)
        {
            var uacdType = FindType("UnityEngine.Rendering.Universal.UniversalAdditionalCameraData");
            if (uacdType != null)
            {
                var uacd = mainCam.GetComponent(uacdType) ?? mainCam.gameObject.AddComponent(uacdType);
                var prop = uacdType.GetProperty("renderPostProcessing");
                if (prop != null) prop.SetValue(uacd, true);
                EditorUtility.SetDirty(uacd);
            }
        }

        notes.Add($"Persistent VolumeProfile '{volPath}' synced ({volProfile.components.Count} components, ACES active).");
        return volProfile.components.Count;
    }

    private static int BuildSharedMaterials(JObject profile, bool isUrp, string projectRoot, List<string> notes, List<string> warnings)
    {
        string libRel = profile["materialLibraryPath"]?.Value<string>();
        if (string.IsNullOrEmpty(libRel)) return 0;
        string libFull = Path.IsPathRooted(libRel) ? libRel : Path.Combine(projectRoot, libRel);
        if (!File.Exists(libFull))
        {
            warnings.Add($"material-library.json not found at '{libRel}'; skipped SharedPlates generation.");
            return 0;
        }

        var lib = JObject.Parse(File.ReadAllText(libFull));
        var matsObj = lib["materials"] as JObject;
        if (matsObj == null) return 0;

        string outDir = (profile["materialOutputDir"]?.Value<string>() ?? "Assets/_AI_Generated/Shared/Materials").Replace("\\", "/");
        EnsureAssetFolder(outDir);

        Shader archShader = isUrp
            ? (Shader.Find("Custom/URP_MobileWeatheredArch") ?? Shader.Find("Universal Render Pipeline/Lit"))
            : Shader.Find("Standard");

        var wDef = profile["weatheringDefaults"] as JObject;
        float defWet = wDef?["wetStrength"]?.Value<float>() ?? 0f;
        float defMoss = wDef?["mossStrength"]?.Value<float>() ?? 0f;
        float defRain = wDef?["rainStreakStrength"]?.Value<float>() ?? 0f;
        float defAge = wDef?["ageStrength"]?.Value<float>() ?? 0.05f;

        int count = 0;
        foreach (var prop in matsObj.Properties())
        {
            var cfg = prop.Value as JObject;
            if (cfg == null) continue;
            string key = prop.Name;
            string matName = cfg["materialName"]?.Value<string>() ?? ("MAT_Shared_" + ToPascal(key));
            string matPath = $"{outDir}/{matName}.mat";

            var mat = AssetDatabase.LoadAssetAtPath<Material>(matPath);
            if (mat == null)
            {
                mat = new Material(archShader) { name = matName };
                AssetDatabase.CreateAsset(mat, matPath);
            }
            else if (archShader != null && mat.shader != archShader && (cfg["shader"] == null))
            {
                mat.shader = archShader;
            }

            // Custom shader override if explicitly requested (e.g. foliage or water)
            string customShaderName = cfg["shader"]?.Value<string>();
            if (!string.IsNullOrEmpty(customShaderName))
            {
                var sh = Shader.Find(customShaderName);
                if (sh != null) mat.shader = sh;
            }

            BindTex(mat, "_BaseMap", "_MainTex", cfg["albedo"]?.Value<string>());
            BindTex(mat, "_BumpMap", "_BumpMap", cfg["normal"]?.Value<string>());
            BindTex(mat, "_OcclusionMap", "_OcclusionMap", cfg["mask"]?.Value<string>());
            BindTex(mat, "_EmissionMap", "_EmissionMap", cfg["emission"]?.Value<string>());

            Color baseCol = ReadColor(cfg["baseColor"], Color.white);
            if (mat.HasProperty("_BaseColor")) mat.SetColor("_BaseColor", baseCol);
            else if (mat.HasProperty("_Color")) mat.SetColor("_Color", baseCol);

            float rough = cfg["roughness"]?.Value<float>() ?? 0.80f;
            float smooth = Mathf.Clamp(1.0f - rough, 0.04f, 0.82f);
            if (mat.HasProperty("_Smoothness")) mat.SetFloat("_Smoothness", smooth);
            if (mat.HasProperty("_Metallic")) mat.SetFloat("_Metallic", cfg["metallic"]?.Value<float>() ?? 0f);
            if (mat.HasProperty("_BumpScale")) mat.SetFloat("_BumpScale", cfg["bumpScale"]?.Value<float>() ?? 0.90f);

            // Clean-by-default weathering (zero unrequested mud/moss/wetness!)
            if (mat.HasProperty("_WetStrength")) mat.SetFloat("_WetStrength", cfg["wetStrength"]?.Value<float>() ?? defWet);
            if (mat.HasProperty("_MossStrength")) mat.SetFloat("_MossStrength", cfg["mossStrength"]?.Value<float>() ?? defMoss);
            if (mat.HasProperty("_RainStreakStrength")) mat.SetFloat("_RainStreakStrength", cfg["rainStreakStrength"]?.Value<float>() ?? defRain);
            if (mat.HasProperty("_AgeStrength")) mat.SetFloat("_AgeStrength", cfg["ageStrength"]?.Value<float>() ?? defAge);

            // World-space UV lock for tiled architectural surfaces (plazas, curbs, plaster, ashlar, cliffs)
            bool worldUv = cfg["worldSpaceUV"]?.Value<bool>() ?? false;
            if (mat.HasProperty("_UseWorldSpaceUV")) mat.SetFloat("_UseWorldSpaceUV", worldUv ? 1.0f : 0.0f);
            if (mat.HasProperty("_WorldSpaceUVScale")) mat.SetFloat("_WorldSpaceUVScale", cfg["worldSpaceUVScale"]?.Value<float>() ?? 0.35f);

            if (cfg["emissionColor"] != null && mat.HasProperty("_EmissionColor"))
            {
                float emStr = cfg["emissionStrength"]?.Value<float>() ?? 2.0f;
                mat.SetColor("_EmissionColor", ReadColor(cfg["emissionColor"], Color.white) * emStr);
                mat.EnableKeyword("_EMISSION");
            }

            mat.enableInstancing = true;
            EditorUtility.SetDirty(mat);
            count++;
        }

        notes.Add($"Generated/updated {count} SharedPlates material(s) in '{outDir}'.");
        return count;
    }

    private static void BindTex(Material mat, string propPrimary, string propFallback, string assetPath)
    {
        if (string.IsNullOrEmpty(assetPath)) return;
        var tex = AssetDatabase.LoadAssetAtPath<Texture2D>(assetPath.Replace("\\", "/"));
        if (tex == null) return;
        if (mat.HasProperty(propPrimary)) mat.SetTexture(propPrimary, tex);
        else if (mat.HasProperty(propFallback)) mat.SetTexture(propFallback, tex);
        if (propPrimary == "_BumpMap") mat.EnableKeyword("_NORMALMAP");
    }

    private static VolumeComponent GetOrAddVolumeComponent(VolumeProfile profile, Type compType)
    {
        foreach (var c in profile.components)
        {
            if (c != null && c.GetType() == compType)
            {
                c.active = true;
                return c;
            }
        }
        var created = ScriptableObject.CreateInstance(compType) as VolumeComponent;
        created.name = compType.Name;
        created.active = true;
        AssetDatabase.AddObjectToAsset(created, profile);
        profile.components.Add(created);
        return created;
    }

    private static void SetVolumeParam(VolumeComponent comp, string fieldName, object rawValue)
    {
        if (comp == null) return;
        var fi = comp.GetType().GetField(fieldName, BindingFlags.Public | BindingFlags.Instance);
        if (fi == null) return;
        var paramObj = fi.GetValue(comp);
        if (paramObj == null) return;
        var pType = paramObj.GetType();
        var overrideProp = pType.GetProperty("overrideState");
        if (overrideProp != null) overrideProp.SetValue(paramObj, true);
        var valProp = pType.GetProperty("value");
        if (valProp != null)
        {
            object coerced = valProp.PropertyType.IsEnum
                ? Enum.ToObject(valProp.PropertyType, Convert.ToInt32(rawValue))
                : Convert.ChangeType(rawValue, valProp.PropertyType);
            valProp.SetValue(paramObj, coerced);
        }
    }

    private static Type FindType(string fullName)
    {
        foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
        {
            var t = asm.GetType(fullName, false);
            if (t != null) return t;
        }
        return null;
    }

    private static Vector3 ReadVec3(JToken tok, Vector3 fallback)
    {
        var arr = tok as JArray;
        if (arr == null || arr.Count < 3) return fallback;
        return new Vector3(arr[0].Value<float>(), arr[1].Value<float>(), arr[2].Value<float>());
    }

    private static Color ReadColor(JToken tok, Color fallback)
    {
        var arr = tok as JArray;
        if (arr == null || arr.Count < 3) return fallback;
        float a = arr.Count >= 4 ? arr[3].Value<float>() : 1f;
        return new Color(arr[0].Value<float>(), arr[1].Value<float>(), arr[2].Value<float>(), a);
    }

    private static string ToPascal(string raw)
    {
        return string.Concat(raw.Split(new[] { '_', '-', ' ' }, StringSplitOptions.RemoveEmptyEntries)
            .Select(p => char.ToUpperInvariant(p[0]) + p.Substring(1)));
    }

    private static void EnsureAssetFolder(string folderPath)
    {
        string cur = "Assets";
        foreach (string seg in folderPath.Replace("\\", "/").Split('/'))
        {
            if (string.IsNullOrEmpty(seg) || seg == "Assets") continue;
            if (!AssetDatabase.IsValidFolder(cur + "/" + seg))
                AssetDatabase.CreateFolder(cur, seg);
            cur += "/" + seg;
        }
    }
}

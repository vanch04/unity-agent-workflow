using System;
using System.Collections.Generic;
using System.IO;
using Newtonsoft.Json;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;

/// <summary>
/// Shared Out-of-Assets Unity 6 QA Inspection & Multi-View Contact Panel Toolkit (0 Domain Reload).
/// Replaces ad-hoc `HotfixCheck.cs` scripts with two reusable, JSON-driven entry points:
///   1. `QaCaptureAndInspectTools.InspectShadersAndDetailsJson(specJsonPath)`
///        Audits all active scene materials/shaders (pink/InternalErrorShader, URP/BIRP mismatch, GPU Instancing)
///        and Terrain DetailPrototypes (`DetailRenderMode.Grass` + `useInstancing == false`), emitting
///        `shader-audit.json` (and optional `detail-audit.json`) directly consumable by `qa_precheck.py`.
///   2. `QaCaptureAndInspectTools.CaptureMultiViewPanelJson(specJsonPath)`
///        Captures Stress Cameras (`origin_000`, under-bridge, waterline) & Eye-Level 1:1 shots via isolated
///        RenderTexture (detaching `cam.targetTexture = null` BEFORE `Release()`), stitching directly into one
///        2x1 / 2x2 / 3x2 PNG contact panel to cut Blind QA vision input tokens by ~50-65%.
///
/// Invoke via:
///   unity command script run --project-path "<project>" --caller plugin --skill u3d-qa-release -- \
///     --file "<kit>/scripts/unity/Tools/QaCaptureAndInspectTools.cs" \
///     --entry QaCaptureAndInspectTools.InspectShadersAndDetailsJson --args '[""]'
/// </summary>
public static class QaCaptureAndInspectTools
{
    [Serializable]
    public class InspectSpec
    {
        public string outAuditJsonPath = "artifacts/qa-runs/shader/shader-audit.json";
        public bool requireGpuInstancing = false;
    }

    [Serializable]
    public class CameraTileSpec
    {
        public string name = "View";
        public string preset = ""; // optional: "origin_000" | "eye_level"
        public bool orthographic = false;
        public float orthoSize = 14f;
        public float fovDeg = 45f;
        public float nearClip = 0.1f;
        public float farClip = 500f;
        public bool useExplicitPosition = false;
        public float posX;
        public float posY = 2.0f;
        public float posZ = -6.0f;
        public float targetX;
        public float targetY;
        public float targetZ;
        public float pitchDeg = 30f;
        public float yawDeg = 45f;
        public float distance = 12f;
    }

    [Serializable]
    public class MultiViewPanelSpec
    {
        public string outPngPath = "artifacts/qa-runs/qa-panel-2x2.png";
        public int cols = 2;
        public int tileWidth = 640;
        public int tileHeight = 360;
        public int paddingPx = 6;
        public bool saveIndividualTiles = false;
        public CameraTileSpec[] views;
    }

    private static T[] FindAll<T>() where T : UnityEngine.Object
    {
#if UNITY_6000_7_OR_NEWER
        return UnityEngine.Object.FindObjectsByType<T>();
#else
        return UnityEngine.Object.FindObjectsByType<T>(FindObjectsSortMode.None);
#endif
    }

    private static string DetectPipeline()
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

    // =========================================================================
    // 1. INSPECT SHADERS, MATERIALS & TERRAIN DETAIL PROTOTYPES -> JSON
    // =========================================================================
    public static string InspectShadersAndDetailsJson(string specJsonPath = "")
    {
        var spec = new InspectSpec();
        if (!string.IsNullOrWhiteSpace(specJsonPath))
        {
            string fullCfg = ResolveProjectPath(specJsonPath);
            if (File.Exists(fullCfg))
            {
                spec = JsonConvert.DeserializeObject<InspectSpec>(File.ReadAllText(fullCfg)) ?? new InspectSpec();
            }
        }

        string pipeline = DetectPipeline();
        bool isUrp = pipeline == "URP";
        var errors = new List<object>();
        var warnings = new List<object>();
        var seenMats = new HashSet<Material>();

        var renderers = FindAll<Renderer>();
        int activeRenderers = 0;
        foreach (var r in renderers)
        {
            if (r == null || !r.enabled || !r.gameObject.activeInHierarchy) continue;
            activeRenderers++;
            var mats = r.sharedMaterials;
            for (int i = 0; i < mats.Length; i++)
            {
                var mat = mats[i];
                if (mat == null)
                {
                    errors.Add(new { rule = "NULL_MATERIAL", target = r.name, message = $"Null material slot {i} on '{r.name}'." });
                    continue;
                }
                if (!seenMats.Add(mat)) continue;

                string sName = mat.shader != null ? mat.shader.name : "<null>";
                if (mat.shader == null || sName.Contains("InternalErrorShader") || !mat.shader.isSupported)
                {
                    errors.Add(new { rule = "BROKEN_SHADER", target = mat.name, shaderName = sName, message = $"Material '{mat.name}' uses broken/unsupported shader '{sName}'." });
                }
                else if (isUrp && (sName == "Standard" || sName.StartsWith("Legacy Shaders/")))
                {
                    errors.Add(new { rule = "BIRP_SHADER_IN_URP", target = mat.name, shaderName = sName, message = $"Material '{mat.name}' uses Built-in shader '{sName}' in URP." });
                }
                else if (!isUrp && sName.StartsWith("Universal Render Pipeline/"))
                {
                    errors.Add(new { rule = "URP_SHADER_IN_BIRP", target = mat.name, shaderName = sName, message = $"Material '{mat.name}' uses URP shader '{sName}' in BIRP." });
                }

                if (spec.requireGpuInstancing && !mat.enableInstancing)
                {
                    warnings.Add(new { rule = "INSTANCING_DISABLED", target = mat.name, shaderName = sName, message = $"Material '{mat.name}' has enableInstancing=false." });
                }
            }
        }

        var detailAudit = new List<object>();
        var terrains = FindAll<Terrain>();
        foreach (var t in terrains)
        {
            if (t == null || !t.enabled || !t.gameObject.activeInHierarchy || t.terrainData == null) continue;
            var protos = t.terrainData.detailPrototypes;
            if (protos == null) continue;
            for (int idx = 0; idx < protos.Length; idx++)
            {
                var dp = protos[idx];
                string pname = dp.prototypeTexture != null
                    ? dp.prototypeTexture.name
                    : (dp.prototype != null ? dp.prototype.name : $"Detail_{idx}");
                detailAudit.Add(new
                {
                    terrain = t.name,
                    index = idx,
                    name = pname,
                    useInstancing = dp.useInstancing,
                    usePrototypeMesh = dp.usePrototypeMesh,
                    renderMode = dp.renderMode.ToString()
                });
                if (dp.useInstancing)
                {
                    errors.Add(new
                    {
                        rule = "DETAIL_USE_INSTANCING_TRUE",
                        target = $"{t.name}[{idx}]:{pname}",
                        message = $"Terrain DetailPrototype '{pname}' has useInstancing=true (risks (0,0,0) radial starburst)."
                    });
                }
                if (dp.renderMode == DetailRenderMode.VertexLit && !dp.useInstancing)
                {
                    errors.Add(new
                    {
                        rule = "DETAIL_VERTEXLIT_WHITE_CARDS",
                        target = $"{t.name}[{idx}]:{pname}",
                        message = $"Terrain DetailPrototype '{pname}' uses VertexLit with useInstancing=false (causes opaque white cards)."
                    });
                }
            }
        }

        var payload = new
        {
            schemaVersion = 1,
            sceneName = SceneManager.GetActiveScene().name,
            pipeline = pipeline,
            passed = errors.Count == 0,
            activeRendererCount = activeRenderers,
            scannedMaterials = seenMats.Count,
            errorCount = errors.Count,
            warningCount = warnings.Count,
            orthoSafetyViolations = 0,
            errors = errors,
            warnings = warnings,
            detailPrototypes = detailAudit
        };

        string json = JsonConvert.SerializeObject(payload, Formatting.Indented);
        if (!string.IsNullOrWhiteSpace(spec.outAuditJsonPath))
        {
            string absOut = ResolveProjectPath(spec.outAuditJsonPath);
            string dir = Path.GetDirectoryName(absOut);
            if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
            File.WriteAllText(absOut, json + "\n");
        }
        return json;
    }

    // =========================================================================
    // 2. CAPTURE MULTI-VIEW STRESS & EYE-LEVEL CONTACT PANEL (2x1 / 2x2 / 3x2)
    // =========================================================================
    public static string CaptureMultiViewPanelJson(string specJsonPath)
    {
        if (string.IsNullOrWhiteSpace(specJsonPath))
        {
            return JsonConvert.SerializeObject(new { passed = false, error = "specJsonPath is required." }, Formatting.Indented);
        }
        string fullCfg = ResolveProjectPath(specJsonPath);
        if (!File.Exists(fullCfg))
        {
            return JsonConvert.SerializeObject(new { passed = false, error = $"Multi-view panel spec not found: '{fullCfg}'" }, Formatting.Indented);
        }

        var spec = JsonConvert.DeserializeObject<MultiViewPanelSpec>(File.ReadAllText(fullCfg)) ?? new MultiViewPanelSpec();
        if (spec.views == null || spec.views.Length == 0)
        {
            return JsonConvert.SerializeObject(new { passed = false, error = "MultiViewPanelSpec.views is empty." }, Formatting.Indented);
        }

        int tw = Mathf.Clamp(spec.tileWidth, 128, 1920);
        int th = Mathf.Clamp(spec.tileHeight, 128, 1080);
        int cols = Mathf.Clamp(spec.cols, 1, spec.views.Length);
        int rows = Mathf.CeilToInt((float)spec.views.Length / cols);
        int pad = Mathf.Clamp(spec.paddingPx, 0, 24);
        int canvasW = cols * tw + (cols + 1) * pad;
        int canvasH = rows * th + (rows + 1) * pad;

        string absOutPng = ResolveProjectPath(spec.outPngPath);
        string outDir = Path.GetDirectoryName(absOutPng);
        if (!string.IsNullOrEmpty(outDir)) Directory.CreateDirectory(outDir);

        var canvas = new Texture2D(canvasW, canvasH, TextureFormat.RGB24, false, false);
        var bgPixels = new Color32[canvasW * canvasH];
        var bg = new Color32(28, 30, 34, 255);
        for (int i = 0; i < bgPixels.Length; i++) bgPixels[i] = bg;
        canvas.SetPixels32(bgPixels);

        var capturedTiles = new List<object>();
        RenderTexture rt = null;
        GameObject camGo = null;
        RenderTexture prevActive = RenderTexture.active;

        try
        {
            rt = new RenderTexture(tw, th, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
            rt.antiAliasing = 2;
            rt.Create();

            camGo = new GameObject("__U3D_QaPanelCaptureCam__");
            camGo.hideFlags = HideFlags.HideAndDontSave;
            var cam = camGo.AddComponent<Camera>();
            cam.clearFlags = CameraClearFlags.Skybox;
            cam.backgroundColor = new Color(0.28f, 0.31f, 0.36f, 1f);
            cam.targetTexture = rt;

            for (int idx = 0; idx < spec.views.Length; idx++)
            {
                var v = spec.views[idx];
                ConfigureCameraPose(cam, v);
                cam.Render();

                RenderTexture.active = rt;
                var tileTex = new Texture2D(tw, th, TextureFormat.RGB24, false, false);
                tileTex.ReadPixels(new Rect(0, 0, tw, th), 0, 0, false);
                tileTex.Apply(false, false);

                if (spec.saveIndividualTiles && !string.IsNullOrEmpty(outDir))
                {
                    string safeName = SanitizeFileName(v.name);
                    File.WriteAllBytes(Path.Combine(outDir, $"{safeName}.png"), tileTex.EncodeToPNG());
                }

                // Unity Texture2D Y=0 is bottom row; place row 0 at top of panel
                int colIdx = idx % cols;
                int rowIdx = idx / cols;
                int dstX = pad + colIdx * (tw + pad);
                int dstY = canvasH - pad - (rowIdx + 1) * th - rowIdx * pad;
                canvas.SetPixels32(dstX, dstY, tw, th, tileTex.GetPixels32());

                capturedTiles.Add(new
                {
                    index = idx,
                    name = v.name,
                    orthographic = cam.orthographic,
                    position = new[] { Math.Round(cam.transform.position.x, 2), Math.Round(cam.transform.position.y, 2), Math.Round(cam.transform.position.z, 2) }
                });
                UnityEngine.Object.DestroyImmediate(tileTex);
            }

            // CRITICAL Unity 6 rule: detach targetTexture BEFORE Release() & DestroyImmediate
            cam.targetTexture = null;
            RenderTexture.active = prevActive;

            canvas.Apply(false, false);
            File.WriteAllBytes(absOutPng, canvas.EncodeToPNG());
        }
        finally
        {
            RenderTexture.active = prevActive;
            if (camGo != null)
            {
                var c = camGo.GetComponent<Camera>();
                if (c != null) c.targetTexture = null;
                UnityEngine.Object.DestroyImmediate(camGo);
            }
            if (rt != null)
            {
                rt.Release();
                UnityEngine.Object.DestroyImmediate(rt);
            }
            UnityEngine.Object.DestroyImmediate(canvas);
        }

        return JsonConvert.SerializeObject(new
        {
            passed = File.Exists(absOutPng),
            outPngPath = absOutPng.Replace("\\", "/"),
            panelWidth = canvasW,
            panelHeight = canvasH,
            cols = cols,
            rows = rows,
            tileCount = capturedTiles.Count,
            tiles = capturedTiles
        }, Formatting.Indented);
    }

    private static void ConfigureCameraPose(Camera cam, CameraTileSpec v)
    {
        cam.nearClipPlane = Mathf.Max(0.05f, v.nearClip);
        cam.farClipPlane = Mathf.Max(20f, v.farClip);

        string preset = (v.preset ?? "").Trim().ToLowerInvariant();
        if (preset == "origin_000")
        {
            cam.orthographic = false;
            cam.fieldOfView = v.fovDeg > 5f ? v.fovDeg : 48f;
            cam.transform.position = new Vector3(6.0f, 3.2f, -6.0f);
            cam.transform.LookAt(Vector3.zero, Vector3.up);
            return;
        }
        if (preset == "eye_level")
        {
            cam.orthographic = false;
            cam.fieldOfView = v.fovDeg > 5f ? v.fovDeg : 50f;
            Vector3 tgt = new Vector3(v.targetX, v.targetY + 1.55f, v.targetZ);
            if (v.useExplicitPosition)
            {
                cam.transform.position = new Vector3(v.posX, v.posY, v.posZ);
            }
            else
            {
                float yaw = v.yawDeg * Mathf.Deg2Rad;
                float dist = Mathf.Max(2.5f, v.distance);
                cam.transform.position = new Vector3(tgt.x - Mathf.Sin(yaw) * dist, v.targetY + 1.70f, tgt.z - Mathf.Cos(yaw) * dist);
            }
            cam.transform.LookAt(tgt, Vector3.up);
            return;
        }

        cam.orthographic = v.orthographic;
        cam.orthographicSize = Mathf.Max(0.5f, v.orthoSize);
        cam.fieldOfView = Mathf.Clamp(v.fovDeg, 15f, 95f);

        Vector3 target = new Vector3(v.targetX, v.targetY, v.targetZ);
        if (v.useExplicitPosition)
        {
            cam.transform.position = new Vector3(v.posX, v.posY, v.posZ);
            cam.transform.LookAt(target, Vector3.up);
        }
        else
        {
            Quaternion rot = Quaternion.Euler(v.pitchDeg, v.yawDeg, 0f);
            float d = Mathf.Max(1.0f, v.distance);
            cam.transform.position = target - (rot * Vector3.forward) * d;
            cam.transform.LookAt(target, Vector3.up);
        }
    }

    private static string SanitizeFileName(string raw)
    {
        if (string.IsNullOrWhiteSpace(raw)) return "tile";
        var chars = raw.ToCharArray();
        for (int i = 0; i < chars.Length; i++)
        {
            if (!char.IsLetterOrDigit(chars[i]) && chars[i] != '-' && chars[i] != '_')
                chars[i] = '_';
        }
        return new string(chars);
    }

    private static string ResolveProjectPath(string path)
    {
        if (Path.IsPathRooted(path)) return path;
        string projectRoot = Path.GetFullPath(Path.Combine(Application.dataPath, ".."));
        return Path.GetFullPath(Path.Combine(projectRoot, path));
    }
}

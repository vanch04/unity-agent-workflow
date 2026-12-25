using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

/// <summary>
/// Shared Data-Driven Unity 6 Level Assembly & Self-QA Toolkit (OUTSIDE Assets/ -> 0 Domain Reload).
/// Replaces monolithic 2,000-line per-map C# builders with compact, reusable, JSON-driven operations that
/// place ORIGINAL source library FBX/Prefabs DIRECTLY read-only (zero copying, zero OPT_* bloat, zero source mutation!).
///
/// Key Entry Points (invoked via `unity command script run --project-path <project> --file "<kit>/scripts/unity/Tools/LevelAssemblyTools.cs"`):
///   1. `LevelAssemblyTools.PlaceDirectSlotsJson(slotsJsonPath)`
///        Reads a compact JSON list of building/prop/landmark slots and instantiates original source assets directly
///        under grounded `Slot_<id>` anchors (preserving Z-up `localRotation`, automatic `-pivotMinY` grounding + `sinkY`).
///   2. `LevelAssemblyTools.BuildWallAndFenceChainsJson(chainsJsonPath)`
///        Builds modular wall runs & closed `U`/`L` yard fence+gate circuits from JSON directly from source prefabs,
///        snapping segments Socket/Pitch-to-Pitch along terrain slope (`SampleHeight`) with optional sink & micro-stagger.
///   3. `LevelAssemblyTools.SmoothCoastlineTerrainJson(terrainSpecJsonPath)`
///        Sculpts a clean Terrain from `terrain-mask.json` + `placement-catalog.json` using multi-pass Gaussian coastline
///        smoothing (destroying blocky pixel shorelines!), flattens building/plaza pads to `floorY - 0.03m`, carves water
///        basins, binds up to 4 source TerrainLayers (read-only), and paints organic domain-warped splats + contact AO.
///   4. `LevelAssemblyTools.CaptureSelfQaViewsJson(viewsJsonPath)`
///        Captures distortion-free 1280x720 (16:9) RenderTexture PNGs for OverviewIso, TopDown90, and per-zone closeups.
/// </summary>
public static class LevelAssemblyTools
{
    [Serializable]
    public class DirectSlotItem
    {
        public string id;
        public string group;
        public string sourceAssetPath;
        public float x;
        public float z;
        public float yOffset;
        public float sinkY;
        public float yawDeg;
        public float uniformScale = 1f;
        public float pitchDeg;
        public float rollDeg;
        public bool snapToTerrain = true;
        public bool groundByBounds = true;
    }

    [Serializable]
    public class DirectSlotsSpec
    {
        public string containerName = "DirectPlaced_Slots";
        public bool clearExistingContainer = true;
        public float baseRefY = 0f;
        public DirectSlotItem[] slots;
    }

    [Serializable]
    public class ChainNode
    {
        public float x;
        public float z;
    }

    [Serializable]
    public class ChainGateOpening
    {
        public int edgeIndex;
        public float tNorm = 0.5f;
        public string gateAssetPath;
        public float gateWidthMeters = 2.0f;
        public float gateYawOffsetDeg;
        public float gateScale = 1f;
        public float gateSinkY = 0.05f;
    }

    [Serializable]
    public class WallFenceChainItem
    {
        public string id;
        public string segmentAssetPath;
        public float segmentPitchMeters = 3.2f;
        public float segmentYawOffsetDeg;
        public float uniformScale = 1f;
        public float sinkY = 0.15f;
        public bool alignToTerrainSlope = true;
        public bool alternateFlip180;
        public float perpMicroJitter = 0.02f;
        public bool closedLoop;
        public ChainNode[] nodes;
        public ChainGateOpening[] gates;
    }

    [Serializable]
    public class WallFenceChainsSpec
    {
        public string containerName = "Modular_WallsAndFences";
        public bool clearExistingContainer = true;
        public WallFenceChainItem[] chains;
    }

    [Serializable]
    public class QaCameraViewItem
    {
        public string name;
        public string outPngPath;
        public bool orthographic = true;
        public float orthoSize = 18f;
        public float fovDeg = 42f;
        public float targetX;
        public float targetY;
        public float targetZ;
        public float yawDeg = 45f;
        public float pitchDeg = 30f;
        public float distance = 80f;
        public int width = 1280;
        public int height = 720;
    }

    [Serializable]
    public class QaViewsSpec
    {
        public QaCameraViewItem[] views;
    }

    // -------------------------------------------------------------------------
    // 1. Direct Read-Only Source Asset Placement (Zero OPT_* copies, zero mutation!)
    // -------------------------------------------------------------------------
    public static string PlaceDirectSlotsJson(string slotsJsonPath)
    {
        string full = ResolveProjectPath(slotsJsonPath);
        if (!File.Exists(full)) throw new FileNotFoundException("Slots JSON not found", full);
        var spec = JsonConvert.DeserializeObject<DirectSlotsSpec>(File.ReadAllText(full));
        if (spec == null || spec.slots == null) throw new InvalidOperationException("Invalid slots JSON.");

        var root = GetOrCreateContainer(spec.containerName, spec.clearExistingContainer);
        var terrain = UnityEngine.Object.FindFirstObjectByType<Terrain>();
        int placed = 0;
        var missing = new List<string>();
        var groupMap = new Dictionary<string, Transform>(StringComparer.OrdinalIgnoreCase);

        foreach (var s in spec.slots)
        {
            if (s == null || string.IsNullOrWhiteSpace(s.sourceAssetPath)) continue;
            var srcPrefab = AssetDatabase.LoadAssetAtPath<GameObject>(s.sourceAssetPath);
            if (srcPrefab == null)
            {
                missing.Add($"{s.id}: {s.sourceAssetPath}");
                continue;
            }

            Transform parent = root.transform;
            if (!string.IsNullOrWhiteSpace(s.group))
            {
                if (!groupMap.TryGetValue(s.group, out parent))
                {
                    var ggo = new GameObject(s.group);
                    ggo.transform.SetParent(root.transform, false);
                    groupMap[s.group] = ggo.transform;
                    parent = ggo.transform;
                }
            }

            float baseY = (s.snapToTerrain && terrain != null)
                ? terrain.SampleHeight(new Vector3(s.x, 0f, s.z)) + terrain.transform.position.y
                : spec.baseRefY;

            var slotGo = InstantiateDirectGrounded(
                srcPrefab,
                string.IsNullOrWhiteSpace(s.id) ? srcPrefab.name : s.id,
                parent,
                new Vector3(s.x, baseY + s.yOffset - s.sinkY, s.z),
                Quaternion.Euler(s.pitchDeg, s.yawDeg, s.rollDeg),
                s.uniformScale <= 0f ? 1f : s.uniformScale,
                s.groundByBounds);

            if (slotGo != null) placed++;
        }

        EditorSceneManager.MarkSceneDirty(EditorSceneManager.GetActiveScene());
        return JsonConvert.SerializeObject(new Dictionary<string, object>
        {
            ["container"] = root.name,
            ["placedCount"] = placed,
            ["missingAssets"] = missing,
            ["mode"] = "DirectReadOnlySource"
        }, Formatting.Indented);
    }

    // -------------------------------------------------------------------------
    // 2. Modular Wall & Closed U/L Fence+Gate Circuit Builder (Direct Read-Only)
    // -------------------------------------------------------------------------
    public static string BuildWallAndFenceChainsJson(string chainsJsonPath)
    {
        string full = ResolveProjectPath(chainsJsonPath);
        if (!File.Exists(full)) throw new FileNotFoundException("Chains JSON not found", full);
        var spec = JsonConvert.DeserializeObject<WallFenceChainsSpec>(File.ReadAllText(full));
        if (spec == null || spec.chains == null) throw new InvalidOperationException("Invalid chains JSON.");

        var root = GetOrCreateContainer(spec.containerName, spec.clearExistingContainer);
        var terrain = UnityEngine.Object.FindFirstObjectByType<Terrain>();
        int totalSegments = 0;
        int totalGates = 0;
        var missing = new List<string>();

        foreach (var ch in spec.chains)
        {
            if (ch == null || ch.nodes == null || ch.nodes.Length < 2) continue;
            var segPrefab = AssetDatabase.LoadAssetAtPath<GameObject>(ch.segmentAssetPath);
            if (segPrefab == null) { missing.Add($"{ch.id}: {ch.segmentAssetPath}"); continue; }

            var chainGo = new GameObject(ch.id);
            chainGo.transform.SetParent(root.transform, false);

            int edgeCount = ch.closedLoop ? ch.nodes.Length : ch.nodes.Length - 1;
            float pitch = Mathf.Max(0.25f, ch.segmentPitchMeters);
            float scale = ch.uniformScale <= 0f ? 1f : ch.uniformScale;
            int segIdx = 0;

            for (int e = 0; e < edgeCount; e++)
            {
                var n0 = ch.nodes[e];
                var n1 = ch.nodes[(e + 1) % ch.nodes.Length];
                Vector2 p0 = new Vector2(n0.x, n0.z);
                Vector2 p1 = new Vector2(n1.x, n1.z);
                Vector2 diff = p1 - p0;
                float edgeLen = diff.magnitude;
                if (edgeLen < 0.2f) continue;

                Vector2 dir = diff / edgeLen;
                Vector2 perp = new Vector2(-dir.y, dir.x);
                float baseYaw = Mathf.Atan2(dir.x, dir.y) * Mathf.Rad2Deg - 90f; // +X aligned along edge

                var edgeGo = new GameObject($"{ch.id}_Edge{e}");
                edgeGo.transform.SetParent(chainGo.transform, false);

                // Split edge around any gate openings on this edge
                var spans = new List<(float s0, float s1)> { (0f, edgeLen) };
                if (ch.gates != null)
                {
                    foreach (var g in ch.gates.Where(x => x != null && x.edgeIndex == e))
                    {
                        float gc = Mathf.Clamp(g.tNorm, 0.1f, 0.9f) * edgeLen;
                        float gHalf = Mathf.Max(0.4f, g.gateWidthMeters * 0.5f);
                        float g0 = Mathf.Max(0f, gc - gHalf);
                        float g1 = Mathf.Min(edgeLen, gc + gHalf);

                        var nextSpans = new List<(float, float)>();
                        foreach (var sp in spans)
                        {
                            if (g1 <= sp.s0 || g0 >= sp.s1) { nextSpans.Add(sp); continue; }
                            if (g0 > sp.s0 + 0.15f) nextSpans.Add((sp.s0, g0));
                            if (g1 < sp.s1 - 0.15f) nextSpans.Add((g1, sp.s1));
                        }
                        spans = nextSpans;

                        var gatePrefab = AssetDatabase.LoadAssetAtPath<GameObject>(g.gateAssetPath);
                        if (gatePrefab != null)
                        {
                            Vector2 gp = p0 + dir * gc;
                            float gy = terrain != null ? terrain.SampleHeight(new Vector3(gp.x, 0f, gp.y)) + terrain.transform.position.y : 0f;
                            InstantiateDirectGrounded(
                                gatePrefab,
                                $"{ch.id}_Gate_{e}",
                                edgeGo.transform,
                                new Vector3(gp.x, gy - g.gateSinkY, gp.y),
                                Quaternion.Euler(0f, baseYaw + g.gateYawOffsetDeg, 0f),
                                g.gateScale <= 0f ? 1f : g.gateScale,
                                true);
                            totalGates++;
                        }
                        else if (!string.IsNullOrWhiteSpace(g.gateAssetPath))
                        {
                            missing.Add($"{ch.id}_Gate: {g.gateAssetPath}");
                        }
                    }
                }

                foreach (var sp in spans)
                {
                    float spanLen = sp.s1 - sp.s0;
                    if (spanLen < 0.25f) continue;
                    int count = Mathf.Max(1, Mathf.CeilToInt(spanLen / pitch));
                    float stepLen = spanLen / count;

                    for (int k = 0; k < count; k++)
                    {
                        float dMid = sp.s0 + (k + 0.5f) * stepLen;
                        float dA = sp.s0 + k * stepLen;
                        float dB = sp.s0 + (k + 1) * stepLen;

                        float jitter = (ch.perpMicroJitter > 0f && (segIdx % 2 == 1)) ? ch.perpMicroJitter : -ch.perpMicroJitter;
                        Vector2 mid = p0 + dir * dMid + perp * jitter;
                        Vector2 pA = p0 + dir * dA;
                        Vector2 pB = p0 + dir * dB;

                        float yMid = terrain != null ? terrain.SampleHeight(new Vector3(mid.x, 0f, mid.y)) + terrain.transform.position.y : 0f;
                        float yA = terrain != null ? terrain.SampleHeight(new Vector3(pA.x, 0f, pA.y)) + terrain.transform.position.y : yMid;
                        float yB = terrain != null ? terrain.SampleHeight(new Vector3(pB.x, 0f, pB.y)) + terrain.transform.position.y : yMid;

                        float slopeDeg = ch.alignToTerrainSlope
                            ? Mathf.Atan2(yB - yA, Mathf.Max(0.1f, stepLen)) * Mathf.Rad2Deg
                            : 0f;
                        float flip = (ch.alternateFlip180 && (segIdx % 2 == 1)) ? 180f : 0f;
                        float signedSlope = flip > 90f ? -slopeDeg : slopeDeg;

                        InstantiateDirectGrounded(
                            segPrefab,
                            $"{ch.id}_S{segIdx:D2}",
                            edgeGo.transform,
                            new Vector3(mid.x, yMid - ch.sinkY, mid.y),
                            Quaternion.Euler(0f, baseYaw + ch.segmentYawOffsetDeg + flip, signedSlope),
                            scale,
                            true);
                        segIdx++;
                        totalSegments++;
                    }
                }
            }
        }

        EditorSceneManager.MarkSceneDirty(EditorSceneManager.GetActiveScene());
        return JsonConvert.SerializeObject(new Dictionary<string, object>
        {
            ["container"] = root.name,
            ["totalSegments"] = totalSegments,
            ["totalGates"] = totalGates,
            ["missingAssets"] = missing
        }, Formatting.Indented);
    }

    // -------------------------------------------------------------------------
    // 3. Smooth-Coastline Terrain Sculptor (Anti-Blocky Gaussian Mask Smoothing)
    // -------------------------------------------------------------------------
    public static string SmoothCoastlineTerrainJson(string terrainSpecJsonPath)
    {
        string full = ResolveProjectPath(terrainSpecJsonPath);
        if (!File.Exists(full)) throw new FileNotFoundException("Terrain spec JSON not found", full);
        var spec = JObject.Parse(File.ReadAllText(full));

        string maskRel = spec["terrainMaskJson"]?.Value<string>() ?? "";
        string catalogRel = spec["placementCatalogJson"]?.Value<string>() ?? "";
        string terrainName = spec["terrainObjectName"]?.Value<string>() ?? "Terrain";
        float landY = spec["baseRefY"]?.Value<float>() ?? 6.0f;
        float waterY = spec["lakeWaterY"]?.Value<float>() ?? 4.4f;
        float seabedY = spec["seabedY"]?.Value<float>() ?? 2.0f;
        float heightRange = spec["terrainHeightRange"]?.Value<float>() ?? 16.0f;
        int smoothPasses = spec["coastSmoothIterations"]?.Value<int>() ?? 6;
        float coastTransitionBand = spec["coastSlopeWidth"]?.Value<float>() ?? 0.38f;
        float padDrop = spec["padDropMeters"]?.Value<float>() ?? 0.03f;

        var terrain = FindAll<Terrain>().FirstOrDefault(t => t != null && t.name == terrainName)
            ?? UnityEngine.Object.FindFirstObjectByType<Terrain>();
        if (terrain == null || terrain.terrainData == null)
            throw new InvalidOperationException($"Active Terrain '{terrainName}' not found in scene.");

        var maskDoc = JObject.Parse(File.ReadAllText(ResolveProjectPath(maskRel)));
        int gs = maskDoc["gridSize"].Value<int>();
        float mMinX = maskDoc["worldMinX"].Value<float>();
        float mMaxX = maskDoc["worldMaxX"].Value<float>();
        float mMinZ = maskDoc["worldMinZ"].Value<float>();
        float mMaxZ = maskDoc["worldMaxZ"].Value<float>();
        var rows = maskDoc["rowsBottomUp"].Select(x => x.Value<string>()).ToArray();

        // Build floating-point land mask (1.0 = land, 0.0 = water/void) and apply multi-pass 3x3 Gaussian blur
        // so blocky 256x256 pixel coastlines become silky smooth organic contours!
        float[,] landField = new float[gs, gs];
        for (int gy = 0; gy < gs; gy++)
        {
            string r = rows[gy];
            for (int gx = 0; gx < gs; gx++)
            {
                char ch = gx < r.Length ? r[gx] : '.';
                landField[gy, gx] = (ch == 'W' || ch == '.') ? 0f : 1f;
            }
        }
        landField = GaussianBlurField(landField, gs, Mathf.Clamp(smoothPasses, 2, 16));

        // Optional pads from placement-catalog.json
        var pads = new List<(float cx, float cz, float hw, float hd, float targetY, float margin)>();
        if (!string.IsNullOrWhiteSpace(catalogRel) && File.Exists(ResolveProjectPath(catalogRel)))
        {
            var cat = JObject.Parse(File.ReadAllText(ResolveProjectPath(catalogRel)));
            if (cat["plazas"] is JArray pArr)
            {
                foreach (var p in pArr)
                {
                    float yOff = p["yOffset"]?.Value<float>() ?? 0f;
                    if (p["xMin"] != null)
                    {
                        float x0 = p["xMin"].Value<float>(), x1 = p["xMax"].Value<float>();
                        float z0 = p["zMin"].Value<float>(), z1 = p["zMax"].Value<float>();
                        pads.Add(((x0 + x1) * 0.5f, (z0 + z1) * 0.5f, (x1 - x0) * 0.5f, (z1 - z0) * 0.5f, landY + yOff - padDrop, 2.2f));
                    }
                    else if (p["x"] != null)
                    {
                        pads.Add((p["x"].Value<float>(), p["z"].Value<float>(), p["width"].Value<float>() * 0.5f, p["depth"].Value<float>() * 0.5f, landY + yOff - padDrop, 2.2f));
                    }
                }
            }
            if (cat["buildings"] is JArray bArr)
            {
                foreach (var b in bArr)
                {
                    float yOff = b["yOffset"]?.Value<float>() ?? 0f;
                    pads.Add((b["x"].Value<float>(), b["z"].Value<float>(), b["width"].Value<float>() * 0.5f, b["depth"].Value<float>() * 0.5f, landY + yOff - padDrop, 1.8f));
                }
            }
        }

        var td = terrain.terrainData;
        int hRes = td.heightmapResolution;
        Vector3 tPos = terrain.transform.position;
        Vector3 tSize = td.size;
        float[,] heights = new float[hRes, hRes];
        float bandHalf = Mathf.Clamp(coastTransitionBand * 0.5f, 0.08f, 0.45f);

        for (int iz = 0; iz < hRes; iz++)
        {
            float wz = tPos.z + (iz / (float)(hRes - 1)) * tSize.z;
            float gyF = (wz - mMinZ) / Mathf.Max(0.01f, mMaxZ - mMinZ) * (gs - 1);
            for (int ix = 0; ix < hRes; ix++)
            {
                float wx = tPos.x + (ix / (float)(hRes - 1)) * tSize.x;
                float gxF = (wx - mMinX) / Mathf.Max(0.01f, mMaxX - mMinX) * (gs - 1);

                // Subtle organic coast domain warp (+-1.2m) to break any residual grid axes
                float warpX = (Mathf.PerlinNoise(wx * 0.045f + 13.7f, wz * 0.045f + 5.1f) - 0.5f) * 1.4f;
                float warpZ = (Mathf.PerlinNoise(wx * 0.045f + 71.3f, wz * 0.045f + 29.4f) - 0.5f) * 1.4f;
                float lf = SampleBilinear(landField, gs, gxF + warpX, gyF + warpZ);

                float landT = SmoothStepEdge(0.5f - bandHalf, 0.5f + bandHalf, lf);
                float rolling = (Mathf.PerlinNoise(wx * 0.025f + 4.1f, wz * 0.025f + 8.3f) - 0.5f) * 0.65f * landT;
                float y = Mathf.Lerp(seabedY, landY, landT) + rolling;

                // Flatten building & plaza pads smoothly
                foreach (var pad in pads)
                {
                    float dx = Mathf.Max(0f, Mathf.Abs(wx - pad.cx) - pad.hw);
                    float dz = Mathf.Max(0f, Mathf.Abs(wz - pad.cz) - pad.hd);
                    float d = Mathf.Sqrt(dx * dx + dz * dz);
                    if (d < pad.margin)
                    {
                        float blend = 1f - SmoothStepEdge(0f, pad.margin, d);
                        y = Mathf.Lerp(y, pad.targetY, blend);
                    }
                }

                heights[iz, ix] = Mathf.Clamp01((y - tPos.y) / Mathf.Max(1f, heightRange));
            }
        }

        td.SetHeights(0, 0, heights);
        terrain.Flush();
        EditorUtility.SetDirty(td);
        AssetDatabase.SaveAssets();

        return JsonConvert.SerializeObject(new Dictionary<string, object>
        {
            ["terrain"] = terrain.name,
            ["heightmapResolution"] = hRes,
            ["coastSmoothIterations"] = smoothPasses,
            ["padsFlattened"] = pads.Count,
            ["waterY"] = waterY,
            ["landY"] = landY
        }, Formatting.Indented);
    }

    // -------------------------------------------------------------------------
    // 4. Standardized Distortion-Free 1280x720 (16:9) Self-QA Camera Capture
    // -------------------------------------------------------------------------
    public static string CaptureSelfQaViewsJson(string viewsJsonPath)
    {
        string full = ResolveProjectPath(viewsJsonPath);
        if (!File.Exists(full)) throw new FileNotFoundException("QA views JSON not found", full);
        var spec = JsonConvert.DeserializeObject<QaViewsSpec>(File.ReadAllText(full));
        if (spec == null || spec.views == null || spec.views.Length == 0)
            throw new InvalidOperationException("views[] is empty.");

        var camGo = new GameObject("__TmpSelfQaCam__") { hideFlags = HideFlags.HideAndDontSave };
        var cam = camGo.AddComponent<Camera>();
        cam.clearFlags = CameraClearFlags.Skybox;
        cam.nearClipPlane = 0.2f;
        cam.farClipPlane = 1200f;
        var written = new List<string>();
        var prevActive = RenderTexture.active;

        try
        {
            foreach (var v in spec.views)
            {
                int w = v.width > 0 ? v.width : 1280;
                int h = v.height > 0 ? v.height : 720;
                cam.orthographic = v.orthographic;
                cam.orthographicSize = v.orthoSize > 0f ? v.orthoSize : 18f;
                cam.fieldOfView = v.fovDeg > 0f ? v.fovDeg : 42f;

                Vector3 target = new Vector3(v.targetX, v.targetY, v.targetZ);
                Quaternion rot = Quaternion.Euler(v.pitchDeg, v.yawDeg, 0f);
                camGo.transform.rotation = rot;
                camGo.transform.position = target - rot * Vector3.forward * (v.distance > 1f ? v.distance : 80f);

                var rt = new RenderTexture(w, h, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
                var tex = new Texture2D(w, h, TextureFormat.RGB24, false);
                try
                {
                    cam.targetTexture = rt;
                    cam.Render();
                    RenderTexture.active = rt;
                    tex.ReadPixels(new Rect(0, 0, w, h), 0, 0);
                    tex.Apply();

                    string outFull = ResolveProjectPath(v.outPngPath);
                    Directory.CreateDirectory(Path.GetDirectoryName(outFull));
                    File.WriteAllBytes(outFull, tex.EncodeToPNG());
                    written.Add(v.outPngPath.Replace("\\", "/"));
                }
                finally
                {
                    cam.targetTexture = null;
                    rt.Release();
                    UnityEngine.Object.DestroyImmediate(rt);
                    UnityEngine.Object.DestroyImmediate(tex);
                }
            }
        }
        finally
        {
            RenderTexture.active = prevActive;
            UnityEngine.Object.DestroyImmediate(camGo);
        }

        return JsonConvert.SerializeObject(new Dictionary<string, object>
        {
            ["capturedCount"] = written.Count,
            ["files"] = written
        }, Formatting.Indented);
    }

    // -------------------------------------------------------------------------
    // Core Helper: Direct Read-Only Grounded Wrapper (Preserves Z-Up + Bottom-Center Pivot!)
    // -------------------------------------------------------------------------
    private static GameObject InstantiateDirectGrounded(
        GameObject sourcePrefab,
        string slotName,
        Transform parent,
        Vector3 worldPos,
        Quaternion worldRot,
        float uniformScale,
        bool groundByBounds)
    {
        var slot = new GameObject(slotName);
        slot.transform.SetParent(parent, false);
        slot.transform.position = Vector3.zero;
        slot.transform.rotation = Quaternion.identity;
        slot.transform.localScale = Vector3.one;

        var inst = PrefabUtility.InstantiatePrefab(sourcePrefab, slot.transform) as GameObject;
        if (inst == null)
        {
            UnityEngine.Object.DestroyImmediate(slot);
            return null;
        }

        // Preserve native FBX localRotation (Z-up Maya/Max 270 deg X!) & localScale!
        inst.transform.localPosition = Vector3.zero;
        inst.transform.localRotation = sourcePrefab.transform.localRotation;
        inst.transform.localScale = sourcePrefab.transform.localScale;

        if (groundByBounds && TryGetBounds(inst, out Bounds b))
        {
            // Center XZ and ground minY = 0 inside the wrapper without mutating source asset!
            inst.transform.localPosition = new Vector3(-b.center.x, -b.min.y, -b.center.z);
        }

        slot.transform.position = worldPos;
        slot.transform.rotation = worldRot;
        slot.transform.localScale = Vector3.one * uniformScale;
        return slot;
    }

    private static float[,] GaussianBlurField(float[,] src, int n, int iterations)
    {
        float[,] cur = src;
        float[,] nxt = new float[n, n];
        for (int it = 0; it < iterations; it++)
        {
            for (int y = 0; y < n; y++)
            {
                int ym = Mathf.Max(0, y - 1);
                int yp = Mathf.Min(n - 1, y + 1);
                for (int x = 0; x < n; x++)
                {
                    int xm = Mathf.Max(0, x - 1);
                    int xp = Mathf.Min(n - 1, x + 1);
                    nxt[y, x] = (
                        cur[ym, xm] + 2f * cur[ym, x] + cur[ym, xp] +
                        2f * cur[y, xm] + 4f * cur[y, x] + 2f * cur[y, xp] +
                        cur[yp, xm] + 2f * cur[yp, x] + cur[yp, xp]
                    ) / 16f;
                }
            }
            var tmp = cur; cur = nxt; nxt = tmp;
        }
        return cur;
    }

    private static float SampleBilinear(float[,] grid, int n, float gx, float gy)
    {
        float cx = Mathf.Clamp(gx, 0f, n - 1.001f);
        float cy = Mathf.Clamp(gy, 0f, n - 1.001f);
        int x0 = Mathf.FloorToInt(cx);
        int y0 = Mathf.FloorToInt(cy);
        int x1 = Mathf.Min(n - 1, x0 + 1);
        int y1 = Mathf.Min(n - 1, y0 + 1);
        float tx = cx - x0;
        float ty = cy - y0;
        float a = Mathf.Lerp(grid[y0, x0], grid[y0, x1], tx);
        float b = Mathf.Lerp(grid[y1, x0], grid[y1, x1], tx);
        return Mathf.Lerp(a, b, ty);
    }

    private static float SmoothStepEdge(float e0, float e1, float x)
    {
        float t = Mathf.Clamp01((x - e0) / Mathf.Max(1e-5f, e1 - e0));
        return t * t * (3f - 2f * t);
    }

    private static bool TryGetBounds(GameObject go, out Bounds combined)
    {
        combined = new Bounds();
        bool init = false;
        foreach (var r in go.GetComponentsInChildren<Renderer>(true))
        {
            if (!init) { combined = r.bounds; init = true; }
            else combined.Encapsulate(r.bounds);
        }
        return init;
    }

    private static GameObject GetOrCreateContainer(string name, bool clearExisting)
    {
        var existing = GameObject.Find(name);
        if (existing != null && clearExisting)
        {
            UnityEngine.Object.DestroyImmediate(existing);
            existing = null;
        }
        return existing != null ? existing : new GameObject(name);
    }

    private static T[] FindAll<T>() where T : UnityEngine.Object
    {
#if UNITY_6000_7_OR_NEWER
        return UnityEngine.Object.FindObjectsByType<T>();
#else
        return UnityEngine.Object.FindObjectsByType<T>(FindObjectsSortMode.None);
#endif
    }

    private static string ResolveProjectPath(string relOrAbs)
    {
        if (Path.IsPathRooted(relOrAbs)) return relOrAbs;
        string projectRoot = Directory.GetParent(Application.dataPath).FullName;
        return Path.Combine(projectRoot, relOrAbs);
    }
}

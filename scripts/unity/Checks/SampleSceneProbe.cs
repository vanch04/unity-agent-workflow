using System;
using System.Collections.Generic;
using Newtonsoft.Json;
using UnityEditor;
using UnityEngine;
using UnityEngine.SceneManagement;

/// <summary>
/// Template read-only verification probe kept OUTSIDE Assets/ so no debug hooks pollute production scripts.
/// Run via unity-cli + com.unity.pipeline:
///   unity command script run --project-path <project> --caller plugin --skill u3d-qa-release \
///     --file "<kit>/scripts/unity/Checks/SampleSceneProbe.cs" --entry SampleSceneProbe.SnapshotJson
///
///   unity command script run --project-path <project> --caller plugin --skill u3d-qa-release \
///     --file "<kit>/scripts/unity/Checks/SampleSceneProbe.cs" --entry SampleSceneProbe.AuditGroundingJson \
///     --args '["NPC_Root", 0.005]'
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
    /// Captures a comparable RuntimeMetrics snapshot (Unity equivalent of jx3d window.metrics).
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
            camera = pose
        };

        return JsonConvert.SerializeObject(payload, Formatting.Indented);
    }

    /// <summary>
    /// Audits vertical ground contact under each direct child of rootObjectName using downward Physics.Raycasts.
    /// Mirrors jx3d's verify-village-npcs.mjs sole contact check (default tolerance: 5 mm = 0.005 m).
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

            // Sample center + left/right base offsets (mirrors multi-point sole/plinth sampling).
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

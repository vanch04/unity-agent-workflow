using System.IO;
using UnityEditor;
using UnityEngine;

/// <summary>
/// Template Editor-time procedural builder kept OUTSIDE Assets/ and executed via:
///   unity command script run --project-path <project> --file AgentScripts/Builders/SampleStudyBuilder.cs --entry SampleStudyBuilder.Build
/// Demonstrates idempotent Mesh asset baking, Prefab assembly, and Study vs. World separation.
/// </summary>
public static class SampleStudyBuilder
{
    private const string OutputRoot = "Assets/_Project/Generated/SampleStudy";
    private const string PrefabPath = "Assets/_Project/Prefabs/Buildings/SampleStudy.prefab";

    public static string Build()
    {
        return BuildWithArgs(84261, false);
    }

    public static string BuildWithArgs(int seed, bool includePresentation)
    {
        EnsureFolder("Assets/_Project");
        EnsureFolder("Assets/_Project/Generated");
        EnsureFolder(OutputRoot);
        EnsureFolder("Assets/_Project/Prefabs");
        EnsureFolder("Assets/_Project/Prefabs/Buildings");

        var rng = new System.Random(seed);
        var root = new GameObject("SampleStudy");

        try
        {
            // Separate structural groups so Study Scene can toggle Roof / ExternalWalls / Interior cleanly.
            var foundation = new GameObject("Foundation");
            foundation.transform.SetParent(root.transform, false);

            var walls = new GameObject("ExternalWalls");
            walls.transform.SetParent(root.transform, false);

            var roof = new GameObject("Roof");
            roof.transform.SetParent(root.transform, false);

            // Example deterministic plinth mesh saved as an .asset so the Prefab owns real geometry.
            var plinthMesh = CreateBoxMesh("PlinthMesh", new Vector3(6.2f, 0.35f, 4.4f), new Vector3(0f, 0.175f, 0f));
            var meshPath = Path.Combine(OutputRoot, "PlinthMesh.asset").Replace('\\', '/');
            SaveOrReplaceAsset(plinthMesh, meshPath);

            var mf = foundation.AddComponent<MeshFilter>();
            mf.sharedMesh = AssetDatabase.LoadAssetAtPath<Mesh>(meshPath);

            var mr = foundation.AddComponent<MeshRenderer>();
            mr.sharedMaterial = AssetDatabase.GetBuiltinExtraResource<Material>("Default-Diffuse.mat");
            // Explicit URP rendering layers instead of GameObject.name regexes:
            // Bit 0: Default, Bit 1: ReflectionCasters, Bit 2: RainCatchment
            mr.renderingLayerMask = (1u << 0) | (1u << 1) | (1u << 2);

            var col = foundation.AddComponent<BoxCollider>();
            col.center = new Vector3(0f, 0.175f, 0f);
            col.size = new Vector3(6.2f, 0.35f, 4.4f);

            // Optional studio base only in isolated Study mode, never in MainWorld prefabs.
            if (includePresentation)
            {
                var plinth = GameObject.CreatePrimitive(PrimitiveType.Cube);
                plinth.name = "PresentationIsland";
                plinth.transform.SetParent(root.transform, false);
                plinth.transform.localPosition = new Vector3(0f, -0.25f, 0f);
                plinth.transform.localScale = new Vector3(9.0f, 0.5f, 7.0f);
            }

            // Record deterministic seed for reproducibility without reading scene-wide RNG state.
            _ = rng.Next();

            PrefabUtility.SaveAsPrefabAsset(root, PrefabPath);
            AssetDatabase.SaveAssets();
            AssetDatabase.Refresh();
            return $"Baked {PrefabPath} (seed={seed}, presentation={includePresentation})";
        }
        finally
        {
            Object.DestroyImmediate(root);
        }
    }

    private static Mesh CreateBoxMesh(string name, Vector3 size, Vector3 center)
    {
        var temp = GameObject.CreatePrimitive(PrimitiveType.Cube);
        try
        {
            var src = temp.GetComponent<MeshFilter>().sharedMesh;
            var mesh = Object.Instantiate(src);
            mesh.name = name;
            var verts = mesh.vertices;
            for (int i = 0; i < verts.Length; i++)
            {
                verts[i] = Vector3.Scale(verts[i], size) + center;
            }
            mesh.vertices = verts;
            mesh.RecalculateBounds();
            mesh.RecalculateNormals();
            return mesh;
        }
        finally
        {
            Object.DestroyImmediate(temp);
        }
    }

    private static void SaveOrReplaceAsset(Object asset, string assetPath)
    {
        var existing = AssetDatabase.LoadAssetAtPath<Object>(assetPath);
        if (existing != null)
        {
            AssetDatabase.DeleteAsset(assetPath);
        }
        AssetDatabase.CreateAsset(asset, assetPath);
    }

    private static void EnsureFolder(string folderPath)
    {
        if (AssetDatabase.IsValidFolder(folderPath)) return;
        var parent = Path.GetDirectoryName(folderPath)?.Replace('\\', '/');
        var leaf = Path.GetFileName(folderPath);
        if (!string.IsNullOrEmpty(parent) && !string.IsNullOrEmpty(leaf))
        {
            AssetDatabase.CreateFolder(parent, leaf);
        }
    }
}

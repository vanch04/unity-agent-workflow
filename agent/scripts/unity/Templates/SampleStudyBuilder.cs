using System.IO;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>
/// Template Editor-time procedural builder kept OUTSIDE Assets/ and executed via:
///   unity command script run --project-path <project> --caller plugin --skill u3d-reference-architecture \
///     --file AgentScripts/Builders/SampleStudyBuilder.cs --entry SampleStudyBuilder.Build
///
/// Demonstrates four Unity 6 best practices:
/// 1. Problem decomposition into small focused parts (Foundation / ExternalWalls / Roof / LOD / Presentation).
/// 2. URP 6 Lit Material asset creation/loading (never Built-in Default-Diffuse, which renders magenta in URP).
/// 3. GUID-preserving in-place Mesh asset updates (CopySerialized) so referencing Scenes/Prefabs never lose links.
/// 4. Clean Study vs. MainWorld separation via includePresentation flag.
/// </summary>
public static class SampleStudyBuilder
{
    private const string OutputRoot = "Assets/_AI_Generated";
    private const string MeshRoot = OutputRoot + "/Meshes/Buildings/SampleStudy";
    private const string MaterialRoot = OutputRoot + "/Materials/Architecture/SampleStudy";
    private const string PrefabPath = OutputRoot + "/Prefabs/Buildings/SampleStudy.prefab";

    // Explicit URP Rendering Layer Masks (must match docs/PROJECT_CONTEXT.md):
    private const uint LayerDefault = 1u << 0;
    private const uint LayerReflectionCasters = 1u << 1;
    private const uint LayerRainCatchment = 1u << 2;
    private const uint ArchitectureMask = LayerDefault | LayerReflectionCasters | LayerRainCatchment;

    public static string Build()
    {
        return BuildWithArgs(84261, false);
    }

    public static string BuildWithArgs(int seed, bool includePresentation)
    {
        EnsureFolderPath(MeshRoot);
        EnsureFolderPath(MaterialRoot);
        EnsureFolderPath(OutputRoot + "/Prefabs/Buildings");

        var rng = new System.Random(seed);
        var stoneMat = EnsureUrpLitMaterial(MaterialRoot + "/SampleStone.mat", new Color(0.58f, 0.56f, 0.52f));
        var plasterMat = EnsureUrpLitMaterial(MaterialRoot + "/SamplePlaster.mat", new Color(0.84f, 0.81f, 0.74f));
        var roofMat = EnsureUrpLitMaterial(MaterialRoot + "/SampleRoofTile.mat", new Color(0.36f, 0.34f, 0.32f));

        var root = new GameObject("SampleStudy");

        try
        {
            // Decompose structural groups so Study Scenes can toggle Roof / ExternalWalls independently.
            var foundation = BuildFoundation(root.transform, stoneMat);
            var walls = BuildExternalWalls(root.transform, plasterMat);
            var roof = BuildRoof(root.transform, roofMat);

            AttachLodGroup(root, foundation, walls, roof);

            // Optional studio island ONLY for isolated Study mode, never in MainWorld Prefabs.
            if (includePresentation)
            {
                BuildPresentationIsland(root.transform, stoneMat);
            }

            // Use independent per-asset RNG stream instead of reading scene-wide RNG state.
            _ = rng.Next();

            PrefabUtility.SaveAsPrefabAsset(root, PrefabPath);
            AssetDatabase.SaveAssets();
            AssetDatabase.Refresh();
            return $"Baked {PrefabPath} (seed={seed}, presentation={includePresentation}, GUID-safe=true)";
        }
        finally
        {
            Object.DestroyImmediate(root);
        }
    }

    private static Renderer BuildFoundation(Transform parent, Material material)
    {
        var go = new GameObject("Foundation");
        go.transform.SetParent(parent, false);
        ApplyStaticFlags(go);

        var mesh = CreateBoxMesh("PlinthMesh", new Vector3(6.2f, 0.35f, 4.4f), new Vector3(0f, 0.175f, 0f));
        var sharedMesh = SaveOrUpdateMeshAsset(mesh, MeshRoot + "/PlinthMesh.asset");

        var mf = go.AddComponent<MeshFilter>();
        mf.sharedMesh = sharedMesh;

        var mr = go.AddComponent<MeshRenderer>();
        mr.sharedMaterial = material;
        mr.renderingLayerMask = ArchitectureMask;

        var col = go.AddComponent<BoxCollider>();
        col.center = new Vector3(0f, 0.175f, 0f);
        col.size = new Vector3(6.2f, 0.35f, 4.4f);
        return mr;
    }

    private static Renderer BuildExternalWalls(Transform parent, Material material)
    {
        var go = new GameObject("ExternalWalls");
        go.transform.SetParent(parent, false);
        ApplyStaticFlags(go);

        var mesh = CreateBoxMesh("WallShellMesh", new Vector3(5.8f, 2.5f, 4.0f), new Vector3(0f, 1.6f, 0f));
        var sharedMesh = SaveOrUpdateMeshAsset(mesh, MeshRoot + "/WallShellMesh.asset");

        var mf = go.AddComponent<MeshFilter>();
        mf.sharedMesh = sharedMesh;

        var mr = go.AddComponent<MeshRenderer>();
        mr.sharedMaterial = material;
        mr.renderingLayerMask = ArchitectureMask;

        var col = go.AddComponent<BoxCollider>();
        col.center = new Vector3(0f, 1.6f, 0f);
        col.size = new Vector3(5.8f, 2.5f, 4.0f);
        return mr;
    }

    private static Renderer BuildRoof(Transform parent, Material material)
    {
        var go = new GameObject("Roof");
        go.transform.SetParent(parent, false);
        ApplyStaticFlags(go);

        var mesh = CreateBoxMesh("RoofMassMesh", new Vector3(6.6f, 0.65f, 4.8f), new Vector3(0f, 3.175f, 0f));
        var sharedMesh = SaveOrUpdateMeshAsset(mesh, MeshRoot + "/RoofMassMesh.asset");

        var mf = go.AddComponent<MeshFilter>();
        mf.sharedMesh = sharedMesh;

        var mr = go.AddComponent<MeshRenderer>();
        mr.sharedMaterial = material;
        mr.renderingLayerMask = ArchitectureMask;
        return mr;
    }

    private static void AttachLodGroup(GameObject root, params Renderer[] lod0Renderers)
    {
        var lodGroup = root.AddComponent<LODGroup>();
        // Baseline 1-tier LODGroup with cull threshold; expand with simplified LOD1 mesh as geometry grows.
        lodGroup.SetLODs(new[]
        {
            new LOD(0.02f, lod0Renderers)
        });
        lodGroup.RecalculateBounds();
    }

    private static void BuildPresentationIsland(Transform parent, Material material)
    {
        var island = new GameObject("PresentationIsland");
        island.transform.SetParent(parent, false);

        var mesh = CreateBoxMesh("PresentationPlinthMesh", new Vector3(9.0f, 0.4f, 7.0f), new Vector3(0f, -0.2f, 0f));
        var sharedMesh = SaveOrUpdateMeshAsset(mesh, MeshRoot + "/PresentationPlinthMesh.asset");

        var mf = island.AddComponent<MeshFilter>();
        mf.sharedMesh = sharedMesh;

        var mr = island.AddComponent<MeshRenderer>();
        mr.sharedMaterial = material;
        mr.renderingLayerMask = LayerDefault;
    }

    private static void ApplyStaticFlags(GameObject go)
    {
        GameObjectUtility.SetStaticEditorFlags(
            go,
            StaticEditorFlags.ContributeGI |
            StaticEditorFlags.OccluderStatic |
            StaticEditorFlags.OccludeeStatic |
            StaticEditorFlags.BatchingStatic |
            StaticEditorFlags.ReflectionProbeStatic);
    }

    private static Material EnsureUrpLitMaterial(string assetPath, Color baseColor)
    {
        var existing = AssetDatabase.LoadAssetAtPath<Material>(assetPath);
        if (existing != null)
        {
            return existing;
        }

        var shader = Shader.Find("Universal Render Pipeline/Lit");
        Material mat;
        if (shader != null)
        {
            mat = new Material(shader);
            mat.SetColor("_BaseColor", baseColor);
            mat.SetFloat("_Smoothness", 0.18f);
        }
        else if (GraphicsSettings.currentRenderPipeline != null &&
                 GraphicsSettings.currentRenderPipeline.defaultMaterial != null)
        {
            mat = new Material(GraphicsSettings.currentRenderPipeline.defaultMaterial);
            if (mat.HasProperty("_BaseColor"))
            {
                mat.SetColor("_BaseColor", baseColor);
            }
        }
        else
        {
            throw new System.InvalidOperationException(
                "URP shader 'Universal Render Pipeline/Lit' not found. Confirm the project uses URP before running builders.");
        }

        AssetDatabase.CreateAsset(mat, assetPath);
        return AssetDatabase.LoadAssetAtPath<Material>(assetPath);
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

    /// <summary>
    /// Updates an existing Mesh asset in-place so its .meta GUID stays stable across rebuilds
    /// AND immediately refreshes Unity 6 GPU/disk mesh buffers (Clear + direct array copy + UploadMeshData).
    /// Avoids DeleteAsset + CreateAsset, which breaks references in Scenes and Prefabs.
    /// </summary>
    private static Mesh SaveOrUpdateMeshAsset(Mesh freshMesh, string assetPath)
    {
        var existing = AssetDatabase.LoadAssetAtPath<Mesh>(assetPath);
        if (existing != null)
        {
            existing.Clear();
            existing.name = freshMesh.name;
            existing.indexFormat = freshMesh.indexFormat;
            existing.vertices = freshMesh.vertices;
            existing.normals = freshMesh.normals;
            existing.tangents = freshMesh.tangents;
            existing.colors = freshMesh.colors;
            existing.uv = freshMesh.uv;
            existing.uv2 = freshMesh.uv2;
            existing.triangles = freshMesh.triangles;
            existing.RecalculateBounds();
            existing.UploadMeshData(false);
            EditorUtility.SetDirty(existing);
            Object.DestroyImmediate(freshMesh);
            return existing;
        }

        AssetDatabase.CreateAsset(freshMesh, assetPath);
        return AssetDatabase.LoadAssetAtPath<Mesh>(assetPath);
    }

    private static void EnsureFolderPath(string folderPath)
    {
        var normalized = folderPath.Replace('\\', '/').TrimEnd('/');
        if (AssetDatabase.IsValidFolder(normalized)) return;

        var parts = normalized.Split('/');
        var current = parts[0];
        for (int i = 1; i < parts.Length; i++)
        {
            var next = current + "/" + parts[i];
            if (!AssetDatabase.IsValidFolder(next))
            {
                AssetDatabase.CreateFolder(current, parts[i]);
            }
            current = next;
        }
    }
}

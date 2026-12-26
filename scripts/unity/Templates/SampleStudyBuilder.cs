using System.Collections.Generic;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>
/// Pipeline-agnostic (URP + BIRP) Unity 6 Editor-time procedural builder template kept OUTSIDE Assets/.
/// Run with 0 domain reloads via:
///   unity command script run --project-path <project> --caller plugin --skill u3d-mesh-architecture -- \
///     --file AgentBuilders/SampleStudyBuilder.cs --entry SampleStudyBuilder.Build
///
/// Demonstrates six Unity 6 Stage 2 best practices (u3d-mesh-architecture / L-MESH-05..11):
/// 1. Modular single-material semantic children (Foundation / ExternalWalls / Roof) with positive scale.
/// 2. Pipeline-agnostic Lit Material creation (URP/Lit on URP, Standard on BIRP) with GPU Instancing ON.
/// 3. Multi-submesh-safe GUID-preserving in-place Mesh updates (Clear + direct buffers + UploadMeshData(false)).
/// 4. Outward-verified Unity LH winding + world-meter planar UVs + mandatory -0.40 m subterranean skirt.
/// 5. Unity 6.7 warning-free static flags (BatchingStatic | ReflectionProbeStatic | ContributeGI).
/// 6. Clean Prefab hygiene: NEVER bake Study ground slabs into Prefabs (use AssetStudyTools.CaptureStudySheetJson).
/// </summary>
public static class SampleStudyBuilder
{
    private const string OutputRoot = "Assets/_AI_Generated/Shared/Generated/SampleStudy";
    private const string MeshRoot = OutputRoot + "/Meshes";
    private const string MaterialRoot = OutputRoot + "/Materials";
    private const string PrefabPath = OutputRoot + "/PF_SampleStudy.prefab";

    // Explicit URP Rendering Layer Masks (ignored cleanly on BIRP):
    private const uint LayerDefault = 1u << 0;
    private const uint LayerReflectionCasters = 1u << 1;
    private const uint LayerRainCatchment = 1u << 2;
    private const uint ArchitectureMask = LayerDefault | LayerReflectionCasters | LayerRainCatchment;

    public static string Build()
    {
        return BuildWithSeed(84261);
    }

    public static string BuildWithSeed(int seed)
    {
        EnsureFolderPath(MeshRoot);
        EnsureFolderPath(MaterialRoot);

        bool isUrp = IsUrpActive();
        var rng = new System.Random(seed);
        var stoneMat = EnsureLitMaterial(MaterialRoot + "/M_SampleStone.mat", new Color(0.58f, 0.56f, 0.52f), 0.14f, isUrp);
        var plasterMat = EnsureLitMaterial(MaterialRoot + "/M_SamplePlaster.mat", new Color(0.84f, 0.81f, 0.74f), 0.12f, isUrp);
        var roofMat = EnsureLitMaterial(MaterialRoot + "/M_SampleRoofTile.mat", new Color(0.36f, 0.34f, 0.32f), 0.22f, isUrp);

        var root = new GameObject("PF_SampleStudy");

        try
        {
            // Modular single-material semantic children (L-MESH-10)
            var foundation = BuildFoundation(root.transform, stoneMat, isUrp);
            var walls = BuildExternalWalls(root.transform, plasterMat, isUrp);
            var roof = BuildRoof(root.transform, roofMat, isUrp);

            AttachLodGroup(root, foundation, walls, roof);

            // Deterministic per-asset RNG stream (never global UnityEngine.Random state)
            _ = rng.Next();

            PrefabUtility.SaveAsPrefabAsset(root, PrefabPath);
            AssetDatabase.SaveAssets();
            AssetDatabase.Refresh();
            return $"Baked {PrefabPath} (pipeline={(isUrp ? "URP" : "BIRP")}, seed={seed}, skirt=-0.40m, GUID-safe=true)";
        }
        finally
        {
            Object.DestroyImmediate(root);
        }
    }

    private static Renderer BuildFoundation(Transform parent, Material material, bool isUrp)
    {
        var go = new GameObject("Stone_FoundationPlinth");
        go.transform.SetParent(parent, false);
        ApplyStaticFlags(go);

        // Mandatory -0.40 m subterranean skirt (Y = -0.40..0.35 m) so sloped terrains never expose floating bottoms
        var mesh = CreateWorldUvBoxMesh("SM_Sample_Plinth", 6.2f, 0.75f, 4.4f, new Vector3(0f, -0.025f, 0f), 0.50f);
        var sharedMesh = SaveOrUpdateMeshAsset(mesh, MeshRoot + "/SM_Sample_Plinth.asset");

        var mf = go.AddComponent<MeshFilter>();
        mf.sharedMesh = sharedMesh;

        var mr = go.AddComponent<MeshRenderer>();
        mr.sharedMaterial = material;
        if (isUrp) mr.renderingLayerMask = ArchitectureMask;

        var col = go.AddComponent<BoxCollider>();
        col.center = new Vector3(0f, 0.175f, 0f);
        col.size = new Vector3(6.2f, 0.35f, 4.4f);
        return mr;
    }

    private static Renderer BuildExternalWalls(Transform parent, Material material, bool isUrp)
    {
        var go = new GameObject("Wall_MainBody");
        go.transform.SetParent(parent, false);
        ApplyStaticFlags(go);

        var mesh = CreateWorldUvBoxMesh("SM_Sample_Walls", 5.8f, 2.5f, 4.0f, new Vector3(0f, 1.60f, 0f), 0.45f);
        var sharedMesh = SaveOrUpdateMeshAsset(mesh, MeshRoot + "/SM_Sample_Walls.asset");

        var mf = go.AddComponent<MeshFilter>();
        mf.sharedMesh = sharedMesh;

        var mr = go.AddComponent<MeshRenderer>();
        mr.sharedMaterial = material;
        if (isUrp) mr.renderingLayerMask = ArchitectureMask;

        var col = go.AddComponent<BoxCollider>();
        col.center = new Vector3(0f, 1.60f, 0f);
        col.size = new Vector3(5.8f, 2.5f, 4.0f);
        return mr;
    }

    private static Renderer BuildRoof(Transform parent, Material material, bool isUrp)
    {
        var go = new GameObject("Roof_MainCanopy");
        go.transform.SetParent(parent, false);
        ApplyStaticFlags(go);

        // Seat roof base 2 cm clear of wall top / overlapped cleanly (zero coplanar Z-fighting, L-MESH-11)
        var mesh = CreateWorldUvBoxMesh("SM_Sample_Roof", 6.6f, 0.65f, 4.8f, new Vector3(0f, 3.195f, 0f), 0.55f);
        var sharedMesh = SaveOrUpdateMeshAsset(mesh, MeshRoot + "/SM_Sample_Roof.asset");

        var mf = go.AddComponent<MeshFilter>();
        mf.sharedMesh = sharedMesh;

        var mr = go.AddComponent<MeshRenderer>();
        mr.sharedMaterial = material;
        if (isUrp) mr.renderingLayerMask = ArchitectureMask;
        return mr;
    }

    private static void AttachLodGroup(GameObject root, params Renderer[] lod0Renderers)
    {
        var lodGroup = root.AddComponent<LODGroup>();
        // Baseline Tier-A/B LODGroup; expand with LOD1/LOD2 meshes for Tier C (>1,200 tris) assets.
        lodGroup.SetLODs(new[]
        {
            new LOD(0.02f, lod0Renderers)
        });
        lodGroup.RecalculateBounds();
    }

    private static void ApplyStaticFlags(GameObject go)
    {
        // Unity 6.7 clean flags (omits deprecated OccluderStatic/OccludeeStatic CS0618 per L-MESH-06)
        GameObjectUtility.SetStaticEditorFlags(
            go,
            StaticEditorFlags.ContributeGI |
            StaticEditorFlags.BatchingStatic |
            StaticEditorFlags.ReflectionProbeStatic);
    }

    private static bool IsUrpActive()
    {
        var rp = QualitySettings.renderPipeline != null
            ? QualitySettings.renderPipeline
            : GraphicsSettings.defaultRenderPipeline;
        return rp != null && rp.GetType().Name.IndexOf("Universal", System.StringComparison.OrdinalIgnoreCase) >= 0;
    }

    private static Material EnsureLitMaterial(string assetPath, Color baseColor, float smoothness, bool isUrp)
    {
        var existing = AssetDatabase.LoadAssetAtPath<Material>(assetPath);
        if (existing != null)
        {
            existing.enableInstancing = true;
            EditorUtility.SetDirty(existing);
            return existing;
        }

        Shader shader = isUrp
            ? Shader.Find("Universal Render Pipeline/Lit")
            : Shader.Find("Standard");

        if (shader == null && GraphicsSettings.currentRenderPipeline != null &&
            GraphicsSettings.currentRenderPipeline.defaultMaterial != null)
        {
            shader = GraphicsSettings.currentRenderPipeline.defaultMaterial.shader;
        }
        if (shader == null)
        {
            throw new System.InvalidOperationException(
                $"Could not resolve {(isUrp ? "Universal Render Pipeline/Lit" : "Standard")} shader.");
        }

        var mat = new Material(shader);
        if (mat.HasProperty("_BaseColor")) mat.SetColor("_BaseColor", baseColor);
        if (mat.HasProperty("_Color")) mat.SetColor("_Color", baseColor);
        if (mat.HasProperty("_Smoothness")) mat.SetFloat("_Smoothness", smoothness);
        if (mat.HasProperty("_Glossiness")) mat.SetFloat("_Glossiness", smoothness);
        mat.enableInstancing = true;

        AssetDatabase.CreateAsset(mat, assetPath);
        return AssetDatabase.LoadAssetAtPath<Material>(assetPath);
    }

    /// <summary>
    /// Builds a closed 6-face outward-wound Unity Left-Handed box with uniform world-meter planar UVs (L-MESH-05 / L-MESH-11).
    /// </summary>
    private static Mesh CreateWorldUvBoxMesh(string name, float width, float height, float depth, Vector3 center, float uvPerMeter)
    {
        var verts = new List<Vector3>(24);
        var norms = new List<Vector3>(24);
        var uvs = new List<Vector2>(24);
        var tris = new List<int>(36);

        float hx = width * 0.5f, hy = height * 0.5f, hz = depth * 0.5f;
        Vector3 b0 = center + new Vector3(-hx, -hy, -hz), b1 = center + new Vector3(hx, -hy, -hz);
        Vector3 b2 = center + new Vector3(hx, -hy, hz), b3 = center + new Vector3(-hx, -hy, hz);
        Vector3 t0 = center + new Vector3(-hx, hy, -hz), t1 = center + new Vector3(hx, hy, -hz);
        Vector3 t2 = center + new Vector3(hx, hy, hz), t3 = center + new Vector3(-hx, hy, hz);

        void AddQuad(Vector3 p0, Vector3 p1, Vector3 p2, Vector3 p3, Vector3 expectedOutward)
        {
            int idx = verts.Count;
            Vector3 uDir = p1 - p0, vDir = p3 - p0;
            float uLen = uDir.magnitude * uvPerMeter;
            float vLen = vDir.magnitude * uvPerMeter;
            Vector3 n = expectedOutward.normalized;

            verts.Add(p0); verts.Add(p1); verts.Add(p2); verts.Add(p3);
            norms.Add(n); norms.Add(n); norms.Add(n); norms.Add(n);
            uvs.Add(new Vector2(0f, 0f));
            uvs.Add(new Vector2(uLen, 0f));
            uvs.Add(new Vector2(uLen, vLen));
            uvs.Add(new Vector2(0f, vLen));

            // Unity LH outward winding check
            Vector3 gN = Vector3.Cross(p3 - p0, p1 - p0);
            if (Vector3.Dot(gN, n) >= 0f)
            {
                tris.Add(idx); tris.Add(idx + 3); tris.Add(idx + 1);
                tris.Add(idx + 1); tris.Add(idx + 3); tris.Add(idx + 2);
            }
            else
            {
                tris.Add(idx); tris.Add(idx + 1); tris.Add(idx + 3);
                tris.Add(idx + 1); tris.Add(idx + 2); tris.Add(idx + 3);
            }
        }

        AddQuad(b0, b1, t1, t0, Vector3.back);
        AddQuad(b1, b2, t2, t1, Vector3.right);
        AddQuad(b2, b3, t3, t2, Vector3.forward);
        AddQuad(b3, b0, t0, t3, Vector3.left);
        AddQuad(t0, t1, t2, t3, Vector3.up);
        AddQuad(b3, b2, b1, b0, Vector3.down);

        var mesh = new Mesh { name = name };
        mesh.SetVertices(verts);
        mesh.SetNormals(norms);
        mesh.SetUVs(0, uvs);
        mesh.SetTriangles(tris, 0);
        mesh.RecalculateTangents();
        mesh.RecalculateBounds();
        return mesh;
    }

    /// <summary>
    /// Updates an existing Mesh asset in-place so its .meta GUID stays stable across rebuilds,
    /// preserves multi-submesh topologies, and immediately refreshes Unity 6 GPU buffers.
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
            existing.colors = freshMesh.colors;
            existing.uv = freshMesh.uv;
            existing.uv2 = freshMesh.uv2;
            existing.subMeshCount = freshMesh.subMeshCount;
            for (int s = 0; s < freshMesh.subMeshCount; s++)
            {
                existing.SetTriangles(freshMesh.GetTriangles(s), s);
            }
            if (freshMesh.tangents != null && freshMesh.tangents.Length == freshMesh.vertexCount)
                existing.tangents = freshMesh.tangents;
            else
                existing.RecalculateTangents();
            existing.RecalculateBounds();
            existing.UploadMeshData(false);
            EditorUtility.SetDirty(existing);
            Object.DestroyImmediate(freshMesh);
            return existing;
        }

        freshMesh.UploadMeshData(false);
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

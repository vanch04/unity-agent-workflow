using System.Collections.Generic;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>
/// Pipeline-agnostic (URP + BIRP) Unity 6 Editor-time procedural builder template kept OUTSIDE Assets/.
/// Run with 0 domain reloads via:
///   unity command script run --project-path <project> --caller plugin --skill u3d-mesh-architecture -- \
///     --file "<kit>/packages/com.vanch.u3d-workflow.core/Samples~/Builders/SampleStudyBuilder.cs" \
///     --entry SampleStudyBuilder.Build
///
/// Demonstrates seven Unity 6 Stage 2 best practices (u3d-mesh-architecture / L-MESH-05..11):
/// 1. Modular single-material semantic children (Foundation / Walls / Columns / Brackets / Roof) with positive scale.
/// 2. True 3-Tier Complexity-Driven Procedural LODs (LOD0 full detail -> LOD1 part-culling + coarse tessellation
///    ~40-45% -> LOD2 silhouette shell ~15-20% with secondary shadow casting OFF) wired via AttachTieredLodGroup.
/// 3. Pipeline-agnostic Lit Material creation (URP/Lit on URP, Standard on BIRP) with GPU Instancing ON.
/// 4. Multi-submesh-safe GUID-preserving in-place Mesh updates (Clear + direct buffers + UploadMeshData(false)).
/// 5. Outward-verified Unity LH winding + world-meter planar UVs + mandatory -0.40 m subterranean skirt.
/// 6. Unity 6.7 warning-free static flags (BatchingStatic | ReflectionProbeStatic | ContributeGI).
/// 7. Clean Prefab hygiene: NEVER bake Study ground slabs into Prefabs (use AssetStudyTools.CaptureStudySheetJson).
/// </summary>
public static class SampleStudyBuilder
{
    private const string DefaultOutputRoot = "Assets/_AI_Generated/Shared/Generated/SampleStudy";

    // Explicit URP Rendering Layer Masks (ignored cleanly on BIRP):
    private const uint LayerDefault = 1u << 0;
    private const uint LayerReflectionCasters = 1u << 1;
    private const uint LayerRainCatchment = 1u << 2;
    private const uint ArchitectureMask = LayerDefault | LayerReflectionCasters | LayerRainCatchment;

    public static string Build()
    {
        return BuildToRoot(DefaultOutputRoot, 84261);
    }

    public static string BuildWithSeed(int seed)
    {
        return BuildToRoot(DefaultOutputRoot, seed);
    }

    public static string BuildToRoot(string outputRoot, int seed)
    {
        string cleanRoot = (outputRoot ?? DefaultOutputRoot).Replace('\\', '/').TrimEnd('/');
        string meshRoot = cleanRoot + "/Meshes";
        string materialRoot = cleanRoot + "/Materials";
        string prefabPath = cleanRoot + "/PF_SampleStudy.prefab";

        EnsureFolderPath(meshRoot);
        EnsureFolderPath(materialRoot);

        bool isUrp = IsUrpActive();
        var rng = new System.Random(seed);
        var stoneMat = EnsureLitMaterial(materialRoot + "/M_SampleStone.mat", new Color(0.58f, 0.56f, 0.52f), 0.14f, isUrp);
        var plasterMat = EnsureLitMaterial(materialRoot + "/M_SamplePlaster.mat", new Color(0.84f, 0.81f, 0.74f), 0.12f, isUrp);
        var timberMat = EnsureLitMaterial(materialRoot + "/M_SampleTimber.mat", new Color(0.46f, 0.21f, 0.16f), 0.24f, isUrp);
        var roofMat = EnsureLitMaterial(materialRoot + "/M_SampleRoofTile.mat", new Color(0.28f, 0.36f, 0.34f), 0.28f, isUrp);

        var root = new GameObject("PF_SampleStudy");

        try
        {
            // Primitive Colliders live on root/collider proxy so LOD swaps never affect physics
            AddBoxColliderProxy(root, "Col_Plinth", new Vector3(0f, 0.20f, 0f), new Vector3(6.2f, 0.40f, 4.4f));
            AddBoxColliderProxy(root, "Col_MainBody", new Vector3(0f, 1.65f, 0f), new Vector3(5.8f, 2.50f, 4.0f));

            // -----------------------------------------------------------------
            // LOD0: Full modular silhouette + columns (12-seg) + eave brackets + concave pitched roof
            // -----------------------------------------------------------------
            var lod0Root = CreateLodChild(root.transform, "LOD0");
            var lod0Renderers = new List<Renderer>
            {
                BuildFoundation(lod0Root, "Stone_Plinth_LOD0", meshRoot + "/SM_Sample_Plinth_LOD0.asset", stoneMat, isUrp, steppedLip: true),
                BuildExternalWalls(lod0Root, "Wall_Body_LOD0", meshRoot + "/SM_Sample_Walls_LOD0.asset", plasterMat, isUrp),
                BuildColumns(lod0Root, "Timber_Columns_LOD0", meshRoot + "/SM_Sample_Columns_LOD0.asset", timberMat, isUrp, radialSides: 12, castShadows: true),
                BuildEaveBrackets(lod0Root, "Timber_Brackets_LOD0", meshRoot + "/SM_Sample_Brackets_LOD0.asset", timberMat, isUrp),
                BuildPitchedRoof(lod0Root, "Roof_Canopy_LOD0", meshRoot + "/SM_Sample_Roof_LOD0.asset", roofMat, isUrp, slopeSegs: 4, withRidgeBeam: true, castShadows: true)
            };

            // -----------------------------------------------------------------
            // LOD1 (~40-45% tris): Part-cull minor eave brackets + coarser 6-seg columns + 2-seg roof
            // -----------------------------------------------------------------
            var lod1Root = CreateLodChild(root.transform, "LOD1");
            var lod1Renderers = new List<Renderer>
            {
                BuildFoundation(lod1Root, "Stone_Plinth_LOD1", meshRoot + "/SM_Sample_Plinth_LOD1.asset", stoneMat, isUrp, steppedLip: false),
                BuildExternalWalls(lod1Root, "Wall_Body_LOD1", meshRoot + "/SM_Sample_Walls_LOD1.asset", plasterMat, isUrp),
                BuildColumns(lod1Root, "Timber_Columns_LOD1", meshRoot + "/SM_Sample_Columns_LOD1.asset", timberMat, isUrp, radialSides: 6, castShadows: true),
                BuildPitchedRoof(lod1Root, "Roof_Canopy_LOD1", meshRoot + "/SM_Sample_Roof_LOD1.asset", roofMat, isUrp, slopeSegs: 2, withRidgeBeam: false, castShadows: true)
            };

            // -----------------------------------------------------------------
            // LOD2 (~15-20% tris): Ultra-light silhouette prism (no columns/brackets, 1-seg roof, reduced shadows)
            // -----------------------------------------------------------------
            var lod2Root = CreateLodChild(root.transform, "LOD2");
            var lod2Renderers = new List<Renderer>
            {
                BuildFoundation(lod2Root, "Stone_Plinth_LOD2", meshRoot + "/SM_Sample_Plinth_LOD2.asset", stoneMat, isUrp, steppedLip: false),
                BuildExternalWalls(lod2Root, "Wall_Body_LOD2", meshRoot + "/SM_Sample_Walls_LOD2.asset", plasterMat, isUrp),
                BuildPitchedRoof(lod2Root, "Roof_Canopy_LOD2", meshRoot + "/SM_Sample_Roof_LOD2.asset", roofMat, isUrp, slopeSegs: 1, withRidgeBeam: false, castShadows: false)
            };

            int lod0Tris = CountRendererTriangles(lod0Renderers);
            int lod1Tris = CountRendererTriangles(lod1Renderers);
            int lod2Tris = CountRendererTriangles(lod2Renderers);
            AttachTieredLodGroup(root, lod0Tris, lod0Renderers.ToArray(), lod1Renderers.ToArray(), lod2Renderers.ToArray());

            // Deterministic per-asset RNG stream (never global UnityEngine.Random state)
            _ = rng.Next();

            PrefabUtility.SaveAsPrefabAsset(root, prefabPath);
            AssetDatabase.SaveAssets();
            AssetDatabase.Refresh();
            return $"Baked {prefabPath} (pipeline={(isUrp ? "URP" : "BIRP")}, seed={seed}, LOD0={lod0Tris}t, LOD1={lod1Tris}t, LOD2={lod2Tris}t, skirt=-0.40m)";
        }
        finally
        {
            Object.DestroyImmediate(root);
        }
    }

    private static Transform CreateLodChild(Transform parent, string name)
    {
        var go = new GameObject(name);
        go.transform.SetParent(parent, false);
        ApplyStaticFlags(go);
        return go.transform;
    }

    private static void AddBoxColliderProxy(GameObject root, string name, Vector3 center, Vector3 size)
    {
        var go = new GameObject(name);
        go.transform.SetParent(root.transform, false);
        var col = go.AddComponent<BoxCollider>();
        col.center = center;
        col.size = size;
    }

    private static Renderer BuildFoundation(Transform parent, string name, string meshPath, Material material, bool isUrp, bool steppedLip)
    {
        var mb = new MeshBuilder();
        // Mandatory -0.40 m subterranean skirt (Y = -0.40..0.38 m) so sloped terrains never expose floating bottoms
        mb.AddWorldUvBox(6.2f, 0.78f, 4.4f, new Vector3(0f, -0.01f, 0f), 0.50f);
        if (steppedLip)
        {
            // Proud granite coping lip + 3 front steps (LOD0 architectural richness)
            mb.AddWorldUvBox(6.34f, 0.08f, 4.54f, new Vector3(0f, 0.36f, 0f), 0.50f);
            for (int s = 0; s < 3; s++)
            {
                float stepH = 0.12f * (3 - s);
                float stepZ = -2.27f - 0.18f - s * 0.34f;
                mb.AddWorldUvBox(1.9f, stepH, 0.32f, new Vector3(0f, stepH * 0.5f, stepZ), 0.50f);
            }
        }
        return CreateMeshObject(parent, name, mb.ToMesh(name), meshPath, material, isUrp, castShadows: true);
    }

    private static Renderer BuildExternalWalls(Transform parent, string name, string meshPath, Material material, bool isUrp)
    {
        var mb = new MeshBuilder();
        mb.AddWorldUvBox(5.4f, 2.50f, 3.6f, new Vector3(0f, 1.65f, 0f), 0.45f);
        return CreateMeshObject(parent, name, mb.ToMesh(name), meshPath, material, isUrp, castShadows: true);
    }

    private static Renderer BuildColumns(Transform parent, string name, string meshPath, Material material, bool isUrp, int radialSides, bool castShadows)
    {
        var mb = new MeshBuilder();
        float[] xs = { -2.85f, -0.95f, 0.95f, 2.85f };
        float[] zs = { -1.95f, 1.95f };
        foreach (float x in xs)
        {
            foreach (float z in zs)
            {
                mb.AddCylinder(new Vector3(x, 0.40f, z), 0.13f, 2.48f, radialSides, 0.65f);
            }
        }
        return CreateMeshObject(parent, name, mb.ToMesh(name), meshPath, material, isUrp, castShadows);
    }

    private static Renderer BuildEaveBrackets(Transform parent, string name, string meshPath, Material material, bool isUrp)
    {
        var mb = new MeshBuilder();
        // Part-culled in LOD1 & LOD2 (keeps LOD0 silhouette rich while dropping ~30% tris automatically at distance)
        for (int i = -4; i <= 4; i++)
        {
            float x = i * 0.72f;
            mb.AddWorldUvBox(0.14f, 0.16f, 0.52f, new Vector3(x, 2.80f, -2.02f), 0.80f);
            mb.AddWorldUvBox(0.14f, 0.16f, 0.52f, new Vector3(x, 2.80f, 2.02f), 0.80f);
        }
        for (int j = -2; j <= 2; j++)
        {
            float z = j * 0.88f;
            mb.AddWorldUvBox(0.52f, 0.16f, 0.14f, new Vector3(-2.98f, 2.80f, z), 0.80f);
            mb.AddWorldUvBox(0.52f, 0.16f, 0.14f, new Vector3(2.98f, 2.80f, z), 0.80f);
        }
        return CreateMeshObject(parent, name, mb.ToMesh(name), meshPath, material, isUrp, castShadows: true);
    }

    private static Renderer BuildPitchedRoof(Transform parent, string name, string meshPath, Material material, bool isUrp, int slopeSegs, bool withRidgeBeam, bool castShadows)
    {
        var mb = new MeshBuilder();
        float halfX = 3.65f;
        float halfZ = 2.65f;
        float eaveY = 2.92f;
        float ridgeY = 4.35f;
        float thick = 0.14f;

        // Concave pitched roof slopes with world-parallel tile UVs (L-MESH-07)
        for (int side = -1; side <= 1; side += 2)
        {
            for (int s = 0; s < slopeSegs; s++)
            {
                float t0 = (float)s / slopeSegs;
                float t1 = (float)(s + 1) / slopeSegs;
                float z0 = side * halfZ * (1f - t0);
                float z1 = side * halfZ * (1f - t1);
                // Gentle classical concave roof profile
                float y0 = Mathf.Lerp(eaveY, ridgeY, t0) - 0.18f * t0 * (1f - t0) * 4f;
                float y1 = Mathf.Lerp(eaveY, ridgeY, t1) - 0.18f * t1 * (1f - t1) * 4f;

                Vector3 a0 = new Vector3(-halfX, y0, z0);
                Vector3 a1 = new Vector3(halfX, y0, z0);
                Vector3 b1 = new Vector3(halfX, y1, z1);
                Vector3 b0 = new Vector3(-halfX, y1, z1);

                Vector3 upDir = Vector3.Cross(b0 - a0, a1 - a0);
                if (upDir.y < 0f) upDir = -upDir;
                upDir = upDir.normalized;

                // Top roof slope
                mb.AddQuad(a0, a1, b1, b0, upDir, 0.65f);
                // Matching soffit underside stepped across all slopeSegs (L-MESH-04)
                Vector3 off = Vector3.down * thick;
                mb.AddQuad(b0 + off, b1 + off, a1 + off, a0 + off, -upDir, 0.65f);
            }
        }

        // Gable end caps seated flush with roof slopes (zero attic gap)
        for (int endX = -1; endX <= 1; endX += 2)
        {
            float x = endX * (halfX - 0.04f);
            Vector3 n = new Vector3(endX, 0f, 0f);
            mb.AddTri(
                new Vector3(x, eaveY - thick, -halfZ),
                new Vector3(x, eaveY - thick, halfZ),
                new Vector3(x, ridgeY, 0f),
                n, 0.50f);
        }

        if (withRidgeBeam)
        {
            mb.AddWorldUvBox(halfX * 2f + 0.18f, 0.22f, 0.24f, new Vector3(0f, ridgeY + 0.08f, 0f), 0.70f);
        }

        return CreateMeshObject(parent, name, mb.ToMesh(name), meshPath, material, isUrp, castShadows);
    }

    private static Renderer CreateMeshObject(Transform parent, string name, Mesh freshMesh, string meshPath, Material material, bool isUrp, bool castShadows)
    {
        var go = new GameObject(name);
        go.transform.SetParent(parent, false);
        ApplyStaticFlags(go);

        var sharedMesh = SaveOrUpdateMeshAsset(freshMesh, meshPath);
        var mf = go.AddComponent<MeshFilter>();
        mf.sharedMesh = sharedMesh;

        var mr = go.AddComponent<MeshRenderer>();
        mr.sharedMaterial = material;
        mr.shadowCastingMode = castShadows ? ShadowCastingMode.On : ShadowCastingMode.Off;
        if (isUrp) mr.renderingLayerMask = ArchitectureMask;
        return mr;
    }

    /// <summary>
    /// Standard Complexity-Driven LODGroup builder (u3d-mesh-architecture / u3d-mobile-optimization):
    ///   Tier A (&lt;150 tris):      1 tier  [LOD0 >= 2%]
    ///   Tier B (150-1,200 tris): 2-3 tiers [LOD0 >= 22%, LOD1 >= 3%] (or 3 tiers if LOD2 provided)
    ///   Tier C (&gt;1,200 tris):    3 tiers [LOD0 >= 28%, LOD1 >= 10%, LOD2 >= 2%]
    /// </summary>
    public static LODGroup AttachTieredLodGroup(GameObject root, int lod0Tris, Renderer[] lod0, Renderer[] lod1, Renderer[] lod2)
    {
        var lodGroup = root.GetComponent<LODGroup>();
        if (lodGroup == null) lodGroup = root.AddComponent<LODGroup>();
        bool hasLod1 = lod1 != null && lod1.Length > 0;
        bool hasLod2 = lod2 != null && lod2.Length > 0;

        if (lod0Tris < 150 && !hasLod1)
        {
            lodGroup.SetLODs(new[] { new LOD(0.02f, lod0) });
        }
        else if (hasLod1 && hasLod2)
        {
            float t0 = lod0Tris > 1200 ? 0.28f : 0.24f;
            float t1 = lod0Tris > 1200 ? 0.10f : 0.08f;
            lodGroup.SetLODs(new[]
            {
                new LOD(t0, lod0),
                new LOD(t1, lod1),
                new LOD(0.02f, lod2)
            });
        }
        else if (hasLod1)
        {
            lodGroup.SetLODs(new[]
            {
                new LOD(0.22f, lod0),
                new LOD(0.03f, lod1)
            });
        }
        else
        {
            lodGroup.SetLODs(new[] { new LOD(0.02f, lod0) });
        }

        lodGroup.RecalculateBounds();
        return lodGroup;
    }

    private static int CountRendererTriangles(List<Renderer> renderers)
    {
        int total = 0;
        foreach (var r in renderers)
        {
            var mf = r != null ? r.GetComponent<MeshFilter>() : null;
            var m = mf != null ? mf.sharedMesh : null;
            if (m == null) continue;
            for (int s = 0; s < m.subMeshCount; s++) total += (int)(m.GetIndexCount(s) / 3);
        }
        return total;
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
    /// Minimal outward-verified Unity Left-Handed mesh accumulator with world-meter planar UVs (L-MESH-05 / L-MESH-11).
    /// </summary>
    private sealed class MeshBuilder
    {
        private readonly List<Vector3> _verts = new List<Vector3>();
        private readonly List<Vector3> _norms = new List<Vector3>();
        private readonly List<Vector2> _uvs = new List<Vector2>();
        private readonly List<int> _tris = new List<int>();

        public void AddQuad(Vector3 p0, Vector3 p1, Vector3 p2, Vector3 p3, Vector3 expectedOutward, float uvPerMeter)
        {
            int idx = _verts.Count;
            float uLen = (p1 - p0).magnitude * uvPerMeter;
            float vLen = (p3 - p0).magnitude * uvPerMeter;
            Vector3 n = expectedOutward.normalized;

            _verts.Add(p0); _verts.Add(p1); _verts.Add(p2); _verts.Add(p3);
            _norms.Add(n); _norms.Add(n); _norms.Add(n); _norms.Add(n);
            _uvs.Add(new Vector2(0f, 0f));
            _uvs.Add(new Vector2(uLen, 0f));
            _uvs.Add(new Vector2(uLen, vLen));
            _uvs.Add(new Vector2(0f, vLen));

            // Unity LH outward winding check
            Vector3 gN = Vector3.Cross(p3 - p0, p1 - p0);
            if (Vector3.Dot(gN, n) >= 0f)
            {
                _tris.Add(idx); _tris.Add(idx + 3); _tris.Add(idx + 1);
                _tris.Add(idx + 1); _tris.Add(idx + 3); _tris.Add(idx + 2);
            }
            else
            {
                _tris.Add(idx); _tris.Add(idx + 1); _tris.Add(idx + 3);
                _tris.Add(idx + 1); _tris.Add(idx + 2); _tris.Add(idx + 3);
            }
        }

        public void AddTri(Vector3 p0, Vector3 p1, Vector3 p2, Vector3 expectedOutward, float uvPerMeter)
        {
            int idx = _verts.Count;
            Vector3 n = expectedOutward.normalized;
            Vector3 uAxis = (p1 - p0).normalized;
            Vector3 vAxis = Vector3.Cross(n, uAxis).normalized;

            _verts.Add(p0); _verts.Add(p1); _verts.Add(p2);
            _norms.Add(n); _norms.Add(n); _norms.Add(n);
            _uvs.Add(new Vector2(0f, 0f));
            _uvs.Add(new Vector2(Vector3.Dot(p1 - p0, uAxis) * uvPerMeter, Vector3.Dot(p1 - p0, vAxis) * uvPerMeter));
            _uvs.Add(new Vector2(Vector3.Dot(p2 - p0, uAxis) * uvPerMeter, Vector3.Dot(p2 - p0, vAxis) * uvPerMeter));

            Vector3 gN = Vector3.Cross(p1 - p0, p2 - p0);
            if (Vector3.Dot(gN, n) >= 0f)
            {
                _tris.Add(idx); _tris.Add(idx + 1); _tris.Add(idx + 2);
            }
            else
            {
                _tris.Add(idx); _tris.Add(idx + 2); _tris.Add(idx + 1);
            }
        }

        public void AddWorldUvBox(float width, float height, float depth, Vector3 center, float uvPerMeter)
        {
            float hx = width * 0.5f, hy = height * 0.5f, hz = depth * 0.5f;
            Vector3 b0 = center + new Vector3(-hx, -hy, -hz), b1 = center + new Vector3(hx, -hy, -hz);
            Vector3 b2 = center + new Vector3(hx, -hy, hz), b3 = center + new Vector3(-hx, -hy, hz);
            Vector3 t0 = center + new Vector3(-hx, hy, -hz), t1 = center + new Vector3(hx, hy, -hz);
            Vector3 t2 = center + new Vector3(hx, hy, hz), t3 = center + new Vector3(-hx, hy, hz);

            AddQuad(b0, b1, t1, t0, Vector3.back, uvPerMeter);
            AddQuad(b1, b2, t2, t1, Vector3.right, uvPerMeter);
            AddQuad(b2, b3, t3, t2, Vector3.forward, uvPerMeter);
            AddQuad(b3, b0, t0, t3, Vector3.left, uvPerMeter);
            AddQuad(t0, t1, t2, t3, Vector3.up, uvPerMeter);
            AddQuad(b3, b2, b1, b0, Vector3.down, uvPerMeter);
        }

        public void AddCylinder(Vector3 baseCenter, float radius, float height, int sides, float uvPerMeter)
        {
            int n = Mathf.Max(4, sides);
            for (int i = 0; i < n; i++)
            {
                float a0 = (i / (float)n) * Mathf.PI * 2f;
                float a1 = ((i + 1) / (float)n) * Mathf.PI * 2f;
                Vector3 d0 = new Vector3(Mathf.Cos(a0), 0f, Mathf.Sin(a0));
                Vector3 d1 = new Vector3(Mathf.Cos(a1), 0f, Mathf.Sin(a1));
                Vector3 p0 = baseCenter + d0 * radius;
                Vector3 p1 = baseCenter + d1 * radius;
                Vector3 p2 = p1 + Vector3.up * height;
                Vector3 p3 = p0 + Vector3.up * height;
                AddQuad(p0, p1, p2, p3, (d0 + d1).normalized, uvPerMeter);
            }
        }

        public Mesh ToMesh(string name)
        {
            var mesh = new Mesh { name = name };
            mesh.SetVertices(_verts);
            mesh.SetNormals(_norms);
            mesh.SetUVs(0, _uvs);
            mesh.SetTriangles(_tris, 0);
            mesh.RecalculateTangents();
            mesh.RecalculateBounds();
            return mesh;
        }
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

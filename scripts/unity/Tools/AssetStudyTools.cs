using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Newtonsoft.Json;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>
/// Shared Stage 2 Asset Generation & Verification Toolkit kept OUTSIDE Assets/ (0 domain reloads).
/// Pipeline-agnostic (works identically on Unity 6 URP 17+ AND Built-in Render Pipeline BIRP).
///
/// Entry points:
///   1. AuditPrefabGeometryJson(string prefabAssetPath)
///        -> Audits L-MESH-10/11 & L-REF-05 hygiene: outward LH winding, fast bucketed coplanar
///           Z-fighting detection, negative scale, baked Study slabs, LODs, Colliders, GPU Instancing,
///           subterranean skirt depth, and pipeline shader compatibility.
///   2. ConfigurePbrTextureSetJson(string assetFolderAndStem, bool isCutout, bool isHeroNormal)
///        -> Applies Android Mobile ASTC 6x6/5x5/4x4, NormalMap Linear, MaskMap Linear,
///           isReadable=false, mipmapEnabled=true, and mipMapsPreserveCoverage=true (for cutouts).
///   3. CaptureStudySheetJson(string prefabAssetPath, string outDirRel, bool saveStudyScene, string studyScenePath)
///        -> Mounts Prefab beside 1.70 m Human proxy + camera-safe #808080 Y=0 baseline slab,
///           captures 6 distortion-free 1280x720 (16:9) sRGB RenderTexture PNGs
///           (Front / Side / Rear / TopDown / Iso / Low underside), and emits exact normalized
///           --ren-plinth x0,x1,yBase coords for overlay_compare.py --mode plinth!
///   4. RenderTurntableJson(string pathsCsv, string outPngPath, int tileSize, float pitchDeg, float yawDeg)
///        -> Generalized 4-angle orientation turntable (0/90/180/270 deg) under calibrated map camera
///           (L-LAY-07) with Cyan (-Z) and Yellow (+X) ground axes.
///   5. WireMultiLodPrefabsJson(string specJson)
///        -> Shared data-driven 3-LOD Prefab packager: wires 1..N Blender FBXs into Unity Prefabs with
///           per-submesh or single material binding, _LOD0/_LOD1/_LOD2 LODGroup (with automatic Ortho-safe
///           threshold clamping when orthoSize > 0), primitive BoxColliders, and Unity 6 static flags.
/// </summary>
public static class AssetStudyTools
{
    // =========================================================================
    // 1. PREFAB GEOMETRY, WINDING, COPLANAR Z-FIGHTING & HYGIENE AUDITOR
    // =========================================================================
    public static string AuditPrefabGeometryJson(string prefabAssetPath)
    {
        string normPath = (prefabAssetPath ?? "").Replace("\\", "/").Trim();
        var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(normPath);
        if (prefab == null)
        {
            return JsonConvert.SerializeObject(new { passed = false, error = $"Prefab not found: '{normPath}'" }, Formatting.Indented);
        }

        bool isUrp = IsUrpActive();
        string pipeline = isUrp ? "URP" : "BIRP";
        var errors = new List<string>();
        var warnings = new List<string>();
        var negativeScaleNodes = new List<string>();
        var bakedStudyHelpers = new List<string>();
        var instancingDisabledMats = new List<string>();
        var coplanarSamples = new List<string>();
        var uniqueMeshes = new HashSet<Mesh>();
        var uniqueMats = new HashSet<Material>();

        int lod0Tris = 0;
        int lodTierCount = 0;
        int[] lodTriangles = Array.Empty<int>();
        float[] lodScreenHeights = Array.Empty<float>();
        bool hasDegenerateLod = false;
        int primColliders = 0;
        int meshColliders = 0;
        int invertedTriCount = 0;
        int coplanarOverlapCount = 0;
        int activeChildRenderers = 0;
        Bounds wb = new Bounds();
        bool hasBounds = false;

        GameObject inst = null;
        try
        {
            inst = UnityEngine.Object.Instantiate(prefab, Vector3.zero, Quaternion.identity);
            inst.hideFlags = HideFlags.HideAndDontSave;

            // Identify LOD0/LOD1/LOD2 renderers & audit per-tier triangles and monotonic screen thresholds
            var secondaryLod = new HashSet<Renderer>();
            var lodGroups = inst.GetComponentsInChildren<LODGroup>(true);
            int maxTiers = 0;
            foreach (var lg in lodGroups) maxTiers = Mathf.Max(maxTiers, lg.GetLODs().Length);
            lodTierCount = maxTiers;
            if (maxTiers > 0)
            {
                lodTriangles = new int[maxTiers];
                lodScreenHeights = new float[maxTiers];
            }

            foreach (var lg in lodGroups)
            {
                var lods = lg.GetLODs();
                var l0 = new HashSet<Renderer>();
                float prevH = 2.0f;
                for (int l = 0; l < lods.Length; l++)
                {
                    float sh = lods[l].screenRelativeTransitionHeight;
                    if (sh > lodScreenHeights[l]) lodScreenHeights[l] = (float)Math.Round(sh, 3);
                    if (sh >= prevH - 1e-4f)
                        errors.Add($"LODGroup '{lg.name}' LOD{l} screenHeight={sh:F3} is not strictly below previous tier ({prevH:F3}).");
                    prevH = sh;

                    int tierTris = 0;
                    int validRends = 0;
                    var tierSet = new HashSet<Renderer>();
                    if (lods[l].renderers != null)
                    {
                        foreach (var rl in lods[l].renderers)
                        {
                            if (rl == null) continue;
                            validRends++;
                            tierSet.Add(rl);
                            tierTris += CountRendererMeshTriangles(rl);
                            if (l == 0) l0.Add(rl);
                            else if (!l0.Contains(rl)) secondaryLod.Add(rl);
                        }
                    }
                    lodTriangles[l] += tierTris;
                    if (validRends == 0)
                        errors.Add($"LODGroup '{lg.name}' LOD{l} has 0 assigned renderers (empty LOD tier).");
                    if (l > 0 && tierSet.Count > 0 && tierSet.SetEquals(l0))
                    {
                        hasDegenerateLod = true;
                        errors.Add($"LODGroup '{lg.name}' LOD{l} references identical renderers to LOD0 (no-op LOD).");
                    }
                }
            }

            // Bucketed world-space triangles for fast O(N) coplanar Z-fighting detection across parts
            var planeBuckets = new Dictionary<long, List<WorldTri>>();

            foreach (var t in inst.GetComponentsInChildren<Transform>(true))
            {
                string tn = t.name;
                if (tn.IndexOf("StudyOnly_Y0_GroundBaseline", StringComparison.OrdinalIgnoreCase) >= 0 ||
                    tn.IndexOf("PresentationIsland", StringComparison.OrdinalIgnoreCase) >= 0)
                {
                    bakedStudyHelpers.Add(tn);
                    errors.Add($"Study helper '{tn}' must NOT be baked inside Prefab (L-REF-05).");
                }
                Vector3 ls = t.localScale;
                if (ls.x < -1e-4f || ls.y < -1e-4f || ls.z < -1e-4f)
                {
                    negativeScaleNodes.Add($"{tn} ({ls.x:F2},{ls.y:F2},{ls.z:F2})");
                    warnings.Add($"Negative localScale on '{tn}'; use positive scale + Y rotation (L-MESH-10).");
                }
            }

            foreach (var r in inst.GetComponentsInChildren<Renderer>(true))
            {
                if (!r.enabled || !r.gameObject.activeInHierarchy || secondaryLod.Contains(r)) continue;
                activeChildRenderers++;

                Mesh m = null;
                if (r is MeshRenderer)
                {
                    var mf = r.GetComponent<MeshFilter>();
                    if (mf != null) m = mf.sharedMesh;
                }
                else if (r is SkinnedMeshRenderer smr) m = smr.sharedMesh;

                bool isCutoutOrDoubleSided = false;
                bool hasNormalMap = false;
                foreach (var mat in r.sharedMaterials)
                {
                    if (mat == null)
                    {
                        errors.Add($"Missing material on child '{r.name}'.");
                        continue;
                    }
                    if (mat.HasProperty("_BumpMap") && mat.GetTexture("_BumpMap") != null)
                        hasNormalMap = true;
                    string sName = mat.shader != null ? mat.shader.name : "<null>";
                    if (sName.IndexOf("Foliage", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        sName.IndexOf("Grass", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        sName.IndexOf("Cutout", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        mat.IsKeywordEnabled("_ALPHATEST_ON"))
                    {
                        isCutoutOrDoubleSided = true;
                    }
                    if (uniqueMats.Add(mat))
                    {
                        if (sName == "<null>" || sName.Contains("InternalErrorShader"))
                            errors.Add($"Broken/pink shader '{sName}' on material '{mat.name}'.");
                        else if (isUrp && (sName == "Standard" || sName.StartsWith("Legacy Shaders/")))
                            errors.Add($"BIRP shader '{sName}' used in URP on material '{mat.name}'.");
                        else if (!isUrp && sName.StartsWith("Universal Render Pipeline/"))
                            errors.Add($"URP shader '{sName}' used in BIRP on material '{mat.name}'.");
                        if (!mat.enableInstancing)
                            instancingDisabledMats.Add(mat.name);
                    }
                }

                if (m != null)
                {
                    if (uniqueMeshes.Add(m) && hasNormalMap)
                    {
                        string mPath = AssetDatabase.GetAssetPath(m);
                        if (!string.IsNullOrEmpty(mPath) && mPath.EndsWith(".fbx", StringComparison.OrdinalIgnoreCase))
                        {
                            var mImp = AssetImporter.GetAtPath(mPath) as ModelImporter;
                            if (mImp != null && mImp.importNormals != ModelImporterNormals.Import)
                                errors.Add($"FBX '{Path.GetFileName(mPath)}' has importNormals={mImp.importNormals} instead of Import (breaks Cycles tangent-space normal maps!).");
                        }
                    }
                    int tris = CountTriangles(m);
                    lod0Tris += tris;
                    if (!hasBounds) { wb = r.bounds; hasBounds = true; } else wb.Encapsulate(r.bounds);

                    // Outward winding check & coplanar plane bucketing (skip foliage cutout cards)
                    if (!isCutoutOrDoubleSided && m.isReadable)
                    {
                        var verts = m.vertices;
                        var norms = m.normals;
                        bool hasNorms = norms != null && norms.Length == verts.Length;
                        var l2w = r.transform.localToWorldMatrix;
                        var nMat = l2w.inverse.transpose;
                        string partId = $"{r.name}#{activeChildRenderers}";

                        for (int s = 0; s < m.subMeshCount; s++)
                        {
                            var idx = m.GetTriangles(s);
                            for (int i = 0; i + 2 < idx.Length; i += 3)
                            {
                                int i0 = idx[i], i1 = idx[i + 1], i2 = idx[i + 2];
                                Vector3 p0 = l2w.MultiplyPoint3x4(verts[i0]);
                                Vector3 p1 = l2w.MultiplyPoint3x4(verts[i1]);
                                Vector3 p2 = l2w.MultiplyPoint3x4(verts[i2]);
                                Vector3 gN = Vector3.Cross(p1 - p0, p2 - p0);
                                float area2 = gN.magnitude;
                                if (area2 < 1e-6f) continue;
                                Vector3 unitN = gN / area2;

                                if (hasNorms)
                                {
                                    Vector3 avgN = (nMat.MultiplyVector(norms[i0]) + nMat.MultiplyVector(norms[i1]) + nMat.MultiplyVector(norms[i2])).normalized;
                                    if (avgN.sqrMagnitude > 0.25f && Vector3.Dot(unitN, avgN) < -0.15f)
                                        invertedTriCount++;
                                }

                                // Quantize plane key (normal rounded to 0.05, plane distance rounded to 1.5 cm)
                                int nx = Mathf.RoundToInt(unitN.x * 20f);
                                int ny = Mathf.RoundToInt(unitN.y * 20f);
                                int nz = Mathf.RoundToInt(unitN.z * 20f);
                                float dPlane = Vector3.Dot(unitN, p0);
                                int dq = Mathf.RoundToInt(dPlane / 0.015f);
                                long key = ((long)(nx + 32) << 42) ^ ((long)(ny + 32) << 34) ^ ((long)(nz + 32) << 26) ^ (long)(dq + 100000);
                                if (!planeBuckets.TryGetValue(key, out var list))
                                {
                                    list = new List<WorldTri>();
                                    planeBuckets[key] = list;
                                }
                                if (list.Count < 400)
                                {
                                    var tb = new Bounds(p0, Vector3.zero);
                                    tb.Encapsulate(p1); tb.Encapsulate(p2);
                                    list.Add(new WorldTri { partId = partId, partName = r.name, p0 = p0, p1 = p1, p2 = p2, n = unitN, b = tb });
                                }
                            }
                        }
                    }
                }
            }

            // Detect cross-part coplanar Z-fighting (< 1.5 cm plane distance, overlapping footprint > 3 cm)
            const float planeEps = 0.015f;
            const float overlapEps = 0.03f;
            foreach (var kv in planeBuckets)
            {
                var list = kv.Value;
                if (list.Count < 2) continue;
                for (int i = 0; i < list.Count; i++)
                {
                    var ta = list[i];
                    for (int j = i + 1; j < list.Count; j++)
                    {
                        var tb = list[j];
                        if (ta.partId == tb.partId) continue; // Only cross-part Z-fighting overlaps
                        if (Vector3.Dot(ta.n, tb.n) < 0.995f) continue;
                        if (ta.b.max.x + planeEps < tb.b.min.x || tb.b.max.x + planeEps < ta.b.min.x) continue;
                        if (ta.b.max.y + planeEps < tb.b.min.y || tb.b.max.y + planeEps < ta.b.min.y) continue;
                        if (ta.b.max.z + planeEps < tb.b.min.z || tb.b.max.z + planeEps < ta.b.min.z) continue;

                        Vector3 ca = (ta.p0 + ta.p1 + ta.p2) / 3f;
                        Vector3 cb = (tb.p0 + tb.p1 + tb.p2) / 3f;
                        float pDist = Mathf.Abs(Vector3.Dot(ta.n, cb - ca));
                        if (pDist >= planeEps) continue;

                        Vector3 u = (ta.p1 - ta.p0).normalized;
                        if (u.sqrMagnitude < 0.5f) continue;
                        Vector3 v = Vector3.Cross(ta.n, u).normalized;
                        ProjectTriUV(ta, u, v, out float aMinU, out float aMaxU, out float aMinV, out float aMaxV);
                        ProjectTriUV(tb, u, v, out float bMinU, out float bMaxU, out float bMinV, out float bMaxV);
                        if (Mathf.Min(aMaxU, bMaxU) - Mathf.Max(aMinU, bMinU) > overlapEps &&
                            Mathf.Min(aMaxV, bMaxV) - Mathf.Max(aMinV, bMinV) > overlapEps)
                        {
                            coplanarOverlapCount++;
                            if (coplanarSamples.Count < 8)
                                coplanarSamples.Add($"{ta.partName} vs {tb.partName} @({ca.x:F2},{ca.y:F2},{ca.z:F2}) d={pDist:F4}m");
                        }
                    }
                }
            }

            foreach (var col in inst.GetComponentsInChildren<Collider>(true))
            {
                if (col is MeshCollider) meshColliders++;
                else primColliders++;
            }
        }
        finally
        {
            if (inst != null) UnityEngine.Object.DestroyImmediate(inst);
        }

        if (invertedTriCount > 0)
            errors.Add($"Detected {invertedTriCount} inverted triangles (geometric normal opposes vertex normal; check Unity LH winding, L-MESH-11).");
        if (coplanarOverlapCount > 0)
            warnings.Add($"Detected {coplanarOverlapCount} cross-part coplanar overlaps (<1.5 cm, possible Z-fighting, L-MESH-11).");
        if (instancingDisabledMats.Count > 0)
            warnings.Add($"{instancingDisabledMats.Count} material(s) have GPU Instancing disabled: {string.Join(", ", instancingDisabledMats)}.");
        if (meshColliders > 0)
            warnings.Add($"Prefab uses {meshColliders} MeshCollider(s); prefer BoxCollider/CapsuleCollider proxies on Mobile.");
        // Complexity-Driven LOD Tier Gate (u3d-mesh-architecture / u3d-mobile-optimization)
        string requiredLodTier = lod0Tris < 150 ? "A" : (lod0Tris <= 1200 ? "B" : "C");
        int requiredLodCount = lod0Tris < 150 ? 1 : (lod0Tris <= 1200 ? 2 : 3);
        bool lodGateOk = true;
        if (lod0Tris >= 150 && lod0Tris <= 1200)
        {
            if (lodTierCount < 2)
            {
                lodGateOk = false;
                errors.Add($"Tier B Prefab ({lod0Tris} LOD0 tris) requires >= 2 LOD tiers (LOD0 + LOD1 ~45%), found {lodTierCount}.");
            }
            else if (!hasDegenerateLod && lodTriangles.Length >= 2 && lodTriangles[1] > Mathf.CeilToInt(lod0Tris * 0.65f))
            {
                lodGateOk = false;
                errors.Add($"Tier B LOD1 ({lodTriangles[1]} tris) exceeds 65% of LOD0 ({lod0Tris} tris); reduce mesh or cull minor parts.");
            }
        }
        else if (lod0Tris > 1200)
        {
            if (lodTierCount < 3)
            {
                lodGateOk = false;
                errors.Add($"Tier C Hero Prefab ({lod0Tris} LOD0 tris) requires >= 3 LOD tiers (LOD0/LOD1/LOD2), found {lodTierCount}.");
            }
            else if (!hasDegenerateLod && lodTriangles.Length >= 3)
            {
                if (lodTriangles[1] > Mathf.CeilToInt(lod0Tris * 0.55f))
                {
                    lodGateOk = false;
                    errors.Add($"Tier C LOD1 ({lodTriangles[1]} tris) exceeds 55% of LOD0 ({lod0Tris} tris).");
                }
                if (lodTriangles[2] > Mathf.CeilToInt(lod0Tris * 0.25f) || lodTriangles[2] >= lodTriangles[1])
                {
                    lodGateOk = false;
                    errors.Add($"Tier C LOD2 ({lodTriangles[2]} tris) must be <= 25% of LOD0 ({lod0Tris} tris) and strictly below LOD1 ({lodTriangles[1]} tris).");
                }
            }
        }
        else if (lod0Tris >= 60 && lodTierCount == 0)
        {
            warnings.Add($"Tier A Prefab ({lod0Tris} tris) has no LODGroup (optional 1-tier distance culling >= 2% recommended).");
        }
        if (hasBounds && wb.min.y > -0.05f && wb.size.y > 1.2f)
            warnings.Add($"Prefab minY={wb.min.y:F2}m has no subterranean terrain skirt (-0.35..-0.50 m recommended for buildings/trees).");

        return JsonConvert.SerializeObject(new
        {
            prefab = normPath,
            detectedPipeline = pipeline,
            passed = errors.Count == 0,
            childRendererCount = activeChildRenderers,
            uniqueMeshCount = uniqueMeshes.Count,
            lod0Triangles = lod0Tris,
            requiredLodTier = requiredLodTier,
            requiredLodCount = requiredLodCount,
            lodTierCount = lodTierCount,
            lodTriangles = lodTriangles,
            lodScreenHeights = lodScreenHeights,
            lodGatePassed = lodGateOk && !hasDegenerateLod,
            primitiveColliderCount = primColliders,
            meshColliderCount = meshColliders,
            invertedTriangles = invertedTriCount,
            coplanarOverlaps = coplanarOverlapCount,
            coplanarSamples = coplanarSamples.ToArray(),
            negativeScaleNodes = negativeScaleNodes.ToArray(),
            bakedStudyHelpers = bakedStudyHelpers.ToArray(),
            boundsSizeMeters = hasBounds ? $"{wb.size.x:F2}x{wb.size.z:F2}x{wb.size.y:F2}" : "0x0x0",
            boundsMinY = hasBounds ? Math.Round(wb.min.y, 3) : 0.0,
            boundsMaxY = hasBounds ? Math.Round(wb.max.y, 3) : 0.0,
            errors = errors.ToArray(),
            warnings = warnings.ToArray()
        }, Formatting.Indented);
    }

    // =========================================================================
    // 2. ANDROID ASTC & CUTOUT PBR TEXTURE IMPORTER LOCK (L-PBR-03 / L-FOL-01)
    // =========================================================================
    public static string ConfigurePbrTextureSetJson(string assetFolderAndStem, bool isCutout, bool isHeroNormal)
    {
        string stem = (assetFolderAndStem ?? "").Replace("\\", "/").Trim();
        var configured = new List<string>();
        var missing = new List<string>();

        void ConfigureOne(string suffix, bool isNormal, bool isMask, bool cutoutAlpha)
        {
            string path = stem + suffix;
            var imp = AssetImporter.GetAtPath(path) as TextureImporter;
            if (imp == null)
            {
                missing.Add(path);
                return;
            }

            imp.textureType = isNormal ? TextureImporterType.NormalMap : TextureImporterType.Default;
            imp.sRGBTexture = !(isNormal || isMask);
            imp.mipmapEnabled = true;
            imp.isReadable = false;
            imp.anisoLevel = isMask ? 1 : 4;
            imp.alphaIsTransparency = cutoutAlpha;
            imp.mipMapsPreserveCoverage = cutoutAlpha;
            if (cutoutAlpha) imp.alphaTestReferenceValue = 0.42f;

            var android = imp.GetPlatformTextureSettings("Android");
            android.overridden = true;
            android.maxTextureSize = 2048;
            android.format = isNormal
                ? (isHeroNormal ? TextureImporterFormat.ASTC_4x4 : TextureImporterFormat.ASTC_5x5)
                : TextureImporterFormat.ASTC_6x6;
            imp.SetPlatformTextureSettings(android);

            imp.SaveAndReimport();
            configured.Add(path);
        }

        ConfigureOne("_D.png", false, false, isCutout);
        ConfigureOne("_N.png", true, false, false);
        ConfigureOne("_M.png", false, true, false);

        return JsonConvert.SerializeObject(new
        {
            stem = stem,
            isCutout = isCutout,
            isHeroNormal = isHeroNormal,
            configured = configured.ToArray(),
            missing = missing.ToArray()
        }, Formatting.Indented);
    }

    // =========================================================================
    // 3. DISTORTION-FREE 1280x720 (16:9) STUDY CAPTURE + PLINTH COORDS (L-REF-03/05)
    // =========================================================================
    public static string CaptureStudySheetJson(
        string prefabAssetPath,
        string outDirRel,
        bool saveStudyScene,
        string studyScenePath)
    {
        string normPath = (prefabAssetPath ?? "").Replace("\\", "/").Trim();
        var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(normPath);
        if (prefab == null)
            return JsonConvert.SerializeObject(new { passed = false, error = $"Prefab not found: '{normPath}'" }, Formatting.Indented);

        bool isUrp = IsUrpActive();
        string projectRoot = Directory.GetParent(Application.dataPath).FullName;
        string outDirFull = Path.IsPathRooted(outDirRel) ? outDirRel : Path.Combine(projectRoot, outDirRel);
        Directory.CreateDirectory(outDirFull);

        const int width = 1280;
        const int height = 720;
        const float aspect = 16f / 9f;
        const int layer = 31;
        Vector3 stageOrigin = new Vector3(0f, -4000f, 0f);

        var stage = new GameObject("__TmpStudyStage__") { hideFlags = HideFlags.HideAndDontSave };
        var baselineMat = CreateSolidUnlitMat(new Color(0.502f, 0.502f, 0.502f, 1f), isUrp);
        var humanMat = CreateSolidLitMat(new Color(0.32f, 0.34f, 0.38f, 1f), isUrp);
        var rt = new RenderTexture(width, height, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
        var tex = new Texture2D(width, height, TextureFormat.RGB24, false);
        var prevActive = RenderTexture.active;

        var savedShots = new Dictionary<string, string>();
        var plinthCoords = new Dictionary<string, string>();

        try
        {
            var inst = UnityEngine.Object.Instantiate(prefab, stageOrigin, Quaternion.identity, stage.transform);
            inst.hideFlags = HideFlags.HideAndDontSave;
            SetLayerRecursive(inst, layer);

            // Lock LOD0 during Study alignment captures so wide/low assets never silently drop to LOD1!
            var studyLodGroups = inst.GetComponentsInChildren<LODGroup>(true);
            int maxStudyLodTiers = 0;
            foreach (var lg in studyLodGroups)
            {
                maxStudyLodTiers = Mathf.Max(maxStudyLodTiers, lg.GetLODs().Length);
                lg.ForceLOD(0);
            }

            Bounds wb = ComputeVisibleBounds(inst, stageOrigin);
            float aboveGroundH = Mathf.Max(0.5f, wb.max.y - stageOrigin.y);
            float maxHoriz = Mathf.Max(wb.size.x, wb.size.z, 1.0f);
            float camDist = Mathf.Max(maxHoriz, aboveGroundH) * 2.4f + 8f;

            // Camera-safe #808080 Unlit StudyOnly_Y0_GroundBaseline slab (strictly INSIDE camDist per L-REF-05!)
            float slabSpan = Mathf.Min(camDist * 1.45f, Mathf.Max(maxHoriz * 1.8f, 12f));
            var slab = GameObject.CreatePrimitive(PrimitiveType.Cube);
            slab.name = "StudyOnly_Y0_GroundBaseline";
            slab.hideFlags = HideFlags.HideAndDontSave;
            slab.transform.SetParent(stage.transform, false);
            UnityEngine.Object.DestroyImmediate(slab.GetComponent<Collider>());
            slab.transform.position = stageOrigin + new Vector3(0f, -0.40f, 0f);
            slab.transform.localScale = new Vector3(slabSpan, 0.80f, slabSpan);
            slab.GetComponent<Renderer>().sharedMaterial = baselineMat;
            SetLayerRecursive(slab, layer);

            // 1.70 m Human Reference Silhouette Post beside the Front right edge (+X)
            float humanX = (wb.max.x - stageOrigin.x) + Mathf.Max(0.95f, maxHoriz * 0.14f);
            var human = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            human.name = "PF_Ref_Human170";
            human.hideFlags = HideFlags.HideAndDontSave;
            human.transform.SetParent(stage.transform, false);
            UnityEngine.Object.DestroyImmediate(human.GetComponent<Collider>());
            human.transform.position = stageOrigin + new Vector3(humanX, 0.85f, 0f);
            human.transform.localScale = new Vector3(0.44f, 0.85f, 0.44f);
            human.GetComponent<Renderer>().sharedMaterial = humanMat;
            SetLayerRecursive(human, layer);

            // Neutral studio lighting (main + soft rim fill)
            var sunGo = new GameObject("StudyKeyLight") { hideFlags = HideFlags.HideAndDontSave };
            sunGo.transform.SetParent(stage.transform, false);
            sunGo.transform.rotation = Quaternion.Euler(42f, -35f, 0f);
            var sun = sunGo.AddComponent<Light>();
            sun.type = LightType.Directional;
            sun.intensity = isUrp ? 1.35f : 1.15f;
            sun.cullingMask = 1 << layer;

            var fillGo = new GameObject("StudyFillLight") { hideFlags = HideFlags.HideAndDontSave };
            fillGo.transform.SetParent(stage.transform, false);
            fillGo.transform.rotation = Quaternion.Euler(22f, 145f, 0f);
            var fill = fillGo.AddComponent<Light>();
            fill.type = LightType.Directional;
            fill.intensity = 0.48f;
            fill.color = new Color(0.88f, 0.93f, 1.0f);
            fill.cullingMask = 1 << layer;

            var camGo = new GameObject("StudyCamera") { hideFlags = HideFlags.HideAndDontSave };
            camGo.transform.SetParent(stage.transform, false);
            var cam = camGo.AddComponent<Camera>();
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = new Color(0.502f, 0.502f, 0.502f, 1f);
            cam.cullingMask = 1 << layer;
            cam.aspect = aspect;
            cam.nearClipPlane = 0.05f;
            cam.farClipPlane = camDist * 4f + 40f;
            cam.targetTexture = rt;

            // Compute tight Plinth band bounds (Y in [0 .. 0.14*H]) for mathematically exact --ren-plinth coords!
            Bounds plinthB = ComputePlinthBandBounds(inst, stageOrigin, aboveGroundH);
            Vector3 centerAbove = new Vector3(wb.center.x, stageOrigin.y + aboveGroundH * 0.50f, wb.center.z);

            void RenderShot(string name, Vector3 dirFromCenter, bool ortho, float extraPad, bool hideSlab, bool hideHuman, bool recordPlinth)
            {
                slab.SetActive(!hideSlab);
                human.SetActive(!hideHuman);
                cam.orthographic = ortho;

                Vector3 lookTarget = centerAbove;
                if (!hideHuman && name == "Front")
                {
                    float minX = wb.min.x;
                    float maxX = stageOrigin.x + humanX + 0.35f;
                    lookTarget.x = (minX + maxX) * 0.5f;
                }

                Vector3 dir = dirFromCenter.normalized;
                camGo.transform.position = lookTarget + dir * camDist;
                camGo.transform.LookAt(lookTarget, Mathf.Abs(dir.y) > 0.98f ? Vector3.forward : Vector3.up);

                if (ortho)
                {
                    float spanW = name == "Front" && !hideHuman
                        ? ((stageOrigin.x + humanX + 0.35f) - wb.min.x)
                        : (name == "TopDown" ? wb.size.x : maxHoriz);
                    float spanH = name == "TopDown" ? wb.size.z : aboveGroundH;
                    float orthoH = Mathf.Max(spanH * 0.5f, (spanW * 0.5f) / aspect) * extraPad;
                    cam.orthographicSize = Mathf.Max(0.75f, orthoH);
                }
                else
                {
                    cam.fieldOfView = 34f;
                    float rad = wb.extents.magnitude;
                    float pDist = (rad / Mathf.Sin(cam.fieldOfView * 0.5f * Mathf.Deg2Rad)) * extraPad;
                    camGo.transform.position = lookTarget + dir * pDist;
                    camGo.transform.LookAt(lookTarget, Vector3.up);
                }

                cam.Render();
                RenderTexture.active = rt;
                tex.ReadPixels(new Rect(0, 0, width, height), 0, 0);
                tex.Apply();

                string filePath = Path.Combine(outDirFull, $"study-{name}.png");
                File.WriteAllBytes(filePath, tex.EncodeToPNG());
                savedShots[name] = Path.Combine(outDirRel, $"study-{name}.png").Replace("\\", "/");

                if (recordPlinth)
                {
                    Vector3[] pts =
                    {
                        new Vector3(plinthB.min.x, stageOrigin.y, plinthB.min.z),
                        new Vector3(plinthB.max.x, stageOrigin.y, plinthB.min.z),
                        new Vector3(plinthB.min.x, stageOrigin.y, plinthB.max.z),
                        new Vector3(plinthB.max.x, stageOrigin.y, plinthB.max.z)
                    };
                    float vx0 = 1f, vx1 = 0f, vyBase = 0f;
                    foreach (var p in pts)
                    {
                        Vector3 vp = cam.WorldToViewportPoint(p);
                        if (vp.x < vx0) vx0 = vp.x;
                        if (vp.x > vx1) vx1 = vp.x;
                        // Image Y is top-down (1 - vp.y) for overlay_compare.py!
                        float imgY = 1f - vp.y;
                        if (imgY > vyBase) vyBase = imgY;
                    }
                    plinthCoords[name] = $"{vx0:F4},{vx1:F4},{vyBase:F4}";
                }
            }

            RenderShot("Front", Vector3.back, true, 1.24f, false, false, true);
            RenderShot("Side", Vector3.right, true, 1.24f, false, true, true);
            RenderShot("Rear", Vector3.forward, true, 1.24f, false, true, true);
            RenderShot("TopDown", Vector3.up, true, 1.24f, false, true, false);
            RenderShot("Iso", Quaternion.Euler(26f, -38f, 0f) * Vector3.back, false, 1.12f, false, false, false);
            // Mandatory Low Underside check (L-MESH-11): hides ground slab so undersides/skirts prove 0 inverted faces!
            RenderShot("Low", Quaternion.Euler(-18f, -35f, 0f) * Vector3.back, false, 1.15f, true, true, false);

            // Auto-emit side-by-side LOD0 | LOD1 | [LOD2] visual strip when multi-tier LODs exist!
            if (maxStudyLodTiers >= 2)
            {
                int tiers = Mathf.Min(3, maxStudyLodTiers);
                int tileW = 480, tileH = 360;
                var lodRt = new RenderTexture(tileW, tileH, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
                var lodTile = new Texture2D(tileW, tileH, TextureFormat.RGB24, false);
                var strip = new Texture2D(tileW * tiers, tileH, TextureFormat.RGB24, false);
                try
                {
                    slab.SetActive(true);
                    human.SetActive(false);
                    cam.orthographic = false;
                    cam.aspect = (float)tileW / tileH;
                    cam.fieldOfView = 34f;
                    cam.targetTexture = lodRt;
                    Vector3 isoDir = (Quaternion.Euler(26f, -38f, 0f) * Vector3.back).normalized;
                    float rad = wb.extents.magnitude;
                    float pDist = (rad / Mathf.Sin(cam.fieldOfView * 0.5f * Mathf.Deg2Rad)) * 1.12f;
                    camGo.transform.position = centerAbove + isoDir * pDist;
                    camGo.transform.LookAt(centerAbove, Vector3.up);

                    for (int t = 0; t < tiers; t++)
                    {
                        foreach (var lg in studyLodGroups) lg.ForceLOD(Mathf.Min(t, lg.GetLODs().Length - 1));
                        cam.Render();
                        RenderTexture.active = lodRt;
                        lodTile.ReadPixels(new Rect(0, 0, tileW, tileH), 0, 0);
                        lodTile.Apply();
                        strip.SetPixels(t * tileW, 0, tileW, tileH, lodTile.GetPixels());
                    }
                    strip.Apply();
                    File.WriteAllBytes(Path.Combine(outDirFull, "study-LODs.png"), strip.EncodeToPNG());
                    savedShots["LODs"] = Path.Combine(outDirRel, "study-LODs.png").Replace("\\", "/");
                }
                finally
                {
                    foreach (var lg in studyLodGroups) lg.ForceLOD(-1);
                    RenderTexture.active = prevActive;
                    cam.targetTexture = null;
                    cam.aspect = aspect;
                    lodRt.Release();
                    UnityEngine.Object.DestroyImmediate(lodRt);
                    UnityEngine.Object.DestroyImmediate(lodTile);
                    UnityEngine.Object.DestroyImmediate(strip);
                }
            }
        }
        finally
        {
            RenderTexture.active = prevActive;
            UnityEngine.Object.DestroyImmediate(stage);
            rt.Release();
            UnityEngine.Object.DestroyImmediate(rt);
            UnityEngine.Object.DestroyImmediate(tex);
            UnityEngine.Object.DestroyImmediate(baselineMat);
            UnityEngine.Object.DestroyImmediate(humanMat);
        }

        string savedSceneRel = "";
        if (saveStudyScene && !string.IsNullOrEmpty(studyScenePath))
        {
            savedSceneRel = SaveIsolatedStudyScene(prefab, studyScenePath.Replace("\\", "/"), isUrp);
        }

        return JsonConvert.SerializeObject(new
        {
            passed = true,
            prefab = normPath,
            resolution = $"{width}x{height}",
            detectedPipeline = isUrp ? "URP" : "BIRP",
            shots = savedShots,
            renPlinthForOverlayCompare = plinthCoords,
            savedStudyScene = savedSceneRel
        }, Formatting.Indented);
    }

    // =========================================================================
    // 4. GENERALIZED 4-ANGLE ORIENTATION TURNTABLE RENDERER (L-LAY-07)
    // =========================================================================
    public static string RenderTurntableJson(string pathsCsv, string outPngPath, int tileSize, float pitchDeg, float yawDeg)
    {
        var paths = (pathsCsv ?? "")
            .Split(new[] { ',', ';', '|' }, StringSplitOptions.RemoveEmptyEntries)
            .Select(s => s.Trim().Replace("\\", "/"))
            .Where(s => s.Length > 0)
            .ToArray();

        if (paths.Length == 0)
            return JsonConvert.SerializeObject(new { passed = false, error = "pathsCsv is empty." }, Formatting.Indented);

        bool isUrp = IsUrpActive();
        if (tileSize < 128) tileSize = 224;
        int cols = 4;
        int rows = paths.Length;
        int w = cols * tileSize;
        int h = rows * tileSize;

        var sheet = new Texture2D(w, h, TextureFormat.RGB24, false);
        sheet.SetPixels32(Enumerable.Repeat(new Color32(34, 38, 44, 255), w * h).ToArray());

        const int layer = 31;
        Vector3 origin = new Vector3(0f, -6000f, 0f);
        var stage = new GameObject("__TmpTurntable__") { hideFlags = HideFlags.HideAndDontSave };
        var camGo = new GameObject("__TmpTTCam__") { hideFlags = HideFlags.HideAndDontSave };
        camGo.transform.SetParent(stage.transform, false);
        var cam = camGo.AddComponent<Camera>();
        cam.clearFlags = CameraClearFlags.SolidColor;
        cam.backgroundColor = new Color(0.20f, 0.23f, 0.27f, 1f);
        cam.cullingMask = 1 << layer;
        cam.orthographic = true;
        cam.nearClipPlane = 0.05f;
        cam.farClipPlane = 400f;

        var sunGo = new GameObject("__TmpTTSun__") { hideFlags = HideFlags.HideAndDontSave };
        sunGo.transform.SetParent(stage.transform, false);
        sunGo.transform.rotation = Quaternion.Euler(46f, -38f, 0f);
        var sun = sunGo.AddComponent<Light>();
        sun.type = LightType.Directional;
        sun.intensity = isUrp ? 1.35f : 1.25f;
        sun.cullingMask = 1 << layer;

        var cyanMat = CreateSolidUnlitMat(new Color(0.08f, 0.92f, 0.96f, 1f), isUrp);
        var yelMat = CreateSolidUnlitMat(new Color(0.98f, 0.80f, 0.14f, 1f), isUrp);
        var barMinusZ = GameObject.CreatePrimitive(PrimitiveType.Cube);
        barMinusZ.hideFlags = HideFlags.HideAndDontSave;
        barMinusZ.transform.SetParent(stage.transform, false);
        UnityEngine.Object.DestroyImmediate(barMinusZ.GetComponent<Collider>());
        barMinusZ.GetComponent<Renderer>().sharedMaterial = cyanMat;
        SetLayerRecursive(barMinusZ, layer);

        var barPlusX = GameObject.CreatePrimitive(PrimitiveType.Cube);
        barPlusX.hideFlags = HideFlags.HideAndDontSave;
        barPlusX.transform.SetParent(stage.transform, false);
        UnityEngine.Object.DestroyImmediate(barPlusX.GetComponent<Collider>());
        barPlusX.GetComponent<Renderer>().sharedMaterial = yelMat;
        SetLayerRecursive(barPlusX, layer);

        Quaternion camRot = Quaternion.Euler(pitchDeg, yawDeg, 0f);
        var rt = new RenderTexture(tileSize, tileSize, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
        var tileTex = new Texture2D(tileSize, tileSize, TextureFormat.RGB24, false);
        var prevActive = RenderTexture.active;
        float[] yaws = { 0f, 90f, 180f, 270f };
        var manifest = new List<object>();

        try
        {
            cam.targetTexture = rt;
            for (int r = 0; r < rows; r++)
            {
                var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(paths[r]);
                if (prefab == null) continue;

                // Wrap identically to LevelAssemblyTools.InstantiateDirectGrounded (preserves Z-up localRotation)
                var slot = new GameObject("Slot") { hideFlags = HideFlags.HideAndDontSave };
                slot.transform.SetParent(stage.transform, false);
                var inst = UnityEngine.Object.Instantiate(prefab, slot.transform);
                inst.hideFlags = HideFlags.HideAndDontSave;
                inst.transform.localPosition = Vector3.zero;
                inst.transform.localRotation = prefab.transform.localRotation;
                inst.transform.localScale = prefab.transform.localScale;
                SetLayerRecursive(slot, layer);

                Bounds b0 = ComputeVisibleBounds(inst, Vector3.zero);
                inst.transform.localPosition = new Vector3(-b0.center.x, -b0.min.y, -b0.center.z);
                float maxDim = Mathf.Max(b0.size.x, b0.size.y, b0.size.z, 1.2f);
                float arrowLen = Mathf.Max(1.0f, maxDim * 0.45f);
                barMinusZ.transform.position = origin + new Vector3(0f, 0.06f, -(maxDim * 0.55f + arrowLen * 0.5f));
                barMinusZ.transform.localScale = new Vector3(arrowLen * 0.22f, 0.10f, arrowLen);
                barPlusX.transform.position = origin + new Vector3(maxDim * 0.55f + arrowLen * 0.5f, 0.06f, 0f);
                barPlusX.transform.localScale = new Vector3(arrowLen, 0.10f, arrowLen * 0.22f);

                for (int c = 0; c < 4; c++)
                {
                    slot.transform.position = origin;
                    slot.transform.rotation = Quaternion.Euler(0f, yaws[c], 0f);
                    Bounds wb = ComputeVisibleBounds(inst, origin);
                    Vector3 center = new Vector3(origin.x, origin.y + wb.size.y * 0.48f, origin.z);
                    cam.orthographicSize = Mathf.Max(wb.extents.magnitude * 1.18f, 1.4f);
                    camGo.transform.rotation = camRot;
                    camGo.transform.position = center - camRot * Vector3.forward * 80f;

                    cam.Render();
                    RenderTexture.active = rt;
                    tileTex.ReadPixels(new Rect(0, 0, tileSize, tileSize), 0, 0);
                    tileTex.Apply();
                    int dstY = (rows - 1 - r) * tileSize;
                    sheet.SetPixels(c * tileSize, dstY, tileSize, tileSize, tileTex.GetPixels());
                }

                manifest.Add(new { row = r, name = prefab.name, path = paths[r], size = $"{b0.size.x:F1}x{b0.size.z:F1}x{b0.size.y:F1}" });
                UnityEngine.Object.DestroyImmediate(slot);
            }

            sheet.Apply();
            string outFull = Path.IsPathRooted(outPngPath)
                ? outPngPath
                : Path.Combine(Directory.GetParent(Application.dataPath).FullName, outPngPath);
            Directory.CreateDirectory(Path.GetDirectoryName(outFull));
            File.WriteAllBytes(outFull, sheet.EncodeToPNG());
        }
        finally
        {
            RenderTexture.active = prevActive;
            cam.targetTexture = null;
            rt.Release();
            UnityEngine.Object.DestroyImmediate(rt);
            UnityEngine.Object.DestroyImmediate(tileTex);
            UnityEngine.Object.DestroyImmediate(sheet);
            UnityEngine.Object.DestroyImmediate(cyanMat);
            UnityEngine.Object.DestroyImmediate(yelMat);
            UnityEngine.Object.DestroyImmediate(stage);
        }

        return JsonConvert.SerializeObject(new
        {
            passed = true,
            outPng = outPngPath.Replace("\\", "/"),
            detectedPipeline = isUrp ? "URP" : "BIRP",
            cameraPitchYaw = new[] { pitchDeg, yawDeg },
            yaws = new[] { 0, 90, 180, 270 },
            rows = manifest
        }, Formatting.Indented);
    }

    // =========================================================================
    // SHARED HELPERS
    // =========================================================================
    private struct WorldTri { public string partId, partName; public Vector3 p0, p1, p2, n; public Bounds b; }

    private static void ProjectTriUV(WorldTri t, Vector3 u, Vector3 v, out float minU, out float maxU, out float minV, out float maxV)
    {
        float u0 = Vector3.Dot(t.p0, u), u1 = Vector3.Dot(t.p1, u), u2 = Vector3.Dot(t.p2, u);
        float v0 = Vector3.Dot(t.p0, v), v1 = Vector3.Dot(t.p1, v), v2 = Vector3.Dot(t.p2, v);
        minU = Mathf.Min(u0, Mathf.Min(u1, u2));
        maxU = Mathf.Max(u0, Mathf.Max(u1, u2));
        minV = Mathf.Min(v0, Mathf.Min(v1, v2));
        maxV = Mathf.Max(v0, Mathf.Max(v1, v2));
    }

    private static string SaveIsolatedStudyScene(GameObject prefab, string studyScenePath, bool isUrp)
    {
        var prevScene = EditorSceneManager.GetActiveScene().path;
        var scene = EditorSceneManager.NewScene(NewSceneSetup.DefaultGameObjects, NewSceneMode.Single);
        var inst = (GameObject)PrefabUtility.InstantiatePrefab(prefab);
        inst.transform.position = Vector3.zero;
        inst.transform.rotation = Quaternion.identity;

        Bounds wb = ComputeVisibleBounds(inst, Vector3.zero);
        float maxHoriz = Mathf.Max(wb.size.x, wb.size.z, 1.0f);

        var slab = GameObject.CreatePrimitive(PrimitiveType.Cube);
        slab.name = "StudyOnly_Y0_GroundBaseline";
        UnityEngine.Object.DestroyImmediate(slab.GetComponent<Collider>());
        slab.transform.position = new Vector3(0f, -0.40f, 0f);
        slab.transform.localScale = new Vector3(Mathf.Max(maxHoriz * 1.8f, 12f), 0.80f, Mathf.Max(maxHoriz * 1.8f, 12f));

        var human = GameObject.CreatePrimitive(PrimitiveType.Capsule);
        human.name = "PF_Ref_Human170";
        UnityEngine.Object.DestroyImmediate(human.GetComponent<Collider>());
        human.transform.position = new Vector3(wb.max.x + Mathf.Max(0.95f, maxHoriz * 0.14f), 0.85f, 0f);
        human.transform.localScale = new Vector3(0.44f, 0.85f, 0.44f);

        var mainCam = Camera.main;
        if (mainCam != null)
        {
            mainCam.clearFlags = CameraClearFlags.SolidColor;
            mainCam.backgroundColor = new Color(0.502f, 0.502f, 0.502f, 1f);
        }

        string dir = Path.GetDirectoryName(studyScenePath);
        if (!string.IsNullOrEmpty(dir))
            Directory.CreateDirectory(Path.Combine(Directory.GetParent(Application.dataPath).FullName, dir));
        EditorSceneManager.SaveScene(scene, studyScenePath);

        if (!string.IsNullOrEmpty(prevScene) && File.Exists(Path.Combine(Directory.GetParent(Application.dataPath).FullName, prevScene)))
            EditorSceneManager.OpenScene(prevScene, OpenSceneMode.Single);

        return studyScenePath;
    }

    private static Bounds ComputeVisibleBounds(GameObject go, Vector3 fallbackCenter)
    {
        Bounds b = new Bounds(fallbackCenter, Vector3.one);
        bool init = false;
        foreach (var r in go.GetComponentsInChildren<Renderer>(true))
        {
            if (!r.enabled || !r.gameObject.activeInHierarchy) continue;
            if (!init) { b = r.bounds; init = true; } else b.Encapsulate(r.bounds);
        }
        return b;
    }

    private static Bounds ComputePlinthBandBounds(GameObject go, Vector3 stageOrigin, float aboveGroundH)
    {
        float yCap = stageOrigin.y + Mathf.Clamp(aboveGroundH * 0.14f, 0.15f, 1.4f);
        Bounds b = new Bounds();
        bool init = false;
        foreach (var r in go.GetComponentsInChildren<Renderer>(true))
        {
            if (!r.enabled || !r.gameObject.activeInHierarchy) continue;
            var mf = r.GetComponent<MeshFilter>();
            if (mf != null && mf.sharedMesh != null && mf.sharedMesh.isReadable)
            {
                var l2w = r.transform.localToWorldMatrix;
                foreach (var v in mf.sharedMesh.vertices)
                {
                    Vector3 wp = l2w.MultiplyPoint3x4(v);
                    if (wp.y >= stageOrigin.y - 0.05f && wp.y <= yCap)
                    {
                        if (!init) { b = new Bounds(wp, Vector3.zero); init = true; } else b.Encapsulate(wp);
                    }
                }
            }
        }
        return init ? b : ComputeVisibleBounds(go, stageOrigin);
    }

    private static int CountTriangles(Mesh mesh)
    {
        int total = 0;
        for (int s = 0; s < mesh.subMeshCount; s++) total += (int)(mesh.GetIndexCount(s) / 3);
        return total;
    }

    private static int CountRendererMeshTriangles(Renderer r)
    {
        if (r == null) return 0;
        Mesh m = null;
        if (r is MeshRenderer)
        {
            var mf = r.GetComponent<MeshFilter>();
            if (mf != null) m = mf.sharedMesh;
        }
        else if (r is SkinnedMeshRenderer smr) m = smr.sharedMesh;
        return m != null ? CountTriangles(m) : 0;
    }

    private static bool IsUrpActive()
    {
        var rp = QualitySettings.renderPipeline != null
            ? QualitySettings.renderPipeline
            : GraphicsSettings.defaultRenderPipeline;
        return rp != null && rp.GetType().Name.IndexOf("Universal", StringComparison.OrdinalIgnoreCase) >= 0;
    }

    private static Material CreateSolidUnlitMat(Color color, bool isUrp)
    {
        Shader sh = isUrp
            ? (Shader.Find("Universal Render Pipeline/Unlit") ?? Shader.Find("Unlit/Color"))
            : Shader.Find("Unlit/Color");
        var mat = new Material(sh) { hideFlags = HideFlags.HideAndDontSave };
        if (mat.HasProperty("_BaseColor")) mat.SetColor("_BaseColor", color);
        if (mat.HasProperty("_Color")) mat.SetColor("_Color", color);
        return mat;
    }

    private static Material CreateSolidLitMat(Color color, bool isUrp)
    {
        Shader sh = isUrp
            ? (Shader.Find("Universal Render Pipeline/Lit") ?? Shader.Find("Standard"))
            : Shader.Find("Standard");
        var mat = new Material(sh) { hideFlags = HideFlags.HideAndDontSave };
        if (mat.HasProperty("_BaseColor")) mat.SetColor("_BaseColor", color);
        if (mat.HasProperty("_Color")) mat.SetColor("_Color", color);
        return mat;
    }

    // =========================================================================
    // 5. SHARED DATA-DRIVEN 3-LOD PREFAB PACKAGER (ZERO PER-MAP C# BOILERPLATE)
    // =========================================================================
    [Serializable]
    private class WirePrefabsSpec
    {
        public float orthoSize = 0f;
        public List<WirePrefabEntry> entries = new List<WirePrefabEntry>();
    }

    [Serializable]
    private class WirePrefabEntry
    {
        public string fbxPath;
        public string prefabPath;
        public string defaultMaterialPath;
        public Dictionary<string, string> submeshMaterials;
        public float lod0Height = 0.24f;
        public float lod1Height = 0.08f;
        public float lod2Height = 0.01f;
        public bool lod2DisableShadows = false;
        public bool setStaticFlags = true;
        public List<WireBoxCollider> boxColliders;
    }

    [Serializable]
    private class WireBoxCollider
    {
        public float[] center;
        public float[] size;
    }

    public static string WireMultiLodPrefabsJson(string specJson)
    {
        var spec = JsonConvert.DeserializeObject<WirePrefabsSpec>(specJson ?? "{}");
        if (spec == null || spec.entries == null || spec.entries.Count == 0)
            return JsonConvert.SerializeObject(new { passed = false, error = "entries[] is required." }, Formatting.Indented);

        var results = new List<object>();
        var errors = new List<string>();

        foreach (var e in spec.entries)
        {
            string fbxPath = (e.fbxPath ?? "").Replace("\\", "/").Trim();
            string pfPath = (e.prefabPath ?? "").Replace("\\", "/").Trim();
            // Always lock Blender FBX normals to Import + MikkTSpace tangents so baked tangent-space normal maps match Cycles 1:1
            var fbxImp = AssetImporter.GetAtPath(fbxPath) as ModelImporter;
            if (fbxImp != null && (fbxImp.importNormals != ModelImporterNormals.Import || fbxImp.importTangents != ModelImporterTangents.CalculateMikk))
            {
                fbxImp.importNormals = ModelImporterNormals.Import;
                fbxImp.importTangents = ModelImporterTangents.CalculateMikk;
                fbxImp.SaveAndReimport();
            }
            var src = AssetDatabase.LoadAssetAtPath<GameObject>(fbxPath);
            if (src == null)
            {
                errors.Add($"FBX not found: {fbxPath}");
                continue;
            }

            string pfDir = Path.GetDirectoryName(pfPath)?.Replace("\\", "/") ?? "";
            if (!string.IsNullOrEmpty(pfDir)) EnsureAssetFolder(pfDir);

            Material defMat = !string.IsNullOrEmpty(e.defaultMaterialPath)
                ? AssetDatabase.LoadAssetAtPath<Material>(e.defaultMaterialPath.Replace("\\", "/"))
                : null;
            var subMatCache = new Dictionary<string, Material>(StringComparer.OrdinalIgnoreCase);
            if (e.submeshMaterials != null)
            {
                foreach (var kv in e.submeshMaterials)
                {
                    var m = AssetDatabase.LoadAssetAtPath<Material>((kv.Value ?? "").Replace("\\", "/"));
                    if (m != null) subMatCache[kv.Key] = m;
                }
            }

            var root = new GameObject(Path.GetFileNameWithoutExtension(pfPath));
            try
            {
                var inst = (GameObject)PrefabUtility.InstantiatePrefab(src, root.transform);
                inst.transform.localPosition = Vector3.zero;
                inst.transform.localRotation = Quaternion.identity;
                inst.transform.localScale = Vector3.one;

                foreach (var oldLg in inst.GetComponentsInChildren<LODGroup>(true))
                    UnityEngine.Object.DestroyImmediate(oldLg);

                var l0 = new List<Renderer>();
                var l1 = new List<Renderer>();
                var l2 = new List<Renderer>();
                int t0 = 0, t1 = 0, t2 = 0;

                foreach (var mr in inst.GetComponentsInChildren<MeshRenderer>(true))
                {
                    Material chosen = defMat;
                    foreach (var kv in subMatCache)
                    {
                        if (mr.name.IndexOf(kv.Key, StringComparison.OrdinalIgnoreCase) >= 0)
                        {
                            chosen = kv.Value;
                            break;
                        }
                    }
                    if (chosen != null)
                    {
                        chosen.enableInstancing = true;
                        var mats = new Material[Mathf.Max(1, mr.sharedMaterials.Length)];
                        for (int mi = 0; mi < mats.Length; mi++) mats[mi] = chosen;
                        mr.sharedMaterials = mats;
                    }

                    string up = mr.name.ToUpperInvariant();
                    int tris = CountRendererMeshTriangles(mr);
                    if (up.EndsWith("_LOD2"))
                    {
                        if (e.lod2DisableShadows) mr.shadowCastingMode = ShadowCastingMode.Off;
                        l2.Add(mr);
                        t2 += tris;
                    }
                    else if (up.EndsWith("_LOD1"))
                    {
                        l1.Add(mr);
                        t1 += tris;
                    }
                    else
                    {
                        l0.Add(mr);
                        t0 += tris;
                    }
                }

                if (l0.Count == 0)
                {
                    errors.Add($"FBX '{fbxPath}' contains ZERO _LOD0 renderers (found LOD1={l1.Count}, LOD2={l2.Count})!");
                    continue;
                }

                var lg = root.AddComponent<LODGroup>();
                float h0 = e.lod0Height > 0f ? e.lod0Height : 0.24f;
                float h1 = e.lod1Height > 0f ? e.lod1Height : 0.08f;
                float h2 = e.lod2Height > 0f ? e.lod2Height : 0.01f;

                // Auto-clamp thresholds for wide Isometric Orthographic cameras so props do not drop to LOD2 in overview!
                if (spec.orthoSize > 0.1f)
                {
                    Bounds b0 = ComputeVisibleBounds(inst, Vector3.zero);
                    float maxDim = Mathf.Max(b0.size.x, b0.size.y, b0.size.z, 0.5f);
                    float scrH = maxDim / (2f * spec.orthoSize);
                    if (l2.Count > 0 && h1 >= scrH * 0.92f)
                    {
                        h0 = Mathf.Clamp(scrH * 0.72f, 0.015f, h0);
                        h1 = Mathf.Clamp(scrH * 0.34f, 0.008f, Mathf.Min(h1, h0 * 0.65f));
                        h2 = Mathf.Clamp(Mathf.Min(h2, h1 * 0.40f), 0.002f, 0.015f);
                    }
                }

                var lodList = new List<LOD> { new LOD(h0, l0.ToArray()) };
                if (l1.Count > 0) lodList.Add(new LOD(h1, l1.ToArray()));
                if (l2.Count > 0) lodList.Add(new LOD(h2, l2.ToArray()));
                if (lodList.Count == 1) lodList[0] = new LOD(Mathf.Min(h2, 0.02f), l0.ToArray());
                lg.SetLODs(lodList.ToArray());
                lg.RecalculateBounds();

                if (e.boxColliders != null)
                {
                    foreach (var bcSpec in e.boxColliders)
                    {
                        if (bcSpec?.size == null || bcSpec.size.Length < 3) continue;
                        var bc = root.AddComponent<BoxCollider>();
                        bc.size = new Vector3(bcSpec.size[0], bcSpec.size[1], bcSpec.size[2]);
                        if (bcSpec.center != null && bcSpec.center.Length >= 3)
                            bc.center = new Vector3(bcSpec.center[0], bcSpec.center[1], bcSpec.center[2]);
                    }
                }

                if (e.setStaticFlags)
                {
                    StaticEditorFlags flags = StaticEditorFlags.BatchingStatic | StaticEditorFlags.ReflectionProbeStatic | StaticEditorFlags.ContributeGI;
                    foreach (Transform t in root.GetComponentsInChildren<Transform>(true))
                        GameObjectUtility.SetStaticEditorFlags(t.gameObject, flags);
                }

                PrefabUtility.SaveAsPrefabAsset(root, pfPath);
                results.Add(new
                {
                    prefab = pfPath,
                    fbx = fbxPath,
                    lodTiers = lodList.Count,
                    thresholds = lodList.Select(x => Math.Round(x.screenRelativeTransitionHeight, 4)).ToArray(),
                    triangles = new[] { t0, t1, t2 },
                });
            }
            finally
            {
                UnityEngine.Object.DestroyImmediate(root);
            }
        }

        AssetDatabase.SaveAssets();
        return JsonConvert.SerializeObject(new
        {
            passed = errors.Count == 0,
            wiredCount = results.Count,
            errors,
            prefabs = results,
        }, Formatting.Indented);
    }

    // =========================================================================
    // 6. KIT v6.0 REAL-UNITY STUDY CAPTURE HOOK (FOR UNITY-RENDER BLIND QA)
    // =========================================================================
    // Invoked automatically by orchestrator/runner.py right after Blender/Image-to-3D exports.
    // Uses the active map scene's real Sun Directional Light + URP ACES Post-Processing + MSAA
    // so Blind QA ALWAYS grades real Unity renders (NEVER Blender Cycles!).
    [Serializable]
    private class UnityStudyHookSpec
    {
        public string prefabPath;
        public string fbxPath;
        public string outDir;
        public string mapScenePath;
        public string defaultMaterialPath;
        public Dictionary<string, string> submeshMaterials;
        public float orthoSize;
        public float humanHeightMeters = 1.70f;
    }

    public static string ImportAndCaptureUnityStudyJson(string specJsonOrFilePath)
    {
        if (string.IsNullOrWhiteSpace(specJsonOrFilePath))
            return JsonConvert.SerializeObject(new { passed = false, error = "Empty specJson or file path." }, Formatting.Indented);

        string projectRoot = Directory.GetParent(Application.dataPath).FullName;
        string trimmed = specJsonOrFilePath.Trim();
        string rawJson = trimmed;
        if (!trimmed.StartsWith("{"))
        {
            string fullSpecPath = Path.IsPathRooted(trimmed) ? trimmed : Path.Combine(projectRoot, trimmed);
            if (!File.Exists(fullSpecPath))
                return JsonConvert.SerializeObject(new { passed = false, error = $"Spec file not found: {fullSpecPath}" }, Formatting.Indented);
            rawJson = File.ReadAllText(fullSpecPath);
        }

        var spec = JsonConvert.DeserializeObject<UnityStudyHookSpec>(rawJson);
        if (spec == null || string.IsNullOrEmpty(spec.prefabPath))
            return JsonConvert.SerializeObject(new { passed = false, error = "spec requires prefabPath and outDir." }, Formatting.Indented);
        if (!string.IsNullOrEmpty(spec.mapScenePath))
        {
            string normScene = spec.mapScenePath.Replace("\\", "/");
            if (File.Exists(Path.Combine(projectRoot, normScene)) &&
                UnityEngine.SceneManagement.SceneManager.GetActiveScene().path != normScene)
            {
                EditorSceneManager.OpenScene(normScene, OpenSceneMode.Single);
            }
        }

        // Step 1: If fbxPath provided (or prefab missing), auto-import FBX (Normals=Import) & wire LOD prefab
        if (!string.IsNullOrEmpty(spec.fbxPath))
        {
            string normFbx = spec.fbxPath.Replace("\\", "/");
            var fbxImp = AssetImporter.GetAtPath(normFbx) as ModelImporter;
            if (fbxImp != null)
            {
                bool dirty = false;
                if (fbxImp.importNormals != ModelImporterNormals.Import) { fbxImp.importNormals = ModelImporterNormals.Import; dirty = true; }
                if (fbxImp.importTangents != ModelImporterTangents.CalculateMikk) { fbxImp.importTangents = ModelImporterTangents.CalculateMikk; dirty = true; }
                if (dirty) fbxImp.SaveAndReimport();
            }
            if (!File.Exists(Path.Combine(projectRoot, spec.prefabPath)) || !string.IsNullOrEmpty(spec.defaultMaterialPath) || (spec.submeshMaterials != null && spec.submeshMaterials.Count > 0))
            {
                string wirePayload = JsonConvert.SerializeObject(new
                {
                    orthoSize = spec.orthoSize,
                    entries = new[]
                    {
                        new
                        {
                            fbxPath = normFbx,
                            prefabPath = spec.prefabPath.Replace("\\", "/"),
                            defaultMaterialPath = spec.defaultMaterialPath,
                            submeshMaterials = spec.submeshMaterials,
                            setStaticFlags = false
                        }
                    }
                });
                WireMultiLodPrefabsJson(wirePayload);
            }
        }

        // Step 2: Run deterministic 0-token prefab geometry & importer audit
        string auditJson = AuditPrefabGeometryJson(spec.prefabPath);
        string outDirRel = string.IsNullOrEmpty(spec.outDir) ? "artifacts/qa-runs/unity-study" : spec.outDir.Replace("\\", "/");
        string outDirFull = Path.IsPathRooted(outDirRel) ? outDirRel : Path.Combine(projectRoot, outDirRel);
        Directory.CreateDirectory(outDirFull);
        File.WriteAllText(Path.Combine(outDirFull, "asset-audit.json"), auditJson);

        var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(spec.prefabPath.Replace("\\", "/"));
        if (prefab == null)
            return JsonConvert.SerializeObject(new { passed = false, error = $"Prefab not found after import: {spec.prefabPath}" }, Formatting.Indented);

        bool isUrp = IsUrpActive();
        const int layer = 31;
        Vector3 stageOrigin = new Vector3(0f, -4500f, 0f);

        // Mirror active map scene's real Directional Sun (so Unity Study matches real scene lighting 1:1!)
        Light sceneSun = RenderSettings.sun;
        if (sceneSun == null)
        {
            foreach (var l in UnityEngine.Object.FindObjectsByType<Light>())
            {
                if (l.type == LightType.Directional && l.gameObject.activeInHierarchy) { sceneSun = l; break; }
            }
        }

        var stage = new GameObject("__TmpV6UnityStudyStage__") { hideFlags = HideFlags.HideAndDontSave };
        var groundMat = CreateSolidLitMat(new Color(0.56f, 0.57f, 0.54f, 1f), isUrp);
        var humanMat = CreateSolidLitMat(new Color(0.28f, 0.34f, 0.42f, 1f), isUrp);

        try
        {
            var inst = UnityEngine.Object.Instantiate(prefab, stageOrigin, Quaternion.identity, stage.transform);
            inst.hideFlags = HideFlags.HideAndDontSave;
            SetLayerRecursive(inst, layer);

            var studyLodGroups = inst.GetComponentsInChildren<LODGroup>(true);
            int maxTiers = 0;
            foreach (var lg in studyLodGroups)
            {
                maxTiers = Mathf.Max(maxTiers, lg.GetLODs().Length);
                lg.ForceLOD(0);
            }

            Bounds wb = ComputeVisibleBounds(inst, stageOrigin);
            float aboveGroundH = Mathf.Max(0.5f, wb.max.y - stageOrigin.y);
            float maxHoriz = Mathf.Max(wb.size.x, wb.size.z, 1.0f);
            float camDist = Mathf.Max(maxHoriz, aboveGroundH) * 2.4f + 8f;

            // Lit matte neutral ground slab (receives real Cascade-0 shadows from the asset!)
            float slabSpan = Mathf.Min(camDist * 1.4f, Mathf.Max(maxHoriz * 2.2f, 14f));
            var slab = GameObject.CreatePrimitive(PrimitiveType.Cube);
            slab.name = "UnityStudy_GroundSlab";
            slab.hideFlags = HideFlags.HideAndDontSave;
            slab.transform.SetParent(stage.transform, false);
            UnityEngine.Object.DestroyImmediate(slab.GetComponent<Collider>());
            slab.transform.position = stageOrigin + new Vector3(0f, -0.40f, 0f);
            slab.transform.localScale = new Vector3(slabSpan, 0.80f, slabSpan);
            slab.GetComponent<Renderer>().sharedMaterial = groundMat;
            SetLayerRecursive(slab, layer);

            // 1.70 m Human Reference Silhouette Post beside the asset
            float hRef = spec.humanHeightMeters > 0.5f ? spec.humanHeightMeters : 1.70f;
            float humanX = (wb.max.x - stageOrigin.x) + Mathf.Max(0.95f, maxHoriz * 0.14f);
            var human = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            human.name = "PF_Ref_Human170";
            human.hideFlags = HideFlags.HideAndDontSave;
            human.transform.SetParent(stage.transform, false);
            UnityEngine.Object.DestroyImmediate(human.GetComponent<Collider>());
            human.transform.position = stageOrigin + new Vector3(humanX, hRef * 0.5f, 0f);
            human.transform.localScale = new Vector3(0.44f, hRef * 0.5f, 0.44f);
            human.GetComponent<Renderer>().sharedMaterial = humanMat;
            SetLayerRecursive(human, layer);

            // Copy real map scene Sun onto layer 31 + gentle sky-bounce fill matching map ambient
            // (so shadowed back faces remain readable like in-game instead of silhouette-dark!)
            var sunGo = new GameObject("UnityStudySun") { hideFlags = HideFlags.HideAndDontSave };
            sunGo.transform.SetParent(stage.transform, false);
            Quaternion baseSunRot = sceneSun != null ? sceneSun.transform.rotation : Quaternion.Euler(44f, -38f, 0f);
            sunGo.transform.rotation = baseSunRot;
            var sun = sunGo.AddComponent<Light>();
            sun.type = LightType.Directional;
            sun.color = sceneSun != null ? sceneSun.color : new Color(1.0f, 0.96f, 0.88f, 1f);
            sun.intensity = sceneSun != null ? sceneSun.intensity : (isUrp ? 1.65f : 1.25f);
            sun.shadows = LightShadows.Soft;
            sun.shadowStrength = sceneSun != null ? sceneSun.shadowStrength : 0.68f;
            sun.cullingMask = 1 << layer;

            var fillGo = new GameObject("UnityStudySkyFill") { hideFlags = HideFlags.HideAndDontSave };
            fillGo.transform.SetParent(stage.transform, false);
            fillGo.transform.rotation = Quaternion.Euler(28f, baseSunRot.eulerAngles.y + 180f, 0f);
            var fill = fillGo.AddComponent<Light>();
            fill.type = LightType.Directional;
            fill.color = RenderSettings.ambientSkyColor.maxColorComponent > 0.1f
                ? RenderSettings.ambientSkyColor
                : new Color(0.62f, 0.72f, 0.82f, 1f);
            fill.intensity = 0.55f;
            fill.shadows = LightShadows.None;
            fill.cullingMask = 1 << layer;

            var camGo = new GameObject("UnityStudyCamera") { hideFlags = HideFlags.HideAndDontSave };
            camGo.transform.SetParent(stage.transform, false);
            var cam = camGo.AddComponent<Camera>();
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = new Color(0.55f, 0.61f, 0.66f, 1f);
            cam.cullingMask = 1 << layer;
            cam.allowHDR = true;
            cam.nearClipPlane = 0.05f;
            cam.farClipPlane = camDist * 4f + 60f;

            // Enable URP Post-Processing (ACES Volume) + FXAA via reflection so BIRP compiles identically
            if (isUrp)
            {
                foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
                {
                    var uacdType = asm.GetType("UnityEngine.Rendering.Universal.UniversalAdditionalCameraData", false);
                    if (uacdType == null) continue;
                    var uacd = camGo.AddComponent(uacdType);
                    var ppProp = uacdType.GetProperty("renderPostProcessing");
                    if (ppProp != null) ppProp.SetValue(uacd, true);
                    var aaProp = uacdType.GetProperty("antialiasing");
                    if (aaProp != null && aaProp.PropertyType.IsEnum)
                        aaProp.SetValue(uacd, Enum.ToObject(aaProp.PropertyType, 1)); // FXAA
                    break;
                }
            }

            Vector3 centerAbove = new Vector3(wb.center.x, stageOrigin.y + aboveGroundH * 0.50f, wb.center.z);
            var prevActive = RenderTexture.active;

            // Capture A: Full-Res 1280x720 Unity Hero 3/4 Perspective Shot (+Z/+X elevated front-lit beside 1.70m human ref!)
            string heroPath = Path.Combine(outDirFull, "unity-hero-3q.png");
            Vector3 heroDir = new Vector3(0.56f, 0.40f, 0.72f).normalized;
            sunGo.transform.rotation = Quaternion.Euler(42f, 200f, 0f);
            fillGo.transform.rotation = Quaternion.Euler(26f, 20f, 0f);
            RenderStudyViewToFile(cam, camGo, centerAbove, wb, aboveGroundH, maxHoriz, stageOrigin, humanX,
                heroDir, false, 1.14f, 1280, 720, heroPath);

            // Capture B: Sharp 1920x1080 2x2 Unity Turnaround Sheet (Front +Z / Right +X / Rear -Z / Left -X, key light tracks 35 deg off each view!)
            string turnaroundPath = Path.Combine(outDirFull, "unity-turnaround.png");
            var turnSheet = new Texture2D(1920, 1080, TextureFormat.RGB24, false);
            var tileDirs = new[]
            {
                (dir: Vector3.forward, showHuman: true, ox: 0, oy: 540, sunYaw: 212f),  // Top-Left: Front (+Z, +human ref)
                (dir: Vector3.right,   showHuman: false, ox: 960, oy: 540, sunYaw: 302f),// Top-Right: Right (+X)
                (dir: Vector3.back,    showHuman: false, ox: 0, oy: 0, sunYaw: 32f),     // Bottom-Left: Rear (-Z)
                (dir: Vector3.left,    showHuman: false, ox: 960, oy: 0, sunYaw: 122f),  // Bottom-Right: Left (-X)
            };
            try
            {
                foreach (var td in tileDirs)
                {
                    human.SetActive(td.showHuman);
                    sunGo.transform.rotation = Quaternion.Euler(40f, td.sunYaw, 0f);
                    fillGo.transform.rotation = Quaternion.Euler(24f, td.sunYaw + 180f, 0f);
                    var tile = RenderStudyViewToTex(cam, camGo, centerAbove, wb, aboveGroundH, maxHoriz, stageOrigin, humanX,
                        td.dir, true, 1.22f, 960, 540);
                    try
                    {
                        turnSheet.SetPixels(td.ox, td.oy, 960, 540, tile.GetPixels());
                    }
                    finally { UnityEngine.Object.DestroyImmediate(tile); }
                }
                turnSheet.Apply(false, false);
                File.WriteAllBytes(turnaroundPath, turnSheet.EncodeToPNG());
            }
            finally { UnityEngine.Object.DestroyImmediate(turnSheet); }

            // Capture C: Sharp 1440x480 LOD0 | LOD1 | LOD2 Unity Strip
            string lodsPath = Path.Combine(outDirFull, "unity-lods.png");
            int tiers = Mathf.Clamp(maxTiers, 1, 3);
            int lw = 480, lh = 480;
            var lodSheet = new Texture2D(lw * tiers, lh, TextureFormat.RGB24, false);
            try
            {
                human.SetActive(false);
                sunGo.transform.rotation = Quaternion.Euler(42f, 200f, 0f);
                fillGo.transform.rotation = Quaternion.Euler(26f, 20f, 0f);
                for (int ti = 0; ti < tiers; ti++)
                {
                    foreach (var lg in studyLodGroups) lg.ForceLOD(ti);
                    var tile = RenderStudyViewToTex(cam, camGo, centerAbove, wb, aboveGroundH, maxHoriz, stageOrigin, humanX,
                        heroDir, false, 1.15f, lw, lh);
                    try { lodSheet.SetPixels(ti * lw, 0, lw, lh, tile.GetPixels()); }
                    finally { UnityEngine.Object.DestroyImmediate(tile); }
                }
                foreach (var lg in studyLodGroups) lg.ForceLOD(-1);
                lodSheet.Apply(false, false);
                File.WriteAllBytes(lodsPath, lodSheet.EncodeToPNG());
            }
            finally { UnityEngine.Object.DestroyImmediate(lodSheet); }

            RenderTexture.active = prevActive;

            var auditObj = Newtonsoft.Json.Linq.JObject.Parse(auditJson);
            bool auditPassed = auditObj["passed"] != null && (bool)auditObj["passed"];
            return JsonConvert.SerializeObject(new
            {
                passed = auditPassed,
                prefabPath = spec.prefabPath,
                pipeline = isUrp ? "URP" : "BIRP",
                matchedMapSun = sceneSun != null ? sceneSun.name : "fallback",
                heroImage = Path.Combine(outDirRel, "unity-hero-3q.png").Replace("\\", "/"),
                turnaroundImage = Path.Combine(outDirRel, "unity-turnaround.png").Replace("\\", "/"),
                lodsImage = Path.Combine(outDirRel, "unity-lods.png").Replace("\\", "/"),
                auditFile = Path.Combine(outDirRel, "asset-audit.json").Replace("\\", "/"),
                lodTierCount = maxTiers
            }, Formatting.Indented);
        }
        finally
        {
            UnityEngine.Object.DestroyImmediate(stage);
            UnityEngine.Object.DestroyImmediate(groundMat);
            UnityEngine.Object.DestroyImmediate(humanMat);
        }
    }

    private static Texture2D RenderStudyViewToTex(
        Camera cam, GameObject camGo, Vector3 centerAbove, Bounds wb, float aboveGroundH, float maxHoriz,
        Vector3 stageOrigin, float humanX, Vector3 dirFromCenter, bool ortho, float pad, int w, int h)
    {
        float aspect = w / (float)h;
        cam.aspect = aspect;
        cam.orthographic = ortho;
        Vector3 dir = dirFromCenter.normalized;
        float camDist = Mathf.Max(maxHoriz, aboveGroundH) * 2.4f + 8f;

        if (ortho)
        {
            camGo.transform.position = centerAbove + dir * camDist;
            camGo.transform.LookAt(centerAbove, Vector3.up);
            float spanW = Mathf.Max(wb.size.x, wb.size.z, 1.0f);
            float orthoH = Mathf.Max(aboveGroundH * 0.5f, (spanW * 0.5f) / aspect) * pad;
            cam.orthographicSize = Mathf.Max(0.75f, orthoH);
        }
        else
        {
            cam.fieldOfView = 34f;
            float rad = wb.extents.magnitude;
            float pDist = (rad / Mathf.Sin(cam.fieldOfView * 0.5f * Mathf.Deg2Rad)) * pad;
            camGo.transform.position = centerAbove + dir * pDist;
            camGo.transform.LookAt(centerAbove, Vector3.up);
        }

        var rt = new RenderTexture(w, h, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
        rt.antiAliasing = 4;
        rt.Create();
        var tex = new Texture2D(w, h, TextureFormat.RGB24, false);
        var prevRt = cam.targetTexture;
        var prevAct = RenderTexture.active;
        try
        {
            cam.targetTexture = rt;
            cam.Render();
            RenderTexture.active = rt;
            tex.ReadPixels(new Rect(0, 0, w, h), 0, 0);
            tex.Apply(false, false);
            return tex;
        }
        finally
        {
            cam.targetTexture = prevRt;
            RenderTexture.active = prevAct;
            rt.Release();
            UnityEngine.Object.DestroyImmediate(rt);
        }
    }

    private static void RenderStudyViewToFile(
        Camera cam, GameObject camGo, Vector3 centerAbove, Bounds wb, float aboveGroundH, float maxHoriz,
        Vector3 stageOrigin, float humanX, Vector3 dirFromCenter, bool ortho, float pad, int w, int h, string absPath)
    {
        var tex = RenderStudyViewToTex(cam, camGo, centerAbove, wb, aboveGroundH, maxHoriz, stageOrigin, humanX, dirFromCenter, ortho, pad, w, h);
        try { File.WriteAllBytes(absPath, tex.EncodeToPNG()); }
        finally { UnityEngine.Object.DestroyImmediate(tex); }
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

    private static void SetLayerRecursive(GameObject go, int layer)
    {
        go.layer = layer;
        foreach (Transform c in go.transform) SetLayerRecursive(c.gameObject, layer);
    }
}

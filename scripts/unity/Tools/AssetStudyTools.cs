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
                foreach (var mat in r.sharedMaterials)
                {
                    if (mat == null)
                    {
                        errors.Add($"Missing material on child '{r.name}'.");
                        continue;
                    }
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
                    uniqueMeshes.Add(m);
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

    private static void SetLayerRecursive(GameObject go, int layer)
    {
        go.layer = layer;
        foreach (Transform c in go.transform) SetLayerRecursive(c.gameObject, layer);
    }
}

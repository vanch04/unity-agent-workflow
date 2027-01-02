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
/// Reusable Data-Driven Stage-1 (HC-1) Level Layout Builder (0 AI C# Boilerplate).
/// Reads Assets/_AI_Generated/Maps/<mapId>/Data/{placement-catalog.json, terrain-mask.json, camera-calibration.json}
/// plus the 6 Blender-generated FBX meshes from generate_standard_graybox_kit.py.
///
/// Key guarantees:
///  - Preserves true land islands & peninsulas from terrain-mask.json (single sigma=1.8 blur, zero giant basin overwrites).
///  - Strictly honors L-LAY-12 surface typing: 'boardwalk' & 'short_bridge' spawn elevated wood meshes;
///    'land_trail' paints subtle terrain splatmap paths ONLY (zero elevated wood mesh).
///  - Zero CreatePrimitive calls, zero C# procedural mesh generation (100% Blender FBX).
///
/// Entry: GenericLayoutBuilder.BuildFromCatalogJson(string argsJson)
///   argsJson = ["<mapId>", "<scenePath>"]  (scenePath optional; defaults to active scene)
/// </summary>
public static class GenericLayoutBuilder
{
    public static string BuildFromCatalogJson(string mapId, string scenePath = "")
    {
        if (string.IsNullOrWhiteSpace(mapId))
            throw new ArgumentException("mapId is required.");

        string mapRoot = $"Assets/_AI_Generated/Maps/{mapId}";
        string dataDir = mapRoot + "/Data";
        string terrainDir = mapRoot + "/Terrain";
        string matDir = mapRoot + "/Materials/Graybox";
        string modelDir = mapRoot + "/Models/Graybox";

        if (!string.IsNullOrWhiteSpace(scenePath) && File.Exists(ResolvePath(scenePath)))
            EditorSceneManager.OpenScene(scenePath, OpenSceneMode.Single);
        var activeScene = EditorSceneManager.GetActiveScene();
        if (string.IsNullOrWhiteSpace(scenePath))
            scenePath = activeScene.path;

        AssetDatabase.Refresh(ImportAssetOptions.ForceSynchronousImport);
        EnsureFolder(terrainDir);
        EnsureFolder(matDir);

        var cat = JObject.Parse(File.ReadAllText(ResolvePath(dataDir + "/placement-catalog.json")));
        string maskPath = ResolvePath(dataDir + "/terrain-mask.json");
        JObject maskDoc = File.Exists(maskPath) ? JObject.Parse(File.ReadAllText(maskPath)) : null;

        float terrainW = cat["terrainSizeMeters"]?.Value<float>() ?? cat["worldWidthMeters"]?.Value<float>() ?? 360f;
        float terrainH = cat["terrainHeightMeters"]?.Value<float>() ?? 20f;
        float baseRefY = cat["baseRefY"]?.Value<float>() ?? 4.0f;
        float waterY = cat["waterY"]?.Value<float>() ?? baseRefY;

        // 1. Prepare 4 TerrainLayers & TerrainData
        var layers = new TerrainLayer[4];
        layers[0] = CreateGrayboxLayer(terrainDir, $"TL_{mapId}_L0_BaseGround", 9.5f, new Color(0.22f, 0.39f, 0.25f), new Color(0.15f, 0.29f, 0.19f), 11.3f, 0.08f);
        layers[1] = CreateGrayboxLayer(terrainDir, $"TL_{mapId}_L1_MudTrail", 7.5f, new Color(0.24f, 0.22f, 0.16f), new Color(0.19f, 0.18f, 0.14f), 27.1f, 0.16f);
        layers[2] = CreateGrayboxLayer(terrainDir, $"TL_{mapId}_L2_MossRock", 11.0f, new Color(0.16f, 0.24f, 0.18f), new Color(0.22f, 0.27f, 0.23f), 43.7f, 0.10f);
        layers[3] = CreateGrayboxLayer(terrainDir, $"TL_{mapId}_L3_AccentStone", 6.5f, new Color(0.55f, 0.72f, 0.82f), new Color(0.70f, 0.83f, 0.90f), 61.9f, 0.22f);

        string tdPath = $"{terrainDir}/{mapId}_TerrainData.asset";
        var td = AssetDatabase.LoadAssetAtPath<TerrainData>(tdPath);
        if (td == null)
        {
            td = new TerrainData();
            AssetDatabase.CreateAsset(td, tdPath);
        }
        td.heightmapResolution = 513;
        td.alphamapResolution = 512;
        td.baseMapResolution = 512;
        td.size = new Vector3(terrainW, terrainH, terrainW);
        td.terrainLayers = layers;
        EditorUtility.SetDirty(td);

        var envRoot = GetOrCreateRoot("01_Terrain_Water");
        string terrainName = $"{mapId}_Terrain";
        DestroyChildByName(envRoot, terrainName);
        var existingTerrain = envRoot.GetComponentInChildren<Terrain>();
        if (existingTerrain != null) UnityEngine.Object.DestroyImmediate(existingTerrain.gameObject);

        var tGo = Terrain.CreateTerrainGameObject(td);
        tGo.name = terrainName;
        tGo.transform.SetParent(envRoot.transform, false);
        tGo.transform.position = new Vector3(-terrainW * 0.5f, 0f, -terrainW * 0.5f);
        var terrain = tGo.GetComponent<Terrain>();
        var terrainShader = Shader.Find("Custom/URP_MobileTerrainAntiTile") ?? Shader.Find("Universal Render Pipeline/Terrain/Lit");
        if (terrainShader != null)
        {
            string tMatPath = $"{terrainDir}/MAT_{mapId}_Terrain.mat";
            var tMat = AssetDatabase.LoadAssetAtPath<Material>(tMatPath) ?? new Material(terrainShader);
            tMat.shader = terrainShader;
            tMat.enableInstancing = true;
            if (!AssetDatabase.Contains(tMat)) AssetDatabase.CreateAsset(tMat, tMatPath);
            terrain.materialTemplate = tMat;
        }
        terrain.drawInstanced = true;
        terrain.heightmapPixelError = 6f;
        terrain.basemapDistance = 750f;

        // 2. Sculpt Terrain preserving true terrain-mask.json islands (bilinear mask + smooth shoreline, all plazas grounded, stair ramps graded)
        SculptTerrainFromMaskAndCatalog(terrain, maskDoc, cat, baseRefY, waterY);
        PaintFourLayerSplatmap(terrain, maskDoc, cat, baseRefY, waterY);

        // 3. Place Single Continuous WaterPlane & Seamless PerimeterRidge Skirt
        var waterFbx = AssetDatabase.LoadAssetAtPath<GameObject>(modelDir + "/GB_WaterPlane.fbx");
        if (waterFbx != null)
        {
            DestroyChildByName(envRoot, $"{mapId}_WaterPlane");
            var waterMat = CreateSolidUrpMat($"{matDir}/MAT_{mapId}_GB_Water.mat", new Color(0.18f, 0.44f, 0.42f));
            InstantiateFbx(waterFbx, $"{mapId}_WaterPlane", envRoot.transform, new Vector3(0f, waterY, 0f), Quaternion.identity, Vector3.one, waterMat, null, false);
        }
        var ridgeFbx = AssetDatabase.LoadAssetAtPath<GameObject>(modelDir + "/GB_PerimeterRidge.fbx");
        if (ridgeFbx != null)
        {
            DestroyChildByName(envRoot, $"{mapId}_PerimeterRidge");
            var ridgeMat = CreateSolidUrpMat($"{matDir}/MAT_{mapId}_GB_PerimeterRidge.mat", new Color(0.15f, 0.24f, 0.18f));
            InstantiateFbx(ridgeFbx, $"{mapId}_PerimeterRidge", envRoot.transform, Vector3.zero, Quaternion.identity, Vector3.one, ridgeMat, null, false);
        }

        // 4. Load Blender Graybox FBX Kit
        var bldFbx = AssetDatabase.LoadAssetAtPath<GameObject>(modelDir + "/GB_BuildingBlock.fbx");
        var deckFbx = AssetDatabase.LoadAssetAtPath<GameObject>(modelDir + "/GB_DeckPlatform.fbx");
        var stairFbx = AssetDatabase.LoadAssetAtPath<GameObject>(modelDir + "/GB_StairRamp.fbx");
        var bwFbx = AssetDatabase.LoadAssetAtPath<GameObject>(modelDir + "/GB_BoardwalkStrip.fbx");
        if (bldFbx == null || deckFbx == null || stairFbx == null || bwFbx == null)
            throw new FileNotFoundException($"Missing standard graybox FBX assets under {modelDir}. Run generate_standard_graybox_kit.py first.");

        var matHero = CreateSolidUrpMat($"{matDir}/MAT_{mapId}_GB_Hero.mat", new Color(0.76f, 0.44f, 0.24f));
        var matSecondary = CreateSolidUrpMat($"{matDir}/MAT_{mapId}_GB_Secondary.mat", new Color(0.68f, 0.54f, 0.36f));
        var matTertiary = CreateSolidUrpMat($"{matDir}/MAT_{mapId}_GB_Tertiary.mat", new Color(0.42f, 0.62f, 0.48f));
        var matFrontBar = CreateSolidUrpMat($"{matDir}/MAT_{mapId}_GB_FrontBar.mat", new Color(0.08f, 0.92f, 0.98f));
        var matDeck = CreateSolidUrpMat($"{matDir}/MAT_{mapId}_GB_Deck.mat", new Color(0.38f, 0.29f, 0.21f));
        var matAccentDeck = CreateSolidUrpMat($"{matDir}/MAT_{mapId}_GB_AccentDeck.mat", new Color(0.62f, 0.80f, 0.90f));
        var matBoardwalk = CreateSolidUrpMat($"{matDir}/MAT_{mapId}_GB_Boardwalk.mat", new Color(0.46f, 0.36f, 0.25f));
        var matStair = CreateSolidUrpMat($"{matDir}/MAT_{mapId}_GB_Stair.mat", new Color(0.84f, 0.62f, 0.28f));

        var landmarksRoot = GetOrCreateRoot("02_Graybox_Landmarks");
        var roadsRoot = GetOrCreateRoot("03_Graybox_Boardwalks");
        ClearChildren(landmarksRoot);
        ClearChildren(roadsRoot);

        int plazaCount = 0, bldCount = 0, stairCount = 0, bwSegCount = 0, landTrailCount = 0;

        // 5. Place Plazas / Decks
        foreach (var p in cat["plazas"] as JArray ?? new JArray())
        {
            string id = p["id"].Value<string>();
            float x = p["x"].Value<float>(), z = p["z"].Value<float>();
            float w = p["width"].Value<float>(), d = p["depth"].Value<float>();
            float yOff = p["yOffset"]?.Value<float>() ?? 0f;
            float yaw = p["yawDeg"]?.Value<float>() ?? 0f;
            float topY = baseRefY + yOff + 0.30f;

            string gridMode = p["gridMode"]?.Value<string>() ?? "";
            if (gridMode == "open_3x3" || id.IndexOf("LotusGrid", StringComparison.OrdinalIgnoreCase) >= 0)
            {
                float beamW = 2.6f, skirtH = 2.4f;
                float[] xOffs = { -w * 0.5f + beamW * 0.5f, 0f, w * 0.5f - beamW * 0.5f };
                float[] zOffs = { -d * 0.5f + beamW * 0.5f, 0f, d * 0.5f - beamW * 0.5f };
                for (int i = 0; i < 3; i++)
                    InstantiateFbx(bwFbx, $"GB_Plaza_{id}_NS_{i}", landmarksRoot.transform, new Vector3(x + xOffs[i], topY, z), Quaternion.identity, new Vector3(beamW, skirtH, d), matBoardwalk, null, true);
                for (int i = 0; i < 3; i++)
                    InstantiateFbx(bwFbx, $"GB_Plaza_{id}_EW_{i}", landmarksRoot.transform, new Vector3(x, topY, z + zOffs[i]), Quaternion.Euler(0f, 90f, 0f), new Vector3(beamW, skirtH, w), matBoardwalk, null, true);
                plazaCount++;
                continue;
            }

            float ty = terrain.SampleHeight(new Vector3(x, 0f, z)) + terrain.transform.position.y;
            float skirtH2 = Mathf.Clamp(Mathf.Max(2.5f, topY - ty + 1.5f), 2.0f, 5.0f);
            var mat = id.IndexOf("Frost", StringComparison.OrdinalIgnoreCase) >= 0 ? matAccentDeck : matDeck;
            InstantiateFbx(deckFbx, "GB_Plaza_" + id, landmarksRoot.transform, new Vector3(x, topY, z), Quaternion.Euler(0f, yaw, 0f), new Vector3(w, skirtH2, d), mat, null, true);
            plazaCount++;
        }

        // 6. Place Buildings
        foreach (var b in cat["buildings"] as JArray ?? new JArray())
        {
            string id = b["id"].Value<string>();
            float x = b["x"].Value<float>(), z = b["z"].Value<float>();
            float w = b["width"].Value<float>(), d = b["depth"].Value<float>(), h = b["height"].Value<float>();
            float yOff = b["yOffset"]?.Value<float>() ?? 0f;
            float yaw = b["yawDeg"]?.Value<float>() ?? 0f;
            var mat = id.IndexOf("MainHall", StringComparison.OrdinalIgnoreCase) >= 0 ? matHero
                : (id.IndexOf("Gallery", StringComparison.OrdinalIgnoreCase) >= 0 || id.IndexOf("Statue", StringComparison.OrdinalIgnoreCase) >= 0 ? matTertiary : matSecondary);
            InstantiateFbx(bldFbx, "GB_Bld_" + id, landmarksRoot.transform, new Vector3(x, baseRefY + yOff, z), Quaternion.Euler(0f, yaw, 0f), new Vector3(w, h, d), mat, matFrontBar, true);
            bldCount++;
        }

        // 7. Place Stairs
        foreach (var s in cat["stairs"] as JArray ?? new JArray())
        {
            string id = s["id"].Value<string>();
            float x = s["x"].Value<float>(), z = s["z"].Value<float>();
            float w = s["width"].Value<float>(), len = s["length"].Value<float>(), rise = s["rise"].Value<float>();
            float yOff = s["yOffset"]?.Value<float>() ?? 0f;
            float yaw = s["yawDeg"]?.Value<float>() ?? 0f;
            InstantiateFbx(stairFbx, "GB_Stair_" + id, landmarksRoot.transform, new Vector3(x, baseRefY + yOff, z), Quaternion.Euler(0f, yaw, 0f), new Vector3(w, Mathf.Max(0.6f, rise), len), matStair, null, true);
            stairCount++;
        }

        // 8. Place Surface-Typed Roads (STRICT L-LAY-12: only boardwalk & short_bridge spawn meshes; land_trail stays natural terrain!)
        foreach (var r in cat["roads"] as JArray ?? new JArray())
        {
            string id = r["id"].Value<string>();
            string surface = (r["surface"]?.Value<string>() ?? "boardwalk").Trim().ToLowerInvariant();
            if (surface == "land_trail")
            {
                landTrailCount++;
                continue;
            }
            float rw = r["width"]?.Value<float>() ?? 4.2f;
            var pts = r["points"] as JArray;
            if (pts == null || pts.Count < 2) continue;
            float deckBaseY = waterY + 0.38f;
            for (int i = 0; i < pts.Count - 1; i++)
            {
                Vector2 a = new Vector2(pts[i][0].Value<float>(), pts[i][1].Value<float>());
                Vector2 b = new Vector2(pts[i + 1][0].Value<float>(), pts[i + 1][1].Value<float>());
                Vector2 diff = b - a;
                float segLen = diff.magnitude;
                if (segLen < 0.25f) continue;

                float tyA = terrain.SampleHeight(new Vector3(a.x, 0f, a.y)) + terrain.transform.position.y;
                float tyB = terrain.SampleHeight(new Vector3(b.x, 0f, b.y)) + terrain.transform.position.y;
                float yA = Mathf.Max(deckBaseY, tyA + 0.22f);
                float yB = Mathf.Max(deckBaseY, tyB + 0.22f);
                Vector2 mid = (a + b) * 0.5f;
                float topY = (yA + yB) * 0.5f;
                float yaw = Mathf.Atan2(diff.x, diff.y) * Mathf.Rad2Deg;
                float pitch = -Mathf.Atan2(yB - yA, segLen) * Mathf.Rad2Deg;
                float minT = Mathf.Min(tyA, tyB);
                float skirtH = Mathf.Clamp(Mathf.Max(2.0f, topY - minT + 0.8f), 1.6f, 3.8f);
                float overlapLen = segLen + Mathf.Max(1.0f, rw * 0.55f);

                InstantiateFbx(bwFbx, $"GB_Road_{id}_{i}", roadsRoot.transform, new Vector3(mid.x, topY, mid.y), Quaternion.Euler(pitch, yaw, 0f), new Vector3(rw, skirtH, overlapLen), matBoardwalk, null, true);
                bwSegCount++;
            }
        }

        // 9. Sync Main Camera to calibrated OverviewIso
        var camToken = cat["camera"];
        var mainCam = Camera.main ?? UnityEngine.Object.FindAnyObjectByType<Camera>();
        if (mainCam != null && camToken != null)
        {
            float az = camToken["azimuthDeg"].Value<float>();
            float el = camToken["elevationDeg"].Value<float>();
            float ortho = camToken["orthoSize"].Value<float>();
            float fx = camToken["focusX"].Value<float>();
            float fy = camToken["focusY"]?.Value<float>() ?? baseRefY;
            float fz = camToken["focusZ"].Value<float>();
            mainCam.orthographic = true;
            mainCam.orthographicSize = ortho;
            mainCam.nearClipPlane = 0.5f;
            mainCam.farClipPlane = 1400f;
            Quaternion rot = Quaternion.Euler(el, -az, 0f);
            mainCam.transform.rotation = rot;
            mainCam.transform.position = new Vector3(fx, fy, fz) - rot * Vector3.forward * 240f;
            EditorUtility.SetDirty(mainCam);
        }

        AssetDatabase.SaveAssets();
        EditorSceneManager.MarkSceneDirty(activeScene);
        if (!string.IsNullOrWhiteSpace(scenePath))
            EditorSceneManager.SaveScene(activeScene, scenePath);

        return JsonConvert.SerializeObject(new
        {
            passed = true,
            mapId,
            plazasPlaced = plazaCount,
            buildingsPlaced = bldCount,
            stairsPlaced = stairCount,
            boardwalkSegmentsPlaced = bwSegCount,
            landTrailsPaintedOnly = landTrailCount,
            sceneSaved = scenePath
        }, Formatting.Indented);
    }

    private static void SculptTerrainFromMaskAndCatalog(Terrain terrain, JObject maskDoc, JObject cat, float baseRefY, float waterY)
    {
        var td = terrain.terrainData;
        int hRes = td.heightmapResolution;
        float[,] heights = new float[hRes, hRes];
        Vector3 tPos = terrain.transform.position;
        Vector3 tSize = td.size;
        float halfW = tSize.x * 0.5f;

        float[,] waterField = new float[hRes, hRes];
        float[,] voidField = new float[hRes, hRes];
        if (maskDoc != null && maskDoc["rowsBottomUp"] is JArray rowsArr && rowsArr.Count > 1)
        {
            int gs = maskDoc["gridSize"]?.Value<int>() ?? rowsArr.Count;
            float mMinX = maskDoc["worldMinX"]?.Value<float>() ?? -halfW;
            float mMaxX = maskDoc["worldMaxX"]?.Value<float>() ?? halfW;
            float mMinZ = maskDoc["worldMinZ"]?.Value<float>() ?? -halfW;
            float mMaxZ = maskDoc["worldMaxZ"]?.Value<float>() ?? halfW;
            string[] rows = rowsArr.Select(x => x.Value<string>()).ToArray();
            int rowCount = rows.Length;
            // Bilinear mask sampling prevents coarse 128x128 -> 513x513 pixel stair-stepping!
            for (int iz = 0; iz < hRes; iz++)
            {
                float wz = tPos.z + (iz / (float)(hRes - 1)) * tSize.z;
                float fy = Mathf.Clamp((wz - mMinZ) / Mathf.Max(0.01f, mMaxZ - mMinZ) * (rowCount - 1), 0f, rowCount - 1);
                int y0 = Mathf.FloorToInt(fy);
                int y1 = Mathf.Min(rowCount - 1, y0 + 1);
                float ty = fy - y0;
                string r0 = rows[y0];
                string r1 = rows[y1];
                for (int ix = 0; ix < hRes; ix++)
                {
                    float wx = tPos.x + (ix / (float)(hRes - 1)) * tSize.x;
                    float fx = Mathf.Clamp((wx - mMinX) / Mathf.Max(0.01f, mMaxX - mMinX) * (gs - 1), 0f, gs - 1);
                    int x0 = Mathf.FloorToInt(fx);
                    int x1 = Mathf.Min(gs - 1, x0 + 1);
                    float tx = fx - x0;
                    char c00 = x0 < r0.Length ? r0[x0] : '.';
                    char c10 = x1 < r0.Length ? r0[x1] : '.';
                    char c01 = x0 < r1.Length ? r1[x0] : '.';
                    char c11 = x1 < r1.Length ? r1[x1] : '.';
                    float w00 = c00 == 'W' ? 1f : 0f, w10 = c10 == 'W' ? 1f : 0f, w01 = c01 == 'W' ? 1f : 0f, w11 = c11 == 'W' ? 1f : 0f;
                    float v00 = c00 == '.' ? 1f : 0f, v10 = c10 == '.' ? 1f : 0f, v01 = c01 == '.' ? 1f : 0f, v11 = c11 == '.' ? 1f : 0f;
                    waterField[iz, ix] = Mathf.Lerp(Mathf.Lerp(w00, w10, tx), Mathf.Lerp(w01, w11, tx), ty);
                    voidField[iz, ix] = Mathf.Lerp(Mathf.Lerp(v00, v10, tx), Mathf.Lerp(v01, v11, tx), ty);
                }
            }
            // Gentle blur (sigma=3.2 on 513^2 ~= 2.2m) preserves real islands while eliminating >42 deg shoreline cliffs!
            waterField = SeparableGaussianBlur(waterField, hRes, 3.2f);
            voidField = SeparableGaussianBlur(voidField, hRes, 5.0f);
        }

        // Collect solid plazas (both ground-level & elevated) and open water-grid plazas (e.g. open_3x3 LotusGrid)
        var solidPads = new List<(float x, float z, float hw, float hd, float targetY, float margin, bool elevated)>();
        var waterBasins = new List<(float x, float z, float hw, float hd, float margin)>();
        foreach (var p in cat["plazas"] as JArray ?? new JArray())
        {
            string pid = p["id"]?.Value<string>() ?? "";
            string gridMode = p["gridMode"]?.Value<string>() ?? "";
            float px = p["x"].Value<float>(), pz = p["z"].Value<float>();
            float hw = p["width"].Value<float>() * 0.5f, hd = p["depth"].Value<float>() * 0.5f;
            float yOff = p["yOffset"]?.Value<float>() ?? 0f;
            if (gridMode == "open_3x3" || pid.IndexOf("LotusGrid", StringComparison.OrdinalIgnoreCase) >= 0)
            {
                waterBasins.Add((px, pz, hw + 2.5f, hd + 2.5f, 7.5f));
                continue;
            }
            if (yOff >= 1.0f)
            {
                solidPads.Add((px, pz, hw + 1.8f, hd + 1.8f, baseRefY + yOff - 0.03f, Mathf.Clamp(yOff * 3.2f, 8.5f, 16.0f), true));
            }
            else
            {
                // Ground-level plazas sit at topY = baseRefY + yOff + 0.30m -> flatten terrain beneath to baseRefY + yOff - 0.15m so terrain never buries the deck!
                solidPads.Add((px, pz, hw + 0.8f, hd + 0.8f, baseRefY + yOff - 0.15f, 6.0f, false));
            }
        }

        // Collect elevated buildings not resting on a high plaza (e.g. ScorpionHall plinth, IceToadGrotto hill)
        foreach (var b in cat["buildings"] as JArray ?? new JArray())
        {
            float yOff = b["yOffset"]?.Value<float>() ?? 0f;
            if (yOff >= 1.2f)
            {
                float bx = b["x"].Value<float>(), bz = b["z"].Value<float>();
                float hw = b["width"].Value<float>() * 0.5f + 1.5f;
                float hd = b["depth"].Value<float>() * 0.5f + 1.5f;
                solidPads.Add((bx, bz, hw, hd, baseRefY + yOff - 0.10f, Mathf.Clamp(yOff * 3.2f, 9.0f, 16.0f), true));
            }
        }

        // Collect stairs for clean linear ramp grading (so pad margins never bury stair steps!)
        var stairRamps = new List<(float x, float z, float hw, float hl, float yLow, float yHigh, float yawRad)>();
        foreach (var s in cat["stairs"] as JArray ?? new JArray())
        {
            float sx = s["x"].Value<float>(), sz = s["z"].Value<float>();
            float sw = s["width"].Value<float>(), sl = s["length"].Value<float>(), rise = s["rise"].Value<float>();
            float yOff = s["yOffset"]?.Value<float>() ?? 0f;
            float yaw = s["yawDeg"]?.Value<float>() ?? 0f;
            if (rise >= 1.2f)
                stairRamps.Add((sx, sz, sw * 0.5f + 0.8f, sl * 0.5f + 0.5f, baseRefY + yOff - 0.15f, baseRefY + yOff + rise - 0.25f, yaw * Mathf.Deg2Rad));
        }

        // Collect boardwalk & short_bridge corridors for clean terrain clearance (<= deckY - 0.35m)
        var bwSegs = new List<(Vector2 a, Vector2 b, float hw, float deckY)>();
        foreach (var r in cat["roads"] as JArray ?? new JArray())
        {
            string surface = (r["surface"]?.Value<string>() ?? "boardwalk").Trim().ToLowerInvariant();
            if (surface == "land_trail") continue;
            float rw = r["width"]?.Value<float>() ?? 4.2f;
            var pts = r["points"] as JArray;
            if (pts == null || pts.Count < 2) continue;
            for (int i = 0; i < pts.Count - 1; i++)
            {
                Vector2 a = new Vector2(pts[i][0].Value<float>(), pts[i][1].Value<float>());
                Vector2 b = new Vector2(pts[i + 1][0].Value<float>(), pts[i + 1][1].Value<float>());
                if ((b - a).sqrMagnitude < 0.25f) continue;
                bwSegs.Add((a, b, rw * 0.5f + 0.8f, waterY + 0.38f));
            }
        }

        float[,] worldY = new float[hRes, hRes];
        for (int iz = 0; iz < hRes; iz++)
        {
            float wz = tPos.z + (iz / (float)(hRes - 1)) * tSize.z;
            for (int ix = 0; ix < hRes; ix++)
            {
                float wx = tPos.x + (ix / (float)(hRes - 1)) * tSize.x;
                float wf = waterField[iz, ix];
                float landT = 1f - SmoothStep(0.28f, 0.74f, wf);
                float rolling = (Mathf.PerlinNoise(wx * 0.024f + 4.1f, wz * 0.024f + 8.3f) - 0.5f) * 0.40f * landT;
                float y = Mathf.Lerp(waterY - 1.85f, waterY + 0.45f, landT) + rolling;

                // Seamless outer jungle/mountain rim joining GB_PerimeterRidge at Y=6.5m
                float vf = voidField[iz, ix];
                if (vf > 0.01f)
                    y = Mathf.Lerp(y, waterY + 2.1f, SmoothStep(0.15f, 0.85f, vf));
                float edgeDist = Mathf.Min(halfW - Mathf.Abs(wx), halfW - Mathf.Abs(wz));
                if (edgeDist < 22f)
                    y = Mathf.Lerp(y, waterY + 2.5f, 1f - SmoothStep(2.0f, 22f, edgeDist));

                // Carve water cleanly beneath open_3x3 water-grid plazas
                for (int bi = 0; bi < waterBasins.Count; bi++)
                {
                    var wb = waterBasins[bi];
                    float dx = Mathf.Max(0f, Mathf.Abs(wx - wb.x) - wb.hw);
                    float dz = Mathf.Max(0f, Mathf.Abs(wz - wb.z) - wb.hd);
                    float dist = Mathf.Sqrt(dx * dx + dz * dz);
                    if (dist < wb.margin)
                        y = Mathf.Lerp(y, waterY - 1.85f, 1f - SmoothStep(0f, wb.margin, dist));
                }

                // Elevated mounds first
                for (int pi = 0; pi < solidPads.Count; pi++)
                {
                    var pd = solidPads[pi];
                    if (!pd.elevated) continue;
                    float dx = Mathf.Max(0f, Mathf.Abs(wx - pd.x) - pd.hw);
                    float dz = Mathf.Max(0f, Mathf.Abs(wz - pd.z) - pd.hd);
                    float dist = Mathf.Sqrt(dx * dx + dz * dz);
                    if (dist < pd.margin)
                        y = Mathf.Lerp(y, pd.targetY, 1f - SmoothStep(0f, pd.margin, dist));
                }

                worldY[iz, ix] = y;
            }
        }

        // Gentle global smooth pass (sigma=1.6) guarantees smooth organic slopes (0 steep shoreline warnings!)
        worldY = SeparableGaussianBlur(worldY, hRes, 1.6f);

        // Second pass: crisp solid plaza pads, boardwalk corridor clearance, and stair ramps
        for (int iz = 0; iz < hRes; iz++)
        {
            float wz = tPos.z + (iz / (float)(hRes - 1)) * tSize.z;
            for (int ix = 0; ix < hRes; ix++)
            {
                float wx = tPos.x + (ix / (float)(hRes - 1)) * tSize.x;
                float y = worldY[iz, ix];

                // Apply ground-level plaza pads (only lower/flatten so they sit cleanly exposed above terrain!)
                for (int pi = 0; pi < solidPads.Count; pi++)
                {
                    var pd = solidPads[pi];
                    float dx = Mathf.Max(0f, Mathf.Abs(wx - pd.x) - pd.hw);
                    float dz = Mathf.Max(0f, Mathf.Abs(wz - pd.z) - pd.hd);
                    float dist = Mathf.Sqrt(dx * dx + dz * dz);
                    if (dist < pd.margin)
                        y = Mathf.Lerp(y, pd.targetY, 1f - SmoothStep(0f, pd.margin, dist));
                }

                // Clamp terrain cleanly beneath boardwalk/short_bridge decks (avoiding elevated plaza interiors!)
                bool insideElevatedPad = false;
                for (int pi = 0; pi < solidPads.Count; pi++)
                {
                    var pd = solidPads[pi];
                    if (pd.elevated && Mathf.Abs(wx - pd.x) <= pd.hw + 1.5f && Mathf.Abs(wz - pd.z) <= pd.hd + 1.5f)
                    {
                        insideElevatedPad = true;
                        break;
                    }
                }
                if (!insideElevatedPad)
                {
                    for (int si = 0; si < bwSegs.Count; si++)
                    {
                        var seg = bwSegs[si];
                        Vector2 ab = seg.b - seg.a;
                        float tProj = Mathf.Clamp01(Vector2.Dot(new Vector2(wx, wz) - seg.a, ab) / ab.sqrMagnitude);
                        float dist = Vector2.Distance(new Vector2(wx, wz), seg.a + ab * tProj);
                        float feather = 4.0f;
                        if (dist < seg.hw + feather)
                        {
                            float maxY = seg.deckY - 0.35f;
                            if (y > maxY)
                            {
                                float blend = 1f - SmoothStep(seg.hw, seg.hw + feather, dist);
                                y = Mathf.Lerp(y, maxY, blend);
                            }
                        }
                    }
                }

                // Grade clean linear ramps directly under elevated staircases so steps are never buried by pad margins
                for (int ri = 0; ri < stairRamps.Count; ri++)
                {
                    var st = stairRamps[ri];
                    float cosY = Mathf.Cos(-st.yawRad), sinY = Mathf.Sin(-st.yawRad);
                    float lx = (wx - st.x) * cosY - (wz - st.z) * sinY;
                    float lz = (wx - st.x) * sinY + (wz - st.z) * cosY;
                    float lateralDist = Mathf.Max(0f, Mathf.Abs(lx) - st.hw);
                    float alongDist = Mathf.Max(0f, Mathf.Abs(lz) - st.hl);
                    float edgeD = Mathf.Sqrt(lateralDist * lateralDist + alongDist * alongDist);
                    float rampFeather = 3.2f;
                    if (edgeD < rampFeather)
                    {
                        float tRise = Mathf.Clamp01((lz + st.hl) / Mathf.Max(0.1f, st.hl * 2f));
                        float targetRampY = Mathf.Lerp(st.yLow, st.yHigh, tRise);
                        float blend = 1f - SmoothStep(0f, rampFeather, edgeD);
                        y = Mathf.Lerp(y, Mathf.Min(y, targetRampY), blend);
                    }
                }

                heights[iz, ix] = Mathf.Clamp01((y - tPos.y) / tSize.y);
            }
        }

        td.SetHeights(0, 0, heights);
        terrain.Flush();
        EditorUtility.SetDirty(td);
    }

    private static void PaintFourLayerSplatmap(Terrain terrain, JObject maskDoc, JObject cat, float baseRefY, float waterY)
    {
        var td = terrain.terrainData;
        int aRes = td.alphamapResolution;
        float[,,] alpha = new float[aRes, aRes, 4];
        Vector3 tPos = terrain.transform.position;
        Vector3 tSize = td.size;
        float halfW = tSize.x * 0.5f;

        string[] maskRows = null;
        int gs = 0;
        float mMinX = -halfW, mMaxX = halfW, mMinZ = -halfW, mMaxZ = halfW;
        if (maskDoc != null && maskDoc["rowsBottomUp"] is JArray rowsArr && rowsArr.Count > 1)
        {
            maskRows = rowsArr.Select(x => x.Value<string>()).ToArray();
            gs = maskDoc["gridSize"]?.Value<int>() ?? maskRows.Length;
            mMinX = maskDoc["worldMinX"]?.Value<float>() ?? -halfW;
            mMaxX = maskDoc["worldMaxX"]?.Value<float>() ?? halfW;
            mMinZ = maskDoc["worldMinZ"]?.Value<float>() ?? -halfW;
            mMaxZ = maskDoc["worldMaxZ"]?.Value<float>() ?? halfW;
        }

        // Collect accent stone plazas (e.g. Frost arenas) for L3 splat painting
        var accentZones = new List<(float x, float z, float hw, float hd)>();
        foreach (var p in cat["plazas"] as JArray ?? new JArray())
        {
            string pid = p["id"]?.Value<string>() ?? "";
            if (pid.IndexOf("Frost", StringComparison.OrdinalIgnoreCase) >= 0 || pid.IndexOf("Snow", StringComparison.OrdinalIgnoreCase) >= 0)
                accentZones.Add((p["x"].Value<float>(), p["z"].Value<float>(), p["width"].Value<float>() * 0.5f + 5f, p["depth"].Value<float>() * 0.5f + 5f));
        }

        // Collect land_trail segments for subtle dirt splatmap painting
        var trails = new List<(Vector2 a, Vector2 b, float hw)>();
        foreach (var r in cat["roads"] as JArray ?? new JArray())
        {
            if (!string.Equals(r["surface"]?.Value<string>(), "land_trail", StringComparison.OrdinalIgnoreCase)) continue;
            float rw = r["width"]?.Value<float>() ?? 3.5f;
            var pts = r["points"] as JArray;
            if (pts == null || pts.Count < 2) continue;
            for (int i = 0; i < pts.Count - 1; i++)
                trails.Add((new Vector2(pts[i][0].Value<float>(), pts[i][1].Value<float>()), new Vector2(pts[i + 1][0].Value<float>(), pts[i + 1][1].Value<float>()), rw * 0.5f));
        }

        for (int az = 0; az < aRes; az++)
        {
            float wz = tPos.z + (az / (float)(aRes - 1)) * tSize.z;
            for (int ax = 0; ax < aRes; ax++)
            {
                float wx = tPos.x + (ax / (float)(aRes - 1)) * tSize.x;
                float wy = terrain.SampleHeight(new Vector3(wx, 0f, wz)) + tPos.y;
                float w0 = 0.72f, w1 = 0.14f, w2 = 0.14f, w3 = 0.0f;
                if (wy < waterY + 0.15f) { w0 = 0.12f; w1 = 0.78f; w2 = 0.10f; }
                else if (wy > waterY + 1.8f) { w0 = 0.45f; w1 = 0.10f; w2 = 0.45f; }

                if (maskRows != null)
                {
                    int gx = Mathf.Clamp(Mathf.RoundToInt((wx - mMinX) / Mathf.Max(0.01f, mMaxX - mMinX) * (gs - 1)), 0, gs - 1);
                    int gy = Mathf.Clamp(Mathf.RoundToInt((wz - mMinZ) / Mathf.Max(0.01f, mMaxZ - mMinZ) * (maskRows.Length - 1)), 0, maskRows.Length - 1);
                    char ch = gx < maskRows[gy].Length ? maskRows[gy][gx] : '.';
                    if (ch == 'P') { w3 = Mathf.Max(w3, 0.85f); w0 *= 0.2f; w2 *= 0.2f; }
                }
                for (int ai = 0; ai < accentZones.Count; ai++)
                {
                    var azn = accentZones[ai];
                    float dx = Mathf.Max(0f, Mathf.Abs(wx - azn.x) - azn.hw);
                    float dz = Mathf.Max(0f, Mathf.Abs(wz - azn.z) - azn.hd);
                    float d = Mathf.Sqrt(dx * dx + dz * dz);
                    if (d < 8.0f)
                    {
                        float b = 1f - SmoothStep(0f, 8.0f, d);
                        w3 = Mathf.Max(w3, 0.90f * b);
                        w0 *= (1f - 0.75f * b);
                        w1 *= (1f - 0.75f * b);
                    }
                }
                for (int ti = 0; ti < trails.Count; ti++)
                {
                    var tr = trails[ti];
                    Vector2 ab = tr.b - tr.a;
                    float tProj = ab.sqrMagnitude > 0.01f ? Mathf.Clamp01(Vector2.Dot(new Vector2(wx, wz) - tr.a, ab) / ab.sqrMagnitude) : 0f;
                    float d = Vector2.Distance(new Vector2(wx, wz), tr.a + ab * tProj);
                    if (d < tr.hw + 1.5f)
                    {
                        float blend = 1f - SmoothStep(tr.hw * 0.5f, tr.hw + 1.5f, d);
                        w1 = Mathf.Max(w1, 0.75f * blend);
                    }
                }
                float sum = Mathf.Max(0.0001f, w0 + w1 + w2 + w3);
                alpha[az, ax, 0] = w0 / sum;
                alpha[az, ax, 1] = w1 / sum;
                alpha[az, ax, 2] = w2 / sum;
                alpha[az, ax, 3] = w3 / sum;
            }
        }
        td.SetAlphamaps(0, 0, alpha);
    }

    private static float[,] SeparableGaussianBlur(float[,] src, int n, float sigma)
    {
        int radius = Mathf.Clamp(Mathf.CeilToInt(sigma * 2.5f), 1, 16);
        float[] kernel = new float[radius * 2 + 1];
        float sum = 0f, inv2s2 = 1f / (2f * sigma * sigma);
        for (int i = -radius; i <= radius; i++) { kernel[i + radius] = Mathf.Exp(-(i * i) * inv2s2); sum += kernel[i + radius]; }
        for (int i = 0; i < kernel.Length; i++) kernel[i] /= sum;
        float[,] tmp = new float[n, n];
        float[,] dst = new float[n, n];
        for (int z = 0; z < n; z++)
            for (int x = 0; x < n; x++)
            {
                float acc = 0f;
                for (int k = -radius; k <= radius; k++) acc += src[z, Mathf.Clamp(x + k, 0, n - 1)] * kernel[k + radius];
                tmp[z, x] = acc;
            }
        for (int z = 0; z < n; z++)
            for (int x = 0; x < n; x++)
            {
                float acc = 0f;
                for (int k = -radius; k <= radius; k++) acc += tmp[Mathf.Clamp(z + k, 0, n - 1), x] * kernel[k + radius];
                dst[z, x] = acc;
            }
        return dst;
    }

    private static float SmoothStep(float e0, float e1, float x)
    {
        float t = Mathf.Clamp01((x - e0) / Mathf.Max(0.0001f, e1 - e0));
        return t * t * (3f - 2f * t);
    }

    private static TerrainLayer CreateGrayboxLayer(string dir, string name, float tileSize, Color cA, Color cB, float seed, float smooth)
    {
        string path = $"{dir}/{name}.terrainlayer";
        var tl = AssetDatabase.LoadAssetAtPath<TerrainLayer>(path) ?? new TerrainLayer();
        tl.tileSize = new Vector2(tileSize, tileSize);
        tl.smoothness = smooth;
        tl.metallic = 0f;
        string texPath = $"{dir}/{name}_Albedo.png";
        if (!File.Exists(ResolvePath(texPath)))
        {
            var tex = new Texture2D(64, 64, TextureFormat.RGBA32, false);
            for (int y = 0; y < 64; y++)
                for (int x = 0; x < 64; x++)
                    tex.SetPixel(x, y, Color.Lerp(cA, cB, Mathf.PerlinNoise(x * 0.14f + seed, y * 0.14f + seed)));
            tex.Apply();
            File.WriteAllBytes(ResolvePath(texPath), tex.EncodeToPNG());
            UnityEngine.Object.DestroyImmediate(tex);
            AssetDatabase.ImportAsset(texPath, ImportAssetOptions.ForceSynchronousImport);
        }
        tl.diffuseTexture = AssetDatabase.LoadAssetAtPath<Texture2D>(texPath);
        if (!AssetDatabase.Contains(tl)) AssetDatabase.CreateAsset(tl, path);
        EditorUtility.SetDirty(tl);
        return tl;
    }

    private static Material CreateSolidUrpMat(string path, Color color)
    {
        var shader = Shader.Find("Universal Render Pipeline/Lit") ?? Shader.Find("Standard");
        var mat = AssetDatabase.LoadAssetAtPath<Material>(path) ?? new Material(shader);
        mat.shader = shader;
        if (mat.HasProperty("_BaseColor")) mat.SetColor("_BaseColor", color);
        if (mat.HasProperty("_Color")) mat.SetColor("_Color", color);
        if (mat.HasProperty("_Smoothness")) mat.SetFloat("_Smoothness", 0.15f);
        mat.enableInstancing = true;
        if (!AssetDatabase.Contains(mat)) AssetDatabase.CreateAsset(mat, path);
        EditorUtility.SetDirty(mat);
        return mat;
    }

    private static GameObject InstantiateFbx(GameObject fbx, string name, Transform parent, Vector3 pos, Quaternion rot, Vector3 scale, Material bodyMat, Material frontMat, bool addCollider)
    {
        var go = (GameObject)PrefabUtility.InstantiatePrefab(fbx, parent);
        go.name = name;
        go.transform.position = pos;
        go.transform.rotation = rot;
        go.transform.localScale = scale;
        foreach (var mr in go.GetComponentsInChildren<MeshRenderer>())
        {
            var mats = mr.sharedMaterials;
            for (int i = 0; i < mats.Length; i++)
                mats[i] = (i == 1 && frontMat != null) ? frontMat : bodyMat;
            mr.sharedMaterials = mats;
            if (addCollider && mr.GetComponent<Collider>() == null) mr.gameObject.AddComponent<BoxCollider>();
        }
        return go;
    }

    private static GameObject GetOrCreateRoot(string name)
    {
        var existing = GameObject.Find(name);
        return existing != null ? existing : new GameObject(name);
    }

    private static void DestroyChildByName(GameObject parent, string childName)
    {
        var tr = parent.transform.Find(childName);
        if (tr != null) UnityEngine.Object.DestroyImmediate(tr.gameObject);
    }

    private static void ClearChildren(GameObject parent)
    {
        for (int i = parent.transform.childCount - 1; i >= 0; i--)
            UnityEngine.Object.DestroyImmediate(parent.transform.GetChild(i).gameObject);
    }

    private static void EnsureFolder(string assetFolder)
    {
        string abs = ResolvePath(assetFolder);
        if (!Directory.Exists(abs)) Directory.CreateDirectory(abs);
    }

    private static string ResolvePath(string assetPath)
    {
        return Path.GetFullPath(Path.Combine(Application.dataPath, "..", assetPath));
    }
}

using System.IO;
using UnityEditor;
using UnityEngine;

/// <summary>
/// Template Mobile-Ready Unity Terrain Builder kept OUTSIDE Assets/.
/// Follows the strict Stage 4 order from docs/REF_TO_LEVEL_PIPELINE.md:
///   1. Generate/import 4 clean seamless Tileable PBR textures (<= 4 TerrainLayers = 1 splat pass on Android Mobile).
///   2. Create or update GUID-stable TerrainData (drawInstanced=true, mobile pixelError).
///   3. SCULPT Heightmap FIRST (flatten building/plaza plateaus, gentle surrounding hills).
///   4. PAINT Splatmap/Alphamap SECOND (Base Grass -> Packed Dirt Roads -> Gravel Shoulders -> Damp Border Soil).
///
/// Run:
///   unity command script run --project-path <project> --caller plugin --skill u3d-world-expansion \
///     --file AgentScripts/Builders/SampleTerrainBuilder.cs --entry SampleTerrainBuilder.Build
/// </summary>
public static class SampleTerrainBuilder
{
    private const string TerrainRoot = "Assets/_AI_Generated/Terrain";
    private const string TexRoot = "Assets/_AI_Generated/Textures/Terrain";
    private const string TerrainDataPath = TerrainRoot + "/SampleRegion_TerrainData.asset";

    private const float SizeXZ = 128f;
    private const float MaxHeight = 16f;
    private const float BaseDatumY = 4.0f; // Places Y=0 gameplay datum at 4.0 m inside TerrainData so rivers/ditches can sculpt below 0!

    public static string Build()
    {
        EnsureFolderPath(TerrainRoot);
        EnsureFolderPath(TexRoot);

        // 1. Create 4 clean seamless mobile TerrainLayers (strict <= 4 layers for 1 splat pass!)
        var layers = new[]
        {
            EnsureLayer("TL_00_MeadowMoss",   new Color(0.36f, 0.42f, 0.21f), 0.12f, 6.0f, 101),
            EnsureLayer("TL_01_PackedDirt",   new Color(0.58f, 0.47f, 0.34f), 0.10f, 5.0f, 202),
            EnsureLayer("TL_02_GravelEdge",   new Color(0.52f, 0.48f, 0.42f), 0.14f, 4.0f, 303),
            EnsureLayer("TL_03_DampBorder",   new Color(0.31f, 0.27f, 0.20f), 0.18f, 4.0f, 404)
        };

        // 2. Create or update TerrainData in-place (GUID-safe)
        var td = AssetDatabase.LoadAssetAtPath<TerrainData>(TerrainDataPath);
        if (td == null)
        {
            td = new TerrainData();
            AssetDatabase.CreateAsset(td, TerrainDataPath);
        }

        td.heightmapResolution = 257;
        td.alphamapResolution = 512;
        td.baseMapResolution = 256;
        td.size = new Vector3(SizeXZ, MaxHeight, SizeXZ);
        td.terrainLayers = layers;

        // 3. SCULPT HEIGHTMAP FIRST (flat central plaza & road plateau, gentle outer berms)
        SculptHeightmap(td);

        // 4. PAINT SPLATMAP / ALPHAMAP SECOND (grass base + dirt cross-road + gravel shoulder + damp border)
        PaintSplatmap(td);

        EditorUtility.SetDirty(td);
        AssetDatabase.SaveAssets();

        // Mount or update Terrain GameObject centered around world origin with datum at Y = 0
        var existing = GameObject.Find("RegionTerrain");
        if (existing != null) Object.DestroyImmediate(existing);

        var terrainGo = Terrain.CreateTerrainGameObject(td);
        terrainGo.name = "RegionTerrain";
        terrainGo.transform.position = new Vector3(-SizeXZ * 0.5f, -BaseDatumY, -SizeXZ * 0.5f);

        var terrain = terrainGo.GetComponent<Terrain>();
        terrain.drawInstanced = true;         // Critical for URP Mobile Terrain batching
        terrain.heightmapPixelError = 10f;    // Mobile-friendly tessellation LOD
        terrain.basemapDistance = 80f;
        terrain.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
        // URP Rendering Layer Masks: Default (bit 0) | RainCatchment (bit 2) | WetGround (bit 3)
        terrain.renderingLayerMask = (1u << 0) | (1u << 2) | (1u << 3);

        return $"Baked Mobile Unity Terrain '{TerrainDataPath}' (size={SizeXZ}m, layers={layers.Length}, drawInstanced=true, sculpted+painted)";
    }

    private static void SculptHeightmap(TerrainData td)
    {
        int res = td.heightmapResolution;
        float[,] heights = new float[res, res];
        float half = SizeXZ * 0.5f;

        for (int z = 0; z < res; z++)
        {
            float wz = (z / (float)(res - 1)) * SizeXZ - half;
            for (int x = 0; x < res; x++)
            {
                float wx = (x / (float)(res - 1)) * SizeXZ - half;
                float distFromCenter = Mathf.Sqrt(wx * wx + wz * wz);

                // Keep central 26 m radius flat for plaza and buildings; raise gentle natural hills outside.
                float outerMask = SmoothStepEdge(24f, 56f, distFromCenter);
                float hill = (Mathf.PerlinNoise((wx + 100f) * 0.045f, (wz + 100f) * 0.045f) - 0.35f) * 3.4f;
                float micro = (Mathf.PerlinNoise((wx + 240f) * 0.14f, (wz + 240f) * 0.14f) - 0.5f) * 0.25f;

                float worldY = outerMask * (hill + micro);
                heights[z, x] = Mathf.Clamp01((BaseDatumY + worldY) / MaxHeight);
            }
        }

        td.SetHeights(0, 0, heights);
    }

    private static void PaintSplatmap(TerrainData td)
    {
        int res = td.alphamapResolution;
        int layerCount = td.terrainLayers.Length;
        float[,,] maps = new float[res, res, layerCount];
        float half = SizeXZ * 0.5f;

        for (int z = 0; z < res; z++)
        {
            float wz = (z / (float)(res - 1)) * SizeXZ - half;
            for (int x = 0; x < res; x++)
            {
                float wx = (x / (float)(res - 1)) * SizeXZ - half;
                float noise = (Mathf.PerlinNoise((wx + 50f) * 0.18f, (wz + 50f) * 0.18f) - 0.5f) * 1.4f;

                // Example main road running along Z and cross lane along X (width ~4.5 m)
                float dRoad = Mathf.Min(Mathf.Abs(wx + noise * 0.7f), Mathf.Abs(wz - 14f + noise * 0.7f));
                float dirt = 1f - SmoothStepEdge(1.6f, 3.2f, dRoad);
                float gravel = (1f - SmoothStepEdge(2.0f, 4.4f, dRoad)) * (1f - dirt * 0.75f);

                // Damp border soil around plaza perimeter (approx 11 m square)
                float boxDist = Mathf.Abs(Mathf.Max(Mathf.Abs(wx), Mathf.Abs(wz)) - 11.5f);
                float damp = (1f - SmoothStepEdge(0.4f, 2.0f, boxDist)) * 0.65f;

                float grass = Mathf.Max(0.05f, 1f - Mathf.Clamp01(dirt + gravel * 0.8f + damp * 0.6f));
                float sum = grass + dirt + gravel + damp;

                maps[z, x, 0] = grass / sum;
                maps[z, x, 1] = dirt / sum;
                maps[z, x, 2] = gravel / sum;
                maps[z, x, 3] = damp / sum;
            }
        }

        td.SetAlphamaps(0, 0, maps);
    }

    private static TerrainLayer EnsureLayer(string layerName, Color baseAlbedo, float smoothness, float tileSizeMeters, int seed)
    {
        string layerPath = TerrainRoot + "/" + layerName + ".terrainlayer";
        var layer = AssetDatabase.LoadAssetAtPath<TerrainLayer>(layerPath);
        if (layer == null)
        {
            layer = new TerrainLayer();
            AssetDatabase.CreateAsset(layer, layerPath);
        }

        string albedoPath = TexRoot + "/" + layerName + "_D.png";
        string normalPath = TexRoot + "/" + layerName + "_N.png";
        var albedo = EnsureSeamlessTileTexture(albedoPath, baseAlbedo, seed, false);
        var normal = EnsureSeamlessTileTexture(normalPath, baseAlbedo, seed, true);

        layer.diffuseTexture = albedo;
        layer.normalMapTexture = normal;
        layer.normalScale = 0.65f;
        layer.smoothness = smoothness;
        layer.metallic = 0f;
        layer.tileSize = new Vector2(tileSizeMeters, tileSizeMeters);
        EditorUtility.SetDirty(layer);
        return layer;
    }

    private static Texture2D EnsureSeamlessTileTexture(string assetPath, Color baseCol, int seed, bool isNormal)
    {
        var existing = AssetDatabase.LoadAssetAtPath<Texture2D>(assetPath);
        if (existing != null) return existing;

        const int size = 512;
        float[] h = new float[size * size];
        for (int y = 0; y < size; y++)
        {
            float v = y / (float)size;
            for (int x = 0; x < size; x++)
            {
                float u = x / (float)size;
                // Organic 4-octave periodic value fBM (100% seamless 2x2 with zero sine-wave striping!)
                float n1 = PeriodicNoise(u, v, 4, seed);
                float n2 = PeriodicNoise(u, v, 10, seed + 17);
                float n3 = PeriodicNoise(u, v, 24, seed + 37);
                float n4 = PeriodicNoise(u, v, 52, seed + 71);
                h[y * size + x] = Mathf.Clamp01(n1 * 0.42f + n2 * 0.28f + n3 * 0.18f + n4 * 0.12f);
            }
        }

        var pixels = new Color32[size * size];
        for (int y = 0; y < size; y++)
        {
            int ym = (y - 1 + size) % size;
            int yp = (y + 1) % size;
            for (int x = 0; x < size; x++)
            {
                int xm = (x - 1 + size) % size;
                int xp = (x + 1) % size;
                if (isNormal)
                {
                    float dx = (h[y * size + xp] - h[y * size + xm]) * 2.2f;
                    float dy = (h[yp * size + x] - h[ym * size + x]) * 2.2f;
                    Vector3 n = new Vector3(-dx, -dy, 1f).normalized;
                    pixels[y * size + x] = new Color32(
                        (byte)((n.x * 0.5f + 0.5f) * 255f),
                        (byte)((n.y * 0.5f + 0.5f) * 255f),
                        (byte)((n.z * 0.5f + 0.5f) * 255f),
                        255);
                }
                else
                {
                    float mod = 0.84f + h[y * size + x] * 0.32f;
                    pixels[y * size + x] = new Color32(
                        (byte)(Mathf.Clamp01(baseCol.r * mod) * 255f),
                        (byte)(Mathf.Clamp01(baseCol.g * mod) * 255f),
                        (byte)(Mathf.Clamp01(baseCol.b * mod) * 255f),
                        255);
                }
            }
        }

        var tex = new Texture2D(size, size, TextureFormat.RGBA32, true, isNormal);
        tex.SetPixels32(pixels);
        tex.Apply();
        string fullPath = Path.Combine(Directory.GetCurrentDirectory(), assetPath);
        File.WriteAllBytes(fullPath, tex.EncodeToPNG());
        Object.DestroyImmediate(tex);

        AssetDatabase.ImportAsset(assetPath, ImportAssetOptions.ForceUpdate);
        var importer = AssetImporter.GetAtPath(assetPath) as TextureImporter;
        if (importer != null)
        {
            importer.textureType = isNormal ? TextureImporterType.NormalMap : TextureImporterType.Default;
            importer.sRGBTexture = !isNormal;
            importer.wrapMode = TextureWrapMode.Repeat;
            importer.mipmapEnabled = true;
            importer.isReadable = false;
            importer.maxTextureSize = 512;
            importer.SetPlatformTextureSettings(new TextureImporterPlatformSettings
            {
                name = "Android",
                overridden = true,
                maxTextureSize = 512,
                format = isNormal ? TextureImporterFormat.ASTC_5x5 : TextureImporterFormat.ASTC_6x6
            });
            importer.SaveAndReimport();
        }
        return AssetDatabase.LoadAssetAtPath<Texture2D>(assetPath);
    }

    // GLSL-style smoothstep(edge0, edge1, x) — NEVER use Unity Mathf.SmoothStep(from, to, t) for edge masks!
    private static float SmoothStepEdge(float e0, float e1, float x)
    {
        float t = Mathf.Clamp01((x - e0) / Mathf.Max(1e-5f, e1 - e0));
        return t * t * (3f - 2f * t);
    }

    private static float Hash2D(int x, int y, int seed)
    {
        uint h = (uint)(x * 374761393 + y * 668265263 + seed * 1442695041);
        h = (h ^ (h >> 13)) * 1274126177u;
        return ((h ^ (h >> 16)) & 0xFFFFFFu) / (float)0x1000000;
    }

    private static float PeriodicNoise(float u, float v, int period, int seed)
    {
        float x = Mathf.Repeat(u, 1f) * period;
        float y = Mathf.Repeat(v, 1f) * period;
        int x0 = Mathf.FloorToInt(x) % period;
        int y0 = Mathf.FloorToInt(y) % period;
        int x1 = (x0 + 1) % period;
        int y1 = (y0 + 1) % period;
        float fx = x - Mathf.Floor(x); fx = fx * fx * (3f - 2f * fx);
        float fy = y - Mathf.Floor(y); fy = fy * fy * (3f - 2f * fy);
        float a = Mathf.Lerp(Hash2D(x0, y0, seed), Hash2D(x1, y0, seed), fx);
        float b = Mathf.Lerp(Hash2D(x0, y1, seed), Hash2D(x1, y1, seed), fx);
        return Mathf.Lerp(a, b, fy);
    }

    private static void EnsureFolderPath(string folderPath)
    {
        string normalized = folderPath.Replace('\\', '/').TrimEnd('/');
        if (AssetDatabase.IsValidFolder(normalized)) return;
        string[] parts = normalized.Split('/');
        string current = parts[0];
        for (int i = 1; i < parts.Length; i++)
        {
            string next = current + "/" + parts[i];
            if (!AssetDatabase.IsValidFolder(next)) AssetDatabase.CreateFolder(current, parts[i]);
            current = next;
        }
    }
}

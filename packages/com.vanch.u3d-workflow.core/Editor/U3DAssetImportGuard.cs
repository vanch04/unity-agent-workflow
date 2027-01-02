using System;
using System.IO;
using UnityEditor;
using UnityEngine;

namespace U3DWorkflow.Core.Editor
{
    /// <summary>
    /// Deterministic Engine-Level Import Guard (Kit v6.0 — 0 AI tokens).
    /// Runs ONLY on assets inside Assets/_AI_Generated/ (never mutates artist source folders).
    /// Eliminates broken recalculated normal maps, wrong sRGB masks, and uncompressed mobile textures forever.
    /// </summary>
    public sealed class U3DAssetImportGuard : AssetPostprocessor
    {
        private const string AiGeneratedPrefix = "Assets/_AI_Generated/";

        private static bool IsAiAsset(string path)
        {
            if (string.IsNullOrEmpty(path)) return false;
            return path.Replace('\\', '/').StartsWith(AiGeneratedPrefix, StringComparison.OrdinalIgnoreCase);
        }

        private void OnPreprocessModel()
        {
            if (!IsAiAsset(assetPath)) return;
            var importer = assetImporter as ModelImporter;
            if (importer == null) return;

            string ext = Path.GetExtension(assetPath).ToLowerInvariant();
            if (ext != ".fbx" && ext != ".glb" && ext != ".obj") return;

            // Always preserve authored Blender/sculpt vertex normals + MikkTSpace tangents
            // so tangent-space normal maps match 1:1 in Unity without faceted/black artifacts.
            importer.importNormals = ModelImporterNormals.Import;
            importer.importTangents = ModelImporterTangents.CalculateMikk;
            importer.importBlendShapes = false;
            importer.importCameras = false;
            importer.importLights = false;
            importer.importVisibility = false;

            bool needsReadable = assetPath.IndexOf("Collider", StringComparison.OrdinalIgnoreCase) >= 0;
            importer.isReadable = needsReadable;
        }

        private void OnPreprocessTexture()
        {
            if (!IsAiAsset(assetPath)) return;
            var importer = assetImporter as TextureImporter;
            if (importer == null) return;

            string normPath = assetPath.Replace('\\', '/');
            string fileName = Path.GetFileNameWithoutExtension(normPath);
            string upper = fileName.ToUpperInvariant();

            // Skip non-3D data maps that require CPU read or uncompressed raw sampling
            bool isDataReadback =
                upper.Contains("HEIGHT") ||
                upper.Contains("DEPTH") ||
                upper.Contains("SPLAT") ||
                upper.Contains("TERRAINCOLORMAP") ||
                upper.Contains("MASKMAP_DATA");

            if (isDataReadback) return;

            bool isNormal = upper.EndsWith("_N") || upper.EndsWith("_NORMAL") || upper.Contains("_NORMAL_");
            bool isLinearMask = upper.EndsWith("_M") || upper.EndsWith("_MASK") || upper.EndsWith("_AO") ||
                                upper.EndsWith("_R") || upper.EndsWith("_ROUGH") || upper.EndsWith("_METALLIC");
            bool isFoliageCutout =
                !isNormal && !isLinearMask &&
                (normPath.IndexOf("/Flora/", StringComparison.OrdinalIgnoreCase) >= 0 ||
                 normPath.IndexOf("/Foliage/", StringComparison.OrdinalIgnoreCase) >= 0 ||
                 upper.Contains("LEAF") || upper.Contains("CANOPY") || upper.Contains("CUTOUT") ||
                 upper.Contains("GRASS") || upper.Contains("LOTUSPAD") || upper.Contains("FERN"));
            bool isHeroDetail =
                upper.Contains("4B") || upper.Contains("4C") || upper.Contains("ORNAMENT") ||
                upper.Contains("PLAQUE") || upper.Contains("TRIM");

            importer.mipmapEnabled = true;
            importer.isReadable = false;

            if (isNormal)
            {
                importer.textureType = TextureImporterType.NormalMap;
                importer.sRGBTexture = false;
            }
            else if (isLinearMask)
            {
                importer.textureType = TextureImporterType.Default;
                importer.sRGBTexture = false;
            }
            else
            {
                importer.textureType = TextureImporterType.Default;
                importer.sRGBTexture = true;
                if (isFoliageCutout)
                {
                    importer.alphaIsTransparency = true;
                    importer.mipMapsPreserveCoverage = true;
                    importer.alphaTestReferenceValue = 0.45f;
                }
            }

            // Lock Mobile Android/iOS ASTC compression automatically
            TextureImporterFormat astcFmt = isNormal
                ? TextureImporterFormat.ASTC_5x5
                : (isHeroDetail || isFoliageCutout ? TextureImporterFormat.ASTC_4x4 : TextureImporterFormat.ASTC_6x6);

            ApplyPlatformFormat(importer, "Android", astcFmt, isHeroDetail ? 2048 : 1024);
            ApplyPlatformFormat(importer, "iPhone", astcFmt, isHeroDetail ? 2048 : 1024);
        }

        private static void ApplyPlatformFormat(TextureImporter importer, string platform, TextureImporterFormat fmt, int maxSize)
        {
            var settings = importer.GetPlatformTextureSettings(platform);
            settings.overridden = true;
            settings.format = fmt;
            settings.maxTextureSize = Math.Min(Math.Max(settings.maxTextureSize, 512), maxSize);
            settings.compressionQuality = 50;
            importer.SetPlatformTextureSettings(settings);
        }
    }
}

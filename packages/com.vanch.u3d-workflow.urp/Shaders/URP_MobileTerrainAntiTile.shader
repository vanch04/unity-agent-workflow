Shader "Custom/URP_MobileTerrainAntiTile"
{
    // Unity 6 URP 17 Mobile 1-Pass 4-Layer Anti-Tile Terrain Shader (u3d-terrain-craft / L-TER-05)
    // Combines Heitz-Neyret Hex-Grid Stochastic Sampling (random offset + rotation + exact ddx/ddy
    // gradients + tangent-normal counter-rotation) with zero-texture World-Space Macro Painterly
    // Color Modulation, full Terrain GPU Instancing (drawInstanced=true), and URP Shadows/Lighting.
    Properties
    {
        [HideInInspector] [ToggleUI] _EnableHeightBlend("EnableHeightBlend", Float) = 0.0
        _HeightTransition("Height Transition", Range(0, 1.0)) = 0.0
        [HideInInspector] [PerRendererData] _NumLayersCount ("Total Layer Count", Float) = 1.0

        // Anti-Tiling & Stylized Macro Modulation Controls
        _AntiTileStrength("Anti-Tile Stochastic Blend", Range(0.0, 1.0)) = 1.0
        _HexGridScale("Hex Cell Scale", Range(0.25, 2.0)) = 0.72
        _HexRotateAmount("Hex Random Rotation", Range(0.0, 1.0)) = 0.85
        _MacroTintStrength("Macro Painterly Tint Strength", Range(0.0, 1.0)) = 0.62
        _MacroScale1("Macro Noise Scale Large (1/m)", Range(0.005, 0.1)) = 0.026
        _MacroScale2("Macro Noise Scale Medium (1/m)", Range(0.01, 0.2)) = 0.068
        _MacroWarmTint("Macro Sunlit Warm Tint", Color) = (1.07, 1.04, 0.95, 1)
        _MacroCoolTint("Macro Shaded Cool Tint", Color) = (0.89, 0.94, 0.93, 1)
        _Layer2Tint("Layer 2 Moss Contact AO Tint", Color) = (1, 1, 1, 1)
        [ToggleUI] _Layer3Orthogonal("Layer 3 Orthogonal (Skip Hex Rotation)", Float) = 0.0

        // Set automatically by Unity Terrain engine
        [HideInInspector] _Control("Control (RGBA)", 2D) = "red" {}
        [HideInInspector] _Splat3("Layer 3 (A)", 2D) = "grey" {}
        [HideInInspector] _Splat2("Layer 2 (B)", 2D) = "grey" {}
        [HideInInspector] _Splat1("Layer 1 (G)", 2D) = "grey" {}
        [HideInInspector] _Splat0("Layer 0 (R)", 2D) = "grey" {}
        [HideInInspector] _Normal3("Normal 3 (A)", 2D) = "bump" {}
        [HideInInspector] _Normal2("Normal 2 (B)", 2D) = "bump" {}
        [HideInInspector] _Normal1("Normal 1 (G)", 2D) = "bump" {}
        [HideInInspector] _Normal0("Normal 0 (R)", 2D) = "bump" {}
        [HideInInspector] _Mask3("Mask 3 (A)", 2D) = "grey" {}
        [HideInInspector] _Mask2("Mask 2 (B)", 2D) = "grey" {}
        [HideInInspector] _Mask1("Mask 1 (G)", 2D) = "grey" {}
        [HideInInspector] _Mask0("Mask 0 (R)", 2D) = "grey" {}
        [HideInInspector][Gamma] _Metallic0("Metallic 0", Range(0.0, 1.0)) = 0.0
        [HideInInspector][Gamma] _Metallic1("Metallic 1", Range(0.0, 1.0)) = 0.0
        [HideInInspector][Gamma] _Metallic2("Metallic 2", Range(0.0, 1.0)) = 0.0
        [HideInInspector][Gamma] _Metallic3("Metallic 3", Range(0.0, 1.0)) = 0.0
        [HideInInspector] _Smoothness0("Smoothness 0", Range(0.0, 1.0)) = 0.1
        [HideInInspector] _Smoothness1("Smoothness 1", Range(0.0, 1.0)) = 0.1
        [HideInInspector] _Smoothness2("Smoothness 2", Range(0.0, 1.0)) = 0.1
        [HideInInspector] _Smoothness3("Smoothness 3", Range(0.0, 1.0)) = 0.1

        [HideInInspector] _MainTex("BaseMap (RGB)", 2D) = "grey" {}
        [HideInInspector] _BaseColor("Main Color", Color) = (1,1,1,1)
        [HideInInspector] _TerrainHolesTexture("Holes Map (RGB)", 2D) = "white" {}
        [ToggleUI] _EnableInstancedPerPixelNormal("Enable Instanced per-pixel normal", Float) = 1.0
    }

    HLSLINCLUDE
    #pragma multi_compile_fragment __ _ALPHATEST_ON
    ENDHLSL

    SubShader
    {
        Tags
        {
            "Queue" = "Geometry-100"
            "RenderType" = "Opaque"
            "RenderPipeline" = "UniversalPipeline"
            "UniversalMaterialType" = "Lit"
            "IgnoreProjector" = "False"
            "TerrainCompatible" = "True"
        }

        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }

            HLSLPROGRAM
            #pragma target 3.0
            #pragma vertex SplatmapVert
            #pragma fragment SplatmapFragmentAntiTile

            #define _METALLICSPECGLOSSMAP 1
            #define _SMOOTHNESS_TEXTURE_ALBEDO_CHANNEL_A 1

            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE _MAIN_LIGHT_SHADOWS_SCREEN
            #pragma multi_compile _ _ADDITIONAL_LIGHTS_VERTEX
            #pragma multi_compile_fragment _ _ADDITIONAL_LIGHTS
            #pragma multi_compile _ _LIGHT_FALLOFF_QUADRATIC
            #pragma multi_compile _ LIGHTMAP_SHADOW_MIXING
            #pragma multi_compile _ SHADOWS_SHADOWMASK
            #pragma multi_compile _ _LIGHT_LAYERS
            #pragma multi_compile_fragment _ _CLUSTER_LIGHT_LOOP
            #pragma multi_compile _ EVALUATE_SH_MIXED EVALUATE_SH_VERTEX
            #pragma multi_compile _ _EXPOSURE
            #pragma multi_compile_fragment _ _ADDITIONAL_LIGHT_SHADOWS
            #pragma multi_compile_fragment _ _REFLECTION_PROBE_BLENDING
            #pragma multi_compile_fragment _ _REFLECTION_PROBE_ATLAS
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            #pragma multi_compile_fragment _ _SCREEN_SPACE_OCCLUSION
            #pragma multi_compile_fragment _ _LIGHT_COOKIES
            #include_with_pragmas "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Fog.hlsl"
            #include_with_pragmas "Packages/com.unity.render-pipelines.universal/ShaderLibrary/RenderingLayers.hlsl"

            #pragma multi_compile _ DIRLIGHTMAP_COMBINED
            #pragma multi_compile _ LIGHTMAP_ON
            #pragma multi_compile_fragment _ LIGHTMAP_BICUBIC_SAMPLING
            #pragma multi_compile_fragment _ REFLECTION_PROBE_ROTATION
            #include_with_pragmas "Packages/com.unity.render-pipelines.universal/ShaderLibrary/ProbeVolumeVariants.hlsl"
            #pragma multi_compile _ DYNAMICLIGHTMAP_ON
            #pragma multi_compile_instancing
            #pragma instancing_options assumeuniformscaling nomatrices nolightprobe nolightmap

            #pragma shader_feature_local_fragment _TERRAIN_BLEND_HEIGHT
            #pragma shader_feature_local _NORMALMAP
            #pragma shader_feature_local_fragment _MASKMAP
            #pragma shader_feature_local _TERRAIN_INSTANCED_PERPIXEL_NORMAL

            #include "Packages/com.unity.render-pipelines.universal/Shaders/Terrain/TerrainLitInput.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/Shaders/Terrain/TerrainLitPasses.hlsl"

            float _AntiTileStrength;
            float _HexGridScale;
            float _HexRotateAmount;
            float _Layer3Orthogonal;
            float _MacroTintStrength;
            float _MacroScale1;
            float _MacroScale2;
            half4 _MacroWarmTint;
            half4 _MacroCoolTint;
            half4 _Layer2Tint;

            // Deterministic integer-cell hashes (zero texture fetches!)
            float2 HexHash22(int2 p)
            {
                float2 q = float2(dot((float2)p, float2(127.1, 311.7)), dot((float2)p, float2(269.5, 183.3)));
                return frac(sin(q) * 43758.5453123);
            }

            float HexHash12(float2 p)
            {
                return frac(sin(dot(p, float2(127.1, 311.7))) * 43758.5453123);
            }

            float ValueNoise2D(float2 p)
            {
                float2 i = floor(p);
                float2 f = frac(p);
                float2 u = f * f * (3.0 - 2.0 * f);
                float a = HexHash12(i + float2(0.0, 0.0));
                float b = HexHash12(i + float2(1.0, 0.0));
                float c = HexHash12(i + float2(0.0, 1.0));
                float d = HexHash12(i + float2(1.0, 1.0));
                return lerp(lerp(a, b, u.x), lerp(c, d, u.x), u.y);
            }

            void ComputeHexGrid(float2 uv, float hexScale, out int2 v1, out int2 v2, out int2 v3, out half3 w)
            {
                // Skew into equilateral triangle simplex lattice (Heitz & Neyret 2018)
                float2 skewed = float2(
                    uv.x * hexScale - 0.57735027 * uv.y * hexScale,
                    1.15470054 * uv.y * hexScale
                );
                int2 baseId = int2(floor(skewed));
                float2 f = frac(skewed);
                float fz = 1.0 - f.x - f.y;

                if (fz > 0.0)
                {
                    w = half3(fz, f.y, f.x);
                    v1 = baseId;
                    v2 = baseId + int2(0, 1);
                    v3 = baseId + int2(1, 0);
                }
                else
                {
                    w = half3(-fz, 1.0 - f.y, 1.0 - f.x);
                    v1 = baseId + int2(1, 1);
                    v2 = baseId + int2(1, 0);
                    v3 = baseId + int2(0, 1);
                }

                // Sharpen weights (cube) so interior stays razor-crisp with smooth narrow cross-fades
                w = w * w * w;
                w /= max(half(1e-4), w.x + w.y + w.z);
            }

            float2 Rotate2D(float2 v, float cs, float sn)
            {
                return float2(v.x * cs - v.y * sn, v.x * sn + v.y * cs);
            }

            void SampleLayerAntiTile(
                TEXTURE2D_PARAM(texAlbedo, sampAlbedo),
                TEXTURE2D_PARAM(texNormal, sampNormal),
                TEXTURE2D_PARAM(texMask, sampMask),
                float2 uv,
                half normalScale,
                half layerHasMask,
                half4 maskOffset,
                half4 maskScale,
                float rotateAmt,
                out half4 outAlbedo,
                out half3 outNormal,
                out half4 outMask)
            {
                float2 duvdx = ddx(uv);
                float2 duvdy = ddy(uv);

                int2 v1, v2, v3;
                half3 w;
                ComputeHexGrid(uv, _HexGridScale, v1, v2, v3, w);

                float2 h1 = HexHash22(v1);
                float2 h2 = HexHash22(v2);
                float2 h3 = HexHash22(v3);

                float a1 = (h1.x - 0.5) * 6.2831853 * rotateAmt;
                float a2 = (h2.x - 0.5) * 6.2831853 * rotateAmt;
                float a3 = (h3.x - 0.5) * 6.2831853 * rotateAmt;
                float s1, c1, s2, c2, s3, c3;
                sincos(a1, s1, c1);
                sincos(a2, s2, c2);
                sincos(a3, s3, c3);

                float2 uv1 = Rotate2D(uv, c1, s1) + h1;
                float2 uv2 = Rotate2D(uv, c2, s2) + h2;
                float2 uv3 = Rotate2D(uv, c3, s3) + h3;

                float2 dx1 = Rotate2D(duvdx, c1, s1), dy1 = Rotate2D(duvdy, c1, s1);
                float2 dx2 = Rotate2D(duvdx, c2, s2), dy2 = Rotate2D(duvdy, c2, s2);
                float2 dx3 = Rotate2D(duvdx, c3, s3), dy3 = Rotate2D(duvdy, c3, s3);

                half4 col1 = SAMPLE_TEXTURE2D_GRAD(texAlbedo, sampAlbedo, uv1, dx1, dy1);
                half4 col2 = SAMPLE_TEXTURE2D_GRAD(texAlbedo, sampAlbedo, uv2, dx2, dy2);
                half4 col3 = SAMPLE_TEXTURE2D_GRAD(texAlbedo, sampAlbedo, uv3, dx3, dy3);
                half4 hexCol = col1 * w.x + col2 * w.y + col3 * w.z;

                half4 baseCol = SAMPLE_TEXTURE2D_GRAD(texAlbedo, sampAlbedo, uv, duvdx, duvdy);
                outAlbedo = lerp(baseCol, hexCol, (half)_AntiTileStrength);

                // Dominant hex cell drives normal & mask lookup (keeps mobile fetch count tiny & sharp!)
                float2 domUV = (w.x >= w.y && w.x >= w.z) ? uv1 : ((w.y >= w.z) ? uv2 : uv3);
                float2 domDx = (w.x >= w.y && w.x >= w.z) ? dx1 : ((w.y >= w.z) ? dx2 : dx3);
                float2 domDy = (w.x >= w.y && w.x >= w.z) ? dy1 : ((w.y >= w.z) ? dy2 : dy3);
                float domC   = (w.x >= w.y && w.x >= w.z) ? c1  : ((w.y >= w.z) ? c2  : c3);
                float domS   = (w.x >= w.y && w.x >= w.z) ? s1  : ((w.y >= w.z) ? s2  : s3);

                if (UseNormalMap())
                {
                    half3 nHex = UnpackNormalScale(SAMPLE_TEXTURE2D_GRAD(texNormal, sampNormal, domUV, domDx, domDy), normalScale);
                    // Counter-rotate tangent-space normal XY back into terrain tangent frame!
                    nHex.xy = half2(nHex.x * (half)domC + nHex.y * (half)domS, -nHex.x * (half)domS + nHex.y * (half)domC);
                    half3 nBase = UnpackNormalScale(SAMPLE_TEXTURE2D_GRAD(texNormal, sampNormal, uv, duvdx, duvdy), normalScale);
                    outNormal = normalize(lerp(nBase, nHex, (half)_AntiTileStrength));
                }
                else
                {
                    outNormal = half3(0.0h, 0.0h, 1.0h);
                }

                #ifdef _MASKMAP
                    half4 mRaw = lerp(half4(0.5h, 0.5h, 0.5h, 0.5h), SAMPLE_TEXTURE2D_GRAD(texMask, sampMask, domUV, domDx, domDy), layerHasMask);
                #else
                    half4 mRaw = half4(0.5h, 0.5h, 0.5h, 0.5h);
                #endif
                outMask = mRaw * maskScale + maskOffset;
            }

            void SplatmapFragmentAntiTile(
                Varyings IN,
                out half4 outColor : SV_Target0
                #ifdef _WRITE_RENDERING_LAYERS
                , out uint outRenderingLayers : SV_Target1
                #endif
            )
            {
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(IN);
                #ifdef _ALPHATEST_ON
                    ClipHoles(IN.uvMainAndLM.xy);
                #endif

                // Subtle world-space noise domain warp breaks up blocky splatmap pixel transitions organically
                float2 splatWarp = float2(
                    ValueNoise2D(IN.positionWS.xz * 0.22 + float2(7.1, 13.7)) - 0.5,
                    ValueNoise2D(IN.positionWS.xz * 0.22 + float2(29.3, 5.9)) - 0.5
                ) * (_Control_TexelSize.xy * 1.65);
                float2 splatUV = saturate((IN.uvMainAndLM.xy * (_Control_TexelSize.zw - 1.0f) + 0.5f) * _Control_TexelSize.xy + splatWarp);
                half4 splatControl = SAMPLE_TEXTURE2D(_Control, sampler_Control, splatUV);
                half weight = dot(splatControl, 1.0h);
                splatControl /= (weight + HALF_MIN);

                half3 albedo = half3(0.0h, 0.0h, 0.0h);
                half3 normalTS = half3(0.0h, 0.0h, 0.0h);
                half metallic = 0.0h;
                half smoothness = 0.0h;
                half occlusion = 0.0h;

                half4 c, m;
                half3 n;

                // Layer 0 (Base Grass/Meadow — balanced hex rotation prevents diagonal slope tiling!)
                if (splatControl.r > 0.002h)
                {
                    SampleLayerAntiTile(TEXTURE2D_ARGS(_Splat0, sampler_Splat0), TEXTURE2D_ARGS(_Normal0, sampler_Normal0), TEXTURE2D_ARGS(_Mask0, sampler_Mask0),
                        IN.uvSplat01.xy, _NormalScale0, _LayerHasMask0, _MaskMapRemapOffset0, _MaskMapRemapScale0, _HexRotateAmount * 0.70, c, n, m);
                    albedo     += c.rgb * _DiffuseRemapScale0.rgb * splatControl.r;
                    normalTS   += n * splatControl.r;
                    metallic   += lerp(_Metallic0, m.r, _LayerHasMask0) * splatControl.r;
                    occlusion  += m.g * splatControl.r;
                    smoothness += lerp(_Smoothness0, m.a, _LayerHasMask0) * splatControl.r;
                }
                // Layer 1 (Warm Dirt Trail — full 360-deg hex stochastic rotation destroys all dirt lines!)
                if (splatControl.g > 0.002h)
                {
                    SampleLayerAntiTile(TEXTURE2D_ARGS(_Splat1, sampler_Splat0), TEXTURE2D_ARGS(_Normal1, sampler_Normal0), TEXTURE2D_ARGS(_Mask1, sampler_Mask0),
                        IN.uvSplat01.zw, _NormalScale1, _LayerHasMask1, _MaskMapRemapOffset1, _MaskMapRemapScale1, _HexRotateAmount, c, n, m);
                    albedo     += c.rgb * _DiffuseRemapScale1.rgb * splatControl.g;
                    normalTS   += n * splatControl.g;
                    metallic   += lerp(_Metallic1, m.r, _LayerHasMask1) * splatControl.g;
                    occlusion  += m.g * splatControl.g;
                    smoothness += lerp(_Smoothness1, m.a, _LayerHasMask1) * splatControl.g;
                }
                // Layer 2 (Mossy Forest Floor — full hex stochastic rotation + optional Contact Moss AO tint)
                if (splatControl.b > 0.002h)
                {
                    SampleLayerAntiTile(TEXTURE2D_ARGS(_Splat2, sampler_Splat0), TEXTURE2D_ARGS(_Normal2, sampler_Normal0), TEXTURE2D_ARGS(_Mask2, sampler_Mask0),
                        IN.uvSplat23.xy, _NormalScale2, _LayerHasMask2, _MaskMapRemapOffset2, _MaskMapRemapScale2, _HexRotateAmount, c, n, m);
                    albedo     += (c.rgb * _DiffuseRemapScale2.rgb * _Layer2Tint.rgb) * splatControl.b;
                    normalTS   += n * splatControl.b;
                    metallic   += lerp(_Metallic2, m.r, _LayerHasMask2) * splatControl.b;
                    occlusion  += m.g * splatControl.b;
                    smoothness += lerp(_Smoothness2, m.a, _LayerHasMask2) * splatControl.b;
                }
                // Layer 3 (Wet Cobbles / Orthogonal Flagstones — set _Layer3Orthogonal=1 to skip hex rotation like BIRP)
                if (splatControl.a > 0.002h)
                {
                    if (_Layer3Orthogonal > 0.5)
                    {
                        c = SAMPLE_TEXTURE2D(_Splat3, sampler_Splat0, IN.uvSplat23.zw);
                        n = UseNormalMap() ? UnpackNormalScale(SAMPLE_TEXTURE2D(_Normal3, sampler_Normal0, IN.uvSplat23.zw), _NormalScale3) : half3(0.0h, 0.0h, 1.0h);
                        #ifdef _MASKMAP
                            m = lerp(half4(0.5h, 0.5h, 0.5h, 0.5h), SAMPLE_TEXTURE2D(_Mask3, sampler_Mask0, IN.uvSplat23.zw), _LayerHasMask3) * _MaskMapRemapScale3 + _MaskMapRemapOffset3;
                        #else
                            m = half4(0.5h, 0.5h, 0.5h, 0.5h) * _MaskMapRemapScale3 + _MaskMapRemapOffset3;
                        #endif
                    }
                    else
                    {
                        SampleLayerAntiTile(TEXTURE2D_ARGS(_Splat3, sampler_Splat0), TEXTURE2D_ARGS(_Normal3, sampler_Normal0), TEXTURE2D_ARGS(_Mask3, sampler_Mask0),
                            IN.uvSplat23.zw, _NormalScale3, _LayerHasMask3, _MaskMapRemapOffset3, _MaskMapRemapScale3, _HexRotateAmount, c, n, m);
                    }
                    albedo     += c.rgb * _DiffuseRemapScale3.rgb * splatControl.a;
                    normalTS   += n * splatControl.a;
                    metallic   += lerp(_Metallic3, m.r, _LayerHasMask3) * splatControl.a;
                    occlusion  += m.g * splatControl.a;
                    smoothness += lerp(_Smoothness3, m.a, _LayerHasMask3) * splatControl.a;
                }

                #if !HALF_IS_FLOAT
                    normalTS.z += half(0.01);
                #else
                    normalTS.z += 1e-5f;
                #endif
                normalTS = normalize(normalTS);

                // World-Space Macro Painterly Color & Value Modulation (0 texture fetches!)
                float n1 = ValueNoise2D(IN.positionWS.xz * _MacroScale1 + float2(17.3, 41.7));
                float n2 = ValueNoise2D(IN.positionWS.xz * _MacroScale2 + float2(73.1, 19.9));
                half macroT = (half)(n1 * 0.65 + n2 * 0.35);
                half3 macroTint = lerp(_MacroCoolTint.rgb, _MacroWarmTint.rgb, macroT);
                albedo *= lerp(half3(1.0h, 1.0h, 1.0h), macroTint, (half)_MacroTintStrength);

                InputData inputData;
                InitializeInputData(IN, normalTS, inputData);
                InitializeBakedGIData(IN, inputData);

                URP_LIGHT_ACCUM4 color = UniversalFragmentPBR(
                    inputData, albedo, metallic, half3(0.0h, 0.0h, 0.0h), smoothness, occlusion, half3(0.0h, 0.0h, 0.0h), weight);

                SplatmapFinalColor(color, IN.clipPos);
                outColor = half4(ClampExposed(inputData.preExposureMultiplier * color.rgb), 1.0h);

                #ifdef _WRITE_RENDERING_LAYERS
                    outRenderingLayers = EncodeMeshRenderingLayer();
                #endif
            }
            ENDHLSL
        }

        Pass
        {
            Name "ShadowCaster"
            Tags { "LightMode" = "ShadowCaster" }
            ZWrite On
            ColorMask 0

            HLSLPROGRAM
            #pragma target 2.0
            #pragma vertex ShadowPassVertex
            #pragma fragment ShadowPassFragment
            #pragma multi_compile_instancing
            #pragma instancing_options assumeuniformscaling nomatrices nolightprobe nolightmap
            #pragma multi_compile_vertex _ _CASTING_PUNCTUAL_LIGHT_SHADOW
            #include "Packages/com.unity.render-pipelines.universal/Shaders/Terrain/TerrainLitInput.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/Shaders/Terrain/TerrainLitPasses.hlsl"
            ENDHLSL
        }

        Pass
        {
            Name "DepthOnly"
            Tags { "LightMode" = "DepthOnly" }
            ZWrite On
            ColorMask R

            HLSLPROGRAM
            #pragma target 2.0
            #pragma vertex DepthOnlyVertex
            #pragma fragment DepthOnlyFragment
            #pragma multi_compile_instancing
            #pragma instancing_options assumeuniformscaling nomatrices nolightprobe nolightmap
            #include "Packages/com.unity.render-pipelines.universal/Shaders/Terrain/TerrainLitInput.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/Shaders/Terrain/TerrainLitPasses.hlsl"
            ENDHLSL
        }

        Pass
        {
            Name "DepthNormals"
            Tags { "LightMode" = "DepthNormals" }
            ZWrite On

            HLSLPROGRAM
            #pragma target 2.0
            #pragma vertex DepthNormalOnlyVertex
            #pragma fragment DepthNormalOnlyFragment
            #pragma shader_feature_local _NORMALMAP
            #pragma multi_compile _ _WRITE_SMOOTHNESS
            #pragma multi_compile_fragment _ _GBUFFER_NORMALS_OCT
            #include_with_pragmas "Packages/com.unity.render-pipelines.universal/ShaderLibrary/RenderingLayers.hlsl"
            #pragma multi_compile_instancing
            #pragma instancing_options assumeuniformscaling nomatrices nolightprobe nolightmap
            #include "Packages/com.unity.render-pipelines.universal/Shaders/Terrain/TerrainLitInput.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/Shaders/Terrain/TerrainLitDepthNormalsPass.hlsl"
            ENDHLSL
        }

        UsePass "Hidden/Nature/Terrain/Utilities/PICKING"
    }

    Dependency "AddPassShader" = "Hidden/Universal Render Pipeline/Terrain/Lit (Add Pass)"
    Dependency "BaseMapShader" = "Hidden/Universal Render Pipeline/Terrain/Lit (Base Pass)"
    Dependency "BaseMapGenShader" = "Hidden/Universal Render Pipeline/Terrain/Lit (Basemap Gen)"
    Fallback "Universal Render Pipeline/Terrain/Lit"
}

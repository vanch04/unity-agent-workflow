Shader "UnityAgentWorkflow/URP_MobileTerrainGrassBlended"
{
    // Unity 6 URP 17+ Mobile GPU-Instanced & SRP-Batcher Terrain-Blended Grass Shader (L-TER-08 / L-FOL-08)
    // URP parity port of BIRP_MobileTerrainGrassBlended.shader:
    //   - Uses the EXACT same `UniversalFragmentPBR` lighting, SH sky ambient, cascades, Forward+
    //     additional lights, SSAO, and fog pipeline as URP_MobileTerrainAntiTile.shader.
    //   - Direct Material-Bound World-Space _TerrainColorMap Photometric Ratio Chromatic Transfer
    //     (matchedBlade = bladeCol * groundCol / _BladeMeanColor), calibrated cleanly for BOTH
    //     Linear (URP default) and Gamma color spaces while preserving blade veins & wildflower petals.
    //   - Full 4-pass URP 6 Render Graph support: ForwardLit, ShadowCaster, DepthOnly, DepthNormals (SSAO).
    Properties
    {
        [MainTexture] _MainTex ("Grass Cutout Albedo (RGBA)", 2D) = "white" {}
        _TerrainColorMap ("Baked World Terrain Color Map", 2D) = "gray" {}
        _TerrainBounds ("Terrain Bounds (minX, minZ, 1/sizeX, 1/sizeZ)", Vector) = (0, 0, 0.005, 0.005)
        _BladeMeanColor ("Opaque Blade Mean sRGB Color", Color) = (0.42, 0.50, 0.26, 1)
        [MainColor] _Color ("Base Tint", Color) = (1, 1, 1, 1)
        _TipTint ("Sunlit Tip Lift", Color) = (1.10, 1.08, 0.96, 1)
        _Cutoff ("Alpha Cutoff", Range(0.1, 0.9)) = 0.42
        _RootBlend ("Root Ground Match Strength", Range(0.0, 1.0)) = 0.96
        _RootBlendHeight ("Root-to-Tip Transition Height (V)", Range(0.20, 0.95)) = 0.72
        _TopTransfer ("Upper Blade Photometric Transfer", Range(0.0, 1.0)) = 0.85
        _RootAO ("Soft Root Contact Shading", Range(0.75, 1.0)) = 0.94
        _Smoothness ("Smoothness", Range(0.0, 0.4)) = 0.08
        _WindSpeed ("Wind Speed", Range(0.0, 5.0)) = 1.15
        _WindStrength ("Wind Sway (m)", Range(0.0, 0.25)) = 0.026
    }

    SubShader
    {
        Tags
        {
            "RenderPipeline" = "UniversalPipeline"
            "RenderType" = "TransparentCutout"
            "Queue" = "AlphaTest"
            "UniversalMaterialType" = "Lit"
            "IgnoreProjector" = "True"
        }
        LOD 200

        HLSLINCLUDE
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"

        TEXTURE2D(_MainTex);
        SAMPLER(sampler_MainTex);
        TEXTURE2D(_TerrainColorMap);
        SAMPLER(sampler_TerrainColorMap);

        CBUFFER_START(UnityPerMaterial)
            float4 _MainTex_ST;
            float4 _TerrainBounds;
            half4 _BladeMeanColor;
            half4 _Color;
            half4 _TipTint;
            half _Cutoff;
            half _RootBlend;
            half _RootBlendHeight;
            half _TopTransfer;
            half _RootAO;
            half _Smoothness;
            half _WindSpeed;
            half _WindStrength;
        CBUFFER_END

        // Shared deterministic WorldClock uniforms (set _GlobalWindScale = 0.0001 for static QA captures)
        float _GlobalWindTime;
        float _GlobalWindScale;

        float3 ApplyGrassWindWS(float3 posWS, float2 uv)
        {
            // Zero-mean gentle organic breeze anchored strictly at root (uv.y == 0 never moves!)
            half tipMask = saturate((half)(uv.y * uv.y));
            float windScale = (_GlobalWindScale > 0.00001) ? _GlobalWindScale : 1.0;
            float amp = _WindStrength * tipMask * windScale;
            if (amp <= 1e-5) return posWS;
            float t = (_GlobalWindTime > 0.0 ? _GlobalWindTime : _Time.y) * _WindSpeed;
            float phase = t + posWS.x * 0.37 + posWS.z * 0.29;
            posWS.x += sin(phase) * amp;
            posWS.z += cos(phase * 0.81 + 1.3) * (amp * 0.65);
            return posWS;
        }

        half3 ComputeUpwardGrassNormalWS(float3 normalOS, float2 uv)
        {
            // Bias normal strongly upward to match Terrain surface so grass receives identical
            // sun + SH sky ambient lighting as the Terrain directly beneath its roots.
            half tipMask = saturate((half)(uv.y * uv.y));
            half3 objNormalWS = (half3)TransformObjectToWorldNormal(normalOS);
            return normalize(lerp(half3(0.0h, 1.0h, 0.0h), objNormalWS, 0.12h * tipMask));
        }
        ENDHLSL

        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            Cull Off
            ZWrite On

            HLSLPROGRAM
            #pragma target 3.0
            #pragma vertex GrassLitVert
            #pragma fragment GrassLitFrag

            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE _MAIN_LIGHT_SHADOWS_SCREEN
            #pragma multi_compile _ _ADDITIONAL_LIGHTS_VERTEX _ADDITIONAL_LIGHTS
            #pragma multi_compile_fragment _ _ADDITIONAL_LIGHT_SHADOWS
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            #pragma multi_compile_fragment _ _SCREEN_SPACE_OCCLUSION
            #pragma multi_compile_fragment _ _CLUSTER_LIGHT_LOOP
            #pragma multi_compile_fragment _ _LIGHT_LAYERS
            #pragma multi_compile_fog
            #pragma multi_compile_instancing

            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

            struct Attributes
            {
                float4 positionOS : POSITION;
                float3 normalOS   : NORMAL;
                float2 uv         : TEXCOORD0;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float2 uv         : TEXCOORD0;
                float3 posWS      : TEXCOORD1;
                half3  normalWS   : TEXCOORD2;
                half   fogFactor  : TEXCOORD3;
                #ifdef _ADDITIONAL_LIGHTS_VERTEX
                    half3 vertexLight : TEXCOORD4;
                #endif
                UNITY_VERTEX_INPUT_INSTANCE_ID
                UNITY_VERTEX_OUTPUT_STEREO
            };

            Varyings GrassLitVert(Attributes IN)
            {
                Varyings OUT = (Varyings)0;
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_TRANSFER_INSTANCE_ID(IN, OUT);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(OUT);

                float2 uv = TRANSFORM_TEX(IN.uv, _MainTex);
                float3 posWS = ApplyGrassWindWS(TransformObjectToWorld(IN.positionOS.xyz), uv);
                half3 normalWS = ComputeUpwardGrassNormalWS(IN.normalOS, uv);

                OUT.uv = uv;
                OUT.posWS = posWS;
                OUT.normalWS = normalWS;
                OUT.positionCS = TransformWorldToHClip(posWS);
                OUT.fogFactor = ComputeFogFactor(OUT.positionCS.z);

                #ifdef _ADDITIONAL_LIGHTS_VERTEX
                    OUT.vertexLight = VertexLighting(posWS, normalWS);
                #endif

                return OUT;
            }

            half4 GrassLitFrag(Varyings IN) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(IN);

                half4 tex = SAMPLE_TEXTURE2D(_MainTex, sampler_MainTex, IN.uv);
                clip(tex.a - _Cutoff);

                half hNorm = saturate((half)IN.uv.y);
                half3 bladeCol = tex.rgb * _Color.rgb;

                float2 terUv = (IN.posWS.xz - _TerrainBounds.xy) * _TerrainBounds.zw;
                half3 groundCol = SAMPLE_TEXTURE2D(_TerrainColorMap, sampler_TerrainColorMap, saturate(terUv)).rgb;

                // Photometric Ratio Chromatic Transfer — calibrated for both Linear (URP default) & Gamma
                #if defined(UNITY_COLORSPACE_GAMMA)
                    half3 meanSafe = max(half3(0.12h, 0.14h, 0.08h), _BladeMeanColor.rgb);
                    half3 ratio = clamp(groundCol / meanSafe, half3(0.28h, 0.28h, 0.22h), half3(1.45h, 1.45h, 1.28h));
                    half3 transferred = bladeCol * ratio;

                    half bladeLuma = dot(bladeCol, half3(0.299h, 0.587h, 0.114h));
                    half meanLuma  = max(0.12h, dot(meanSafe, half3(0.299h, 0.587h, 0.114h)));
                    half detailFactor = clamp(bladeLuma / meanLuma, 0.74h, 1.22h);

                    half3 rootSeamCol = groundCol * lerp(0.92h, detailFactor * 0.94h, smoothstep(0.0h, 0.45h, hNorm));
                    half3 upperCol = lerp(bladeCol * 0.56h, transferred * 0.90h, _TopTransfer)
                                   * lerp(half3(1.0h, 1.0h, 1.0h), _TipTint.rgb, smoothstep(0.35h, 1.0h, hNorm));
                    half3 texSrgb = tex.rgb;
                    half3 blossomCol = bladeCol * 0.66h;
                    half rootAoFactor = lerp(_RootAO, 1.0h, smoothstep(0.0h, 0.55h, hNorm));
                #else
                    half3 meanSafe = max(half3(0.015h, 0.018h, 0.010h), _BladeMeanColor.rgb);
                    half3 ratio = clamp(groundCol / meanSafe, half3(0.07h, 0.07h, 0.05h), half3(2.35h, 2.35h, 1.95h));
                    half3 transferred = bladeCol * ratio;

                    half bladeLuma = dot(bladeCol, half3(0.2126h, 0.7152h, 0.0722h));
                    half meanLuma  = max(0.015h, dot(meanSafe, half3(0.2126h, 0.7152h, 0.0722h)));
                    half detailFactor = clamp(bladeLuma / meanLuma, 0.55h, 1.48h);

                    half3 rootSeamCol = groundCol * lerp(0.86h, detailFactor * 0.90h, smoothstep(0.0h, 0.45h, hNorm));
                    half3 upperCol = lerp(bladeCol * 0.42h, transferred * 0.86h, _TopTransfer)
                                   * lerp(half3(1.0h, 1.0h, 1.0h), _TipTint.rgb, smoothstep(0.35h, 1.0h, hNorm));
                    half3 texSrgb = sqrt(max(tex.rgb, half3(0.0h, 0.0h, 0.0h)));
                    half3 blossomCol = bladeCol * 0.68h;
                    half rootAoFactor = lerp(_RootAO * _RootAO, 1.0h, smoothstep(0.0h, 0.55h, hNorm));
                #endif

                // Preserve warm buttercup-yellow & dusty-rose wildflower petals on upper tips
                half chroma = max(texSrgb.r, max(texSrgb.g, texSrgb.b)) - min(texSrgb.r, min(texSrgb.g, texSrgb.b));
                half isBlossom = saturate((texSrgb.r - texSrgb.g * 0.90h) * 4.5h)
                               * saturate((chroma - 0.12h) * 4.5h)
                               * smoothstep(0.42h, 0.68h, hNorm);
                upperCol = lerp(upperCol, blossomCol, isBlossom * 0.90h);

                half blendT = smoothstep(0.06h, _RootBlendHeight, hNorm);
                half3 finalCol = lerp(rootSeamCol, upperCol, lerp(1.0h - _RootBlend, 1.0h, blendT));
                finalCol *= rootAoFactor;

                InputData inputData = (InputData)0;
                inputData.positionWS = IN.posWS;
                inputData.positionCS = IN.positionCS;
                inputData.normalWS = normalize(IN.normalWS);
                inputData.viewDirectionWS = GetWorldSpaceNormalizeViewDir(IN.posWS);
                inputData.shadowCoord = TransformWorldToShadowCoord(IN.posWS);
                inputData.fogCoord = IN.fogFactor;
                inputData.bakedGI = SampleSH(inputData.normalWS);
                inputData.normalizedScreenSpaceUV = GetNormalizedScreenSpaceUV(IN.positionCS);
                inputData.shadowMask = half4(1.0h, 1.0h, 1.0h, 1.0h);
                #ifdef _ADDITIONAL_LIGHTS_VERTEX
                    inputData.vertexLighting = IN.vertexLight;
                #endif

                SurfaceData surfaceData = (SurfaceData)0;
                surfaceData.albedo = finalCol;
                surfaceData.alpha = 1.0h;
                surfaceData.metallic = 0.0h;
                surfaceData.smoothness = _Smoothness;
                surfaceData.occlusion = 1.0h;
                surfaceData.normalTS = half3(0.0h, 0.0h, 1.0h);

                half4 color = UniversalFragmentPBR(inputData, surfaceData);
                color.rgb = MixFog(color.rgb, IN.fogFactor);
                return half4(color.rgb, 1.0h);
            }
            ENDHLSL
        }

        Pass
        {
            Name "ShadowCaster"
            Tags { "LightMode" = "ShadowCaster" }
            ZWrite On
            ZTest LEqual
            ColorMask 0
            Cull Off

            HLSLPROGRAM
            #pragma target 2.0
            #pragma vertex GrassShadowVert
            #pragma fragment GrassShadowFrag
            #pragma multi_compile_vertex _ _CASTING_PUNCTUAL_LIGHT_SHADOW
            #pragma multi_compile_instancing

            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Shadows.hlsl"

            float3 _LightDirection;
            float3 _LightPosition;

            struct Attributes
            {
                float4 positionOS : POSITION;
                float3 normalOS   : NORMAL;
                float2 uv         : TEXCOORD0;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float2 uv         : TEXCOORD0;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            Varyings GrassShadowVert(Attributes IN)
            {
                Varyings OUT;
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_TRANSFER_INSTANCE_ID(IN, OUT);

                float2 uv = TRANSFORM_TEX(IN.uv, _MainTex);
                float3 posWS = ApplyGrassWindWS(TransformObjectToWorld(IN.positionOS.xyz), uv);
                float3 normalWS = ComputeUpwardGrassNormalWS(IN.normalOS, uv);

                #if _CASTING_PUNCTUAL_LIGHT_SHADOW
                    float3 lightDirWS = normalize(_LightPosition - posWS);
                #else
                    float3 lightDirWS = _LightDirection;
                #endif

                float4 posCS = TransformWorldToHClip(ApplyShadowBias(posWS, normalWS, lightDirWS));
                #if UNITY_REVERSED_Z
                    posCS.z = min(posCS.z, UNITY_NEAR_CLIP_VALUE);
                #else
                    posCS.z = max(posCS.z, UNITY_NEAR_CLIP_VALUE);
                #endif

                OUT.positionCS = posCS;
                OUT.uv = uv;
                return OUT;
            }

            half4 GrassShadowFrag(Varyings IN) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(IN);
                clip(SAMPLE_TEXTURE2D(_MainTex, sampler_MainTex, IN.uv).a - _Cutoff);
                return 0;
            }
            ENDHLSL
        }

        Pass
        {
            Name "DepthOnly"
            Tags { "LightMode" = "DepthOnly" }
            ZWrite On
            ColorMask R
            Cull Off

            HLSLPROGRAM
            #pragma target 2.0
            #pragma vertex GrassDepthVert
            #pragma fragment GrassDepthFrag
            #pragma multi_compile_instancing

            struct Attributes
            {
                float4 positionOS : POSITION;
                float2 uv         : TEXCOORD0;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float2 uv         : TEXCOORD0;
                UNITY_VERTEX_INPUT_INSTANCE_ID
                UNITY_VERTEX_OUTPUT_STEREO
            };

            Varyings GrassDepthVert(Attributes IN)
            {
                Varyings OUT = (Varyings)0;
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_TRANSFER_INSTANCE_ID(IN, OUT);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(OUT);

                float2 uv = TRANSFORM_TEX(IN.uv, _MainTex);
                float3 posWS = ApplyGrassWindWS(TransformObjectToWorld(IN.positionOS.xyz), uv);
                OUT.positionCS = TransformWorldToHClip(posWS);
                OUT.uv = uv;
                return OUT;
            }

            half GrassDepthFrag(Varyings IN) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(IN);
                clip(SAMPLE_TEXTURE2D(_MainTex, sampler_MainTex, IN.uv).a - _Cutoff);
                return IN.positionCS.z;
            }
            ENDHLSL
        }

        Pass
        {
            Name "DepthNormals"
            Tags { "LightMode" = "DepthNormals" }
            ZWrite On
            Cull Off

            HLSLPROGRAM
            #pragma target 2.0
            #pragma vertex GrassDepthNormalsVert
            #pragma fragment GrassDepthNormalsFrag
            #pragma multi_compile_fragment _ _GBUFFER_NORMALS_OCT
            #pragma multi_compile_instancing

            #include "Packages/com.unity.render-pipelines.core/ShaderLibrary/Packing.hlsl"

            struct Attributes
            {
                float4 positionOS : POSITION;
                float3 normalOS   : NORMAL;
                float2 uv         : TEXCOORD0;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float2 uv         : TEXCOORD0;
                half3  normalWS   : TEXCOORD1;
                UNITY_VERTEX_INPUT_INSTANCE_ID
                UNITY_VERTEX_OUTPUT_STEREO
            };

            Varyings GrassDepthNormalsVert(Attributes IN)
            {
                Varyings OUT = (Varyings)0;
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_TRANSFER_INSTANCE_ID(IN, OUT);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(OUT);

                float2 uv = TRANSFORM_TEX(IN.uv, _MainTex);
                float3 posWS = ApplyGrassWindWS(TransformObjectToWorld(IN.positionOS.xyz), uv);
                OUT.positionCS = TransformWorldToHClip(posWS);
                OUT.uv = uv;
                OUT.normalWS = ComputeUpwardGrassNormalWS(IN.normalOS, uv);
                return OUT;
            }

            half4 GrassDepthNormalsFrag(Varyings IN) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(IN);
                clip(SAMPLE_TEXTURE2D(_MainTex, sampler_MainTex, IN.uv).a - _Cutoff);

                half3 normalWS = normalize(IN.normalWS);
                #if defined(_GBUFFER_NORMALS_OCT)
                    float2 octNormalWS = PackNormalOctQuadEncode(normalWS);
                    float2 remappedOctNormalWS = saturate(octNormalWS * 0.5 + 0.5);
                    half3 packedNormalWS = half3(PackFloat2To888(remappedOctNormalWS));
                    return half4(packedNormalWS, 0.0h);
                #else
                    return half4(normalWS, 0.0h);
                #endif
            }
            ENDHLSL
        }
    }
    FallBack "Hidden/Universal Render Pipeline/FallbackError"
}

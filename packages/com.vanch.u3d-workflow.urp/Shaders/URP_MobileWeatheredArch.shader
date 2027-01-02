Shader "UnityAgentWorkflow/URP_MobileWeatheredArch"
{
    // Unity 6 URP 17+ Mobile GPU-Instanced & SRP-Batcher World-Space Architectural Weathering Shader (L-PBR-07)
    // - Drop-in URP/Lit property & keyword compatible (_BaseMap, _BumpMap, _MetallicGlossMap, _OcclusionMap, _EmissionMap)
    // - World-space uneven waterline dampness & wetness (albedo darkening + smoothness boost near _WaterLevel)
    // - World-space patchy moss / lichen / frost / dust-crevice grime (biome-tunable colors, never a flat wash)
    // - World-space macro aging, plank/stone micro-variation & vertical rain-streaking
    // - Optional courtyard perimeter inward creep + subtle grazing rim readability guard (0 extra triangles)
    Properties
    {
        [MainTexture] _BaseMap("Albedo", 2D) = "white" {}
        [MainColor] _BaseColor("Base Color", Color) = (1, 1, 1, 1)
        [Normal] _BumpMap("Normal Map", 2D) = "bump" {}
        _BumpScale("Normal Scale", Float) = 1.0
        _MetallicGlossMap("Metallic Gloss Map", 2D) = "white" {}
        _Metallic("Metallic", Range(0.0, 1.0)) = 0.0
        _Smoothness("Smoothness", Range(0.0, 1.0)) = 0.25
        _OcclusionMap("Occlusion Map", 2D) = "white" {}
        _OcclusionStrength("Occlusion Strength", Range(0.0, 1.0)) = 0.85
        [HDR] _EmissionColor("Emission Color", Color) = (0, 0, 0, 1)
        _EmissionMap("Emission Map", 2D) = "white" {}
        _Cutoff("Alpha Cutoff", Range(0.0, 1.0)) = 0.5

        [Header(World Space Box UV Anti Stretch)]
        [ToggleUI] _UseWorldSpaceUV("Use World-Space Box UV (Plazas/Curbs/Walls)", Float) = 0.0
        _WorldSpaceUVScale("World-Space UV Scale (tiles/m)", Range(0.05, 4.0)) = 0.40

        [Header(Per Zone Tone and Rim Readability)]
        _ZoneTint("Zone Tonal Tint", Color) = (1, 1, 1, 1)
        _RimDawnColor("Sunlit Rim Highlight Color", Color) = (1.0, 0.90, 0.76, 1)
        _RimDawnBoost("Sunlit Rim Readability Boost", Range(0.0, 0.35)) = 0.00

        [Header(World Space Waterline Dampness)]
        _WaterLevel("Waterline Y (m)", Float) = 0.0
        _WetBandHeight("Uneven Wet Band Height (m)", Range(0.2, 3.0)) = 1.05
        _WetStrength("Waterline Wetness Strength", Range(0.0, 1.0)) = 0.00
        _WetDarken("Waterline Albedo Darkening", Range(0.0, 0.6)) = 0.22
        _WetSmoothnessBoost("Waterline Smoothness Boost", Range(0.0, 0.6)) = 0.10
        _WetTint("Damp Waterline Tint", Color) = (0.78, 0.82, 0.78, 1)

        [Header(World Space Patchy Moss Grime or Frost)]
        _MossColor("Primary Moss / Crevice Tint", Color) = (0.28, 0.36, 0.21, 1)
        _MossSecondaryColor("Deep Moss / Grime Edge Tint", Color) = (0.19, 0.26, 0.15, 1)
        _MossStrength("Moss / Crevice Coverage", Range(0.0, 1.0)) = 0.00
        _MossScale("Moss Noise World Scale (1/m)", Range(0.05, 1.5)) = 0.32
        _MossUpBias("Upward Normal Moss Bias", Range(0.0, 1.0)) = 0.62
        _MossHeightFade("Lower Elevation Moss Boost Height (m)", Range(0.5, 10.0)) = 3.8
        _PerimeterCenterRadius("Perimeter Creep (cx, cz, innerR, outerR)", Vector) = (0, 0, 0, 0)
        _PerimeterMossBoost("Perimeter Inward Creep Boost", Range(0.0, 1.0)) = 0.0

        [Header(World Space Macro Aging and Rain Streaks)]
        _AgeStrength("Macro Aging & Plank Variation", Range(0.0, 1.0)) = 0.06
        _MacroScale("Macro Aging Scale (1/m)", Range(0.02, 0.5)) = 0.095
        _AgeTintWarm("Warm Aged Weathering Tint", Color) = (1.05, 1.01, 0.95, 1)
        _AgeTintCool("Cool Rain-Washed Weathering Tint", Color) = (0.90, 0.92, 0.91, 1)
        _RainStreakStrength("Vertical Rain Staining Strength", Range(0.0, 1.0)) = 0.00
    }

    SubShader
    {
        Tags
        {
            "RenderPipeline" = "UniversalPipeline"
            "RenderType" = "Opaque"
            "Queue" = "Geometry"
            "UniversalMaterialType" = "Lit"
        }
        LOD 200

        HLSLINCLUDE
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"

        TEXTURE2D(_BaseMap);          SAMPLER(sampler_BaseMap);
        TEXTURE2D(_BumpMap);          SAMPLER(sampler_BumpMap);
        TEXTURE2D(_MetallicGlossMap); SAMPLER(sampler_MetallicGlossMap);
        TEXTURE2D(_OcclusionMap);     SAMPLER(sampler_OcclusionMap);
        TEXTURE2D(_EmissionMap);      SAMPLER(sampler_EmissionMap);

        CBUFFER_START(UnityPerMaterial)
            float4 _BaseMap_ST;
            float4 _PerimeterCenterRadius;
            half4 _BaseColor;
            half4 _EmissionColor;
            half4 _ZoneTint;
            half4 _RimDawnColor;
            half4 _WetTint;
            half4 _MossColor;
            half4 _MossSecondaryColor;
            half4 _AgeTintWarm;
            half4 _AgeTintCool;
            half _BumpScale;
            half _Metallic;
            half _Smoothness;
            half _OcclusionStrength;
            half _Cutoff;
            half _RimDawnBoost;
            float _WaterLevel;
            float _WetBandHeight;
            half _WetStrength;
            half _WetDarken;
            half _WetSmoothnessBoost;
            half _MossStrength;
            float _MossScale;
            half _MossUpBias;
            float _MossHeightFade;
            half _PerimeterMossBoost;
            half _AgeStrength;
            float _MacroScale;
            half _RainStreakStrength;
            half _UseWorldSpaceUV;
            float _WorldSpaceUVScale;
        CBUFFER_END

        float ArchHash12(float2 p)
        {
            float3 p3 = frac(float3(p.xyx) * 0.1031);
            p3 += dot(p3, p3.yzx + 33.33);
            return frac((p3.x + p3.y) * p3.z);
        }

        float ArchValueNoise(float2 p)
        {
            float2 i = floor(p);
            float2 f = frac(p);
            float2 u = f * f * (3.0 - 2.0 * f);
            float a = ArchHash12(i + float2(0.0, 0.0));
            float b = ArchHash12(i + float2(1.0, 0.0));
            float c = ArchHash12(i + float2(0.0, 1.0));
            float d = ArchHash12(i + float2(1.0, 1.0));
            return lerp(lerp(a, b, u.x), lerp(c, d, u.x), u.y);
        }

        float ArchFbm2(float2 p)
        {
            float v = 0.62 * ArchValueNoise(p);
            v += 0.38 * ArchValueNoise(float2(p.x * 1.72 - p.y * 1.15, p.x * 1.15 + p.y * 1.72) + float2(13.7, 29.3));
            return v;
        }

        float ArchFbm3(float2 p)
        {
            float v = 0.54 * ArchValueNoise(p);
            float2 p1 = float2(p.x * 1.68 - p.y * 1.18, p.x * 1.18 + p.y * 1.68) + float2(17.1, 31.7);
            v += 0.30 * ArchValueNoise(p1);
            float2 p2 = float2(p1.x * 1.85 + p1.y * 0.92, -p1.x * 0.92 + p1.y * 1.85) + float2(41.9, 9.4);
            v += 0.16 * ArchValueNoise(p2);
            return v;
        }
        ENDHLSL

        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            Cull Back
            ZWrite On

            HLSLPROGRAM
            #pragma target 3.0
            #pragma vertex ArchVert
            #pragma fragment ArchFrag

            #pragma shader_feature_local _NORMALMAP
            #pragma shader_feature_local _METALLICSPECGLOSSMAP
            #pragma shader_feature_local _OCCLUSIONMAP
            #pragma shader_feature_local _EMISSION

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
                float4 tangentOS  : TANGENT;
                float2 uv         : TEXCOORD0;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            struct Varyings
            {
                float4 positionCS  : SV_POSITION;
                float2 uv          : TEXCOORD0;
                float3 posWS       : TEXCOORD1;
                half3  normalWS    : TEXCOORD2;
                half4  tangentWS   : TEXCOORD3;
                half   fogFactor   : TEXCOORD4;
                #ifdef _ADDITIONAL_LIGHTS_VERTEX
                    half3 vertexLight : TEXCOORD5;
                #endif
                UNITY_VERTEX_INPUT_INSTANCE_ID
                UNITY_VERTEX_OUTPUT_STEREO
            };

            Varyings ArchVert(Attributes IN)
            {
                Varyings OUT = (Varyings)0;
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_TRANSFER_INSTANCE_ID(IN, OUT);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(OUT);

                VertexPositionInputs posIn = GetVertexPositionInputs(IN.positionOS.xyz);
                VertexNormalInputs   nrmIn = GetVertexNormalInputs(IN.normalOS, IN.tangentOS);

                OUT.positionCS = posIn.positionCS;
                OUT.posWS      = posIn.positionWS;
                OUT.uv         = TRANSFORM_TEX(IN.uv, _BaseMap);
                OUT.normalWS   = (half3)nrmIn.normalWS;
                real sign      = IN.tangentOS.w * GetOddNegativeScale();
                OUT.tangentWS  = half4((half3)nrmIn.tangentWS, (half)sign);
                OUT.fogFactor  = ComputeFogFactor(posIn.positionCS.z);

                #ifdef _ADDITIONAL_LIGHTS_VERTEX
                    OUT.vertexLight = VertexLighting(posIn.positionWS, nrmIn.normalWS);
                #endif

                return OUT;
            }

            half4 ArchFrag(Varyings IN) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(IN);

                float3 pWS = IN.posWS;
                half3 nWSGeom = normalize(IN.normalWS);

                // Optional world-space box UV mapping so non-uniformly scaled plazas, curbs, stairs & walls
                // keep crisp 1:1 world-meter masonry with seamless intersections and zero UV stretching.
                float2 sampleUV = IN.uv;
                half3 tBox = half3(1.0h, 0.0h, 0.0h);
                half3 bBox = half3(0.0h, 0.0h, 1.0h);
                if (_UseWorldSpaceUV > 0.5h)
                {
                    half3 absN = abs(nWSGeom);
                    float2 rawBoxUV;
                    if (absN.y >= absN.x && absN.y >= absN.z)
                    {
                        rawBoxUV = pWS.xz;
                        tBox = half3(1.0h, 0.0h, 0.0h);
                        bBox = half3(0.0h, 0.0h, 1.0h);
                    }
                    else if (absN.x >= absN.z)
                    {
                        rawBoxUV = float2(pWS.z, pWS.y);
                        tBox = half3(0.0h, 0.0h, 1.0h);
                        bBox = half3(0.0h, 1.0h, 0.0h);
                    }
                    else
                    {
                        rawBoxUV = float2(pWS.x, pWS.y);
                        tBox = half3(1.0h, 0.0h, 0.0h);
                        bBox = half3(0.0h, 1.0h, 0.0h);
                    }
                    sampleUV = rawBoxUV * _WorldSpaceUVScale + _BaseMap_ST.zw;
                }

                half4 baseSample = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, sampleUV);
                half3 rawAlbedo  = baseSample.rgb * _BaseColor.rgb * _ZoneTint.rgb;
                half  texLuma    = saturate(dot(baseSample.rgb, half3(0.299h, 0.587h, 0.114h)));

                half3 normalTS = half3(0.0h, 0.0h, 1.0h);
                #ifdef _NORMALMAP
                    normalTS = UnpackNormalScale(SAMPLE_TEXTURE2D(_BumpMap, sampler_BumpMap, sampleUV), _BumpScale);
                #endif

                half3 normalWS = nWSGeom;
                #ifdef _NORMALMAP
                    if (_UseWorldSpaceUV > 0.5h)
                    {
                        half3 tWS = normalize(tBox - nWSGeom * dot(tBox, nWSGeom));
                        half3 bWS = normalize(bBox - nWSGeom * dot(bBox, nWSGeom));
                        normalWS  = normalize(normalTS.x * tWS + normalTS.y * bWS + normalTS.z * nWSGeom);
                    }
                    else
                    {
                        half3 tRaw = IN.tangentWS.xyz;
                        if (dot(tRaw, tRaw) > 1e-5h)
                        {
                            half3 tWS = normalize(tRaw);
                            half3 bWS = normalize(cross(nWSGeom, tWS) * IN.tangentWS.w);
                            normalWS  = normalize(normalTS.x * tWS + normalTS.y * bWS + normalTS.z * nWSGeom);
                        }
                    }
                #endif

                half metallic = _Metallic;
                half smoothness = _Smoothness;
                #ifdef _METALLICSPECGLOSSMAP
                    half4 mg = SAMPLE_TEXTURE2D(_MetallicGlossMap, sampler_MetallicGlossMap, sampleUV);
                    // Honor _Metallic scalar when packed MaskMap R channel is 0 (prevents gold/bronze turning into glossy dielectric plastic)
                    metallic = max(mg.r, _Metallic);
                    smoothness = mg.a * _Smoothness;
                #endif

                half occlusion = 1.0h;
                half geomCavity = 0.0h;
                #ifdef _OCCLUSIONMAP
                    half occSample = SAMPLE_TEXTURE2D(_OcclusionMap, sampler_OcclusionMap, sampleUV).g;
                    geomCavity = saturate(1.0h - occSample);
                    // Floor cavity AO at 0.38 so dark crevices never kill ambient skylight into flat black charcoal
                    occlusion = max(0.38h, lerp(1.0h, occSample, _OcclusionStrength));
                #endif

                half upness = saturate(normalWS.y);
                half steepness = 1.0h - saturate(abs(normalWS.y));

                // 1. World-space macro aging, plank/stone variation & vertical rain streaks (subtle clean range)
                float macroN = ArchFbm3(pWS.xz * _MacroScale + float2(pWS.y * 0.08, -pWS.y * 0.06) + float2(11.4, 23.8));
                float plankA = ArchValueNoise(float2(pWS.x * 0.58 + pWS.z * 0.14, pWS.z * 1.65));
                float plankB = ArchValueNoise(float2(pWS.x * 1.65, pWS.z * 0.54 - pWS.x * 0.16));
                float plankVar = lerp(plankA, plankB, 0.5);
                half  ageMix = saturate((half)(macroN * 0.66 + plankVar * 0.34));

                half3 ageTint = lerp(_AgeTintCool.rgb, _AgeTintWarm.rgb, smoothstep(0.22h, 0.78h, ageMix));
                half ageValMod = lerp(0.93h, 1.07h, ageMix);
                half3 albedo = rawAlbedo * lerp(half3(1.0h, 1.0h, 1.0h), ageTint * ageValMod, _AgeStrength);

                if (_RainStreakStrength > 0.001h)
                {
                    float rainCoordX = (pWS.x * 0.82 + pWS.z * 0.82) * 1.65;
                    float rainCoordY = pWS.y * 0.26;
                    float rainN1 = ArchFbm2(float2(rainCoordX, rainCoordY) + float2(5.1, 19.4));
                    float rainN2 = ArchValueNoise(float2(rainCoordX * 2.8, rainCoordY * 0.70) + float2(33.2, 7.8));
                    half  rainStreak = smoothstep(0.48h, 0.84h, (half)(rainN1 * 0.62 + rainN2 * 0.38));
                    half  rainSurface = lerp(0.30h, 1.0h, saturate(steepness * 1.15h + (1.0h - upness) * 0.45h));
                    half  rainAmt = rainStreak * rainSurface * _RainStreakStrength;
                    albedo *= lerp(half3(1.0h, 1.0h, 1.0h), half3(0.84h, 0.86h, 0.82h), rainAmt);
                }

                // 2. World-space patchy moss / lichen / frost (driven by true geometric cavity AO, NEVER raw texLuma!)
                if (_MossStrength > 0.001h)
                {
                    float2 mBase = pWS.xz * _MossScale + float2(pWS.y * 0.28, -pWS.y * 0.22);
                    float  mWarp = ArchFbm2(mBase * 0.72 + float2(27.5, 42.1));
                    float  mMacro = ArchFbm3(mBase + float2(mWarp * 1.15, -mWarp * 0.95));
                    float  mMicro = ArchValueNoise(pWS.xz * (_MossScale * 3.4) + float2(pWS.y * 1.8, -pWS.y * 1.4));
                    float  mLichen = ArchValueNoise(pWS.xz * (_MossScale * 7.2) + float2(19.3, 61.7));

                    // Use true geometric cavity AO instead of dark-albedo luma so rich crimson lacquer & emerald roofs stay clean!
                    half creviceBias = saturate(geomCavity * 1.35h);
                    half elevBoost   = 1.0h - smoothstep(0.0h, (half)max(0.5, _MossHeightFade), (half)(pWS.y - _WaterLevel));
                    half orientWeight = lerp(saturate(0.28h + elevBoost * 0.65h), saturate(0.46h + upness * 0.58h), _MossUpBias);

                    half perimBoost = 0.0h;
                    if (_PerimeterCenterRadius.w > 0.1 && _PerimeterMossBoost > 0.001h)
                    {
                        float2 dP = abs(pWS.xz - _PerimeterCenterRadius.xy);
                        float distRect = lerp(max(dP.x, dP.y), length(dP), 0.30);
                        float edgeWarp = (ArchFbm2(pWS.xz * 0.26 + float2(12.6, 54.3)) - 0.5) * 4.2;
                        half edgeT = (half)smoothstep(_PerimeterCenterRadius.z, _PerimeterCenterRadius.w, distRect + edgeWarp);
                        perimBoost = edgeT * _PerimeterMossBoost;
                    }

                    float mossSignal = mMacro * 0.56 + mMicro * 0.28 + mLichen * 0.16
                                     + (float)(creviceBias * 0.22h + elevBoost * 0.09h + perimBoost * 0.44h);
                    half mossMask = smoothstep(0.64h, 0.87h, (half)mossSignal) * saturate(orientWeight * 0.78h + perimBoost * 0.88h) * _MossStrength;
                    mossMask = saturate(mossMask);

                    half3 mossCol = lerp(_MossSecondaryColor.rgb, _MossColor.rgb, smoothstep(0.26h, 0.78h, (half)(mMicro * 0.6 + mLichen * 0.4)));
                    mossCol *= lerp(0.82h, 1.15h, texLuma);
                    albedo = lerp(albedo, mossCol, mossMask * 0.72h);
                    smoothness = lerp(smoothness, max(0.08h, smoothness * 0.62h), mossMask * 0.65h);
                }

                // 3. Uneven world-space waterline dampness & wetness
                if (_WetStrength > 0.001h)
                {
                    float wetWarp = (ArchFbm2(pWS.xz * 0.44 + float2(7.3, 19.1)) - 0.5) * 0.55
                                  + (ArchValueNoise(pWS.xz * 1.55 + float2(44.2, 13.9)) - 0.5) * 0.22;
                    float hAboveWater = (pWS.y - _WaterLevel) + wetWarp;
                    half  wetMask = (1.0h - smoothstep(-0.10h, (half)max(0.15, _WetBandHeight), (half)hAboveWater)) * _WetStrength;
                    wetMask = saturate(wetMask);

                    half3 wetMul = lerp(half3(1.0h, 1.0h, 1.0h), _WetTint.rgb * (1.0h - _WetDarken), wetMask);
                    albedo *= wetMul;
                    smoothness = saturate(smoothness + wetMask * _WetSmoothnessBoost);
                }

                // Readability soft floor so aged timber & carved stone never crush to flat charcoal
                albedo = max(albedo, rawAlbedo * 0.72h);

                half3 emission = half3(0.0h, 0.0h, 0.0h);
                #ifdef _EMISSION
                    emission = SAMPLE_TEXTURE2D(_EmissionMap, sampler_EmissionMap, sampleUV).rgb * _EmissionColor.rgb;
                #endif

                InputData inputData = (InputData)0;
                inputData.positionWS              = pWS;
                inputData.positionCS              = IN.positionCS;
                inputData.normalWS                = normalWS;
                inputData.viewDirectionWS         = GetWorldSpaceNormalizeViewDir(pWS);
                inputData.shadowCoord             = TransformWorldToShadowCoord(pWS);
                inputData.fogCoord                = IN.fogFactor;
                inputData.bakedGI                 = max(SampleSH(normalWS), half3(0.055h, 0.065h, 0.070h));
                inputData.normalizedScreenSpaceUV = GetNormalizedScreenSpaceUV(IN.positionCS);
                inputData.shadowMask              = half4(1.0h, 1.0h, 1.0h, 1.0h);
                #ifdef _ADDITIONAL_LIGHTS_VERTEX
                    inputData.vertexLighting = IN.vertexLight;
                #endif

                SurfaceData surfaceData = (SurfaceData)0;
                surfaceData.albedo     = albedo;
                surfaceData.alpha      = 1.0h;
                surfaceData.metallic   = metallic;
                surfaceData.smoothness = smoothness;
                surfaceData.occlusion  = occlusion;
                surfaceData.emission   = emission;
                surfaceData.normalTS   = normalTS;

                half4 color = UniversalFragmentPBR(inputData, surfaceData);

                if (_RimDawnBoost > 0.001h)
                {
                    Light mainLight = GetMainLight(inputData.shadowCoord);
                    half ndotv = saturate(dot(normalWS, inputData.viewDirectionWS));
                    half sunFace = saturate(dot(normalWS, mainLight.direction) * 0.5h + 0.5h);
                    half rim = pow(1.0h - ndotv, 2.8h) * sunFace * lerp(0.35h, 1.0h, (half)mainLight.shadowAttenuation);
                    color.rgb += albedo * _RimDawnColor.rgb * mainLight.color * (rim * _RimDawnBoost);
                }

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
            Cull Back

            HLSLPROGRAM
            #pragma target 2.0
            #pragma vertex ShadowVert
            #pragma fragment ShadowFrag
            #pragma multi_compile_vertex _ _CASTING_PUNCTUAL_LIGHT_SHADOW
            #pragma multi_compile_instancing

            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Shadows.hlsl"

            float3 _LightDirection;
            float3 _LightPosition;

            struct AttrS { float4 positionOS : POSITION; float3 normalOS : NORMAL; UNITY_VERTEX_INPUT_INSTANCE_ID };
            struct VaryS { float4 positionCS : SV_POSITION; UNITY_VERTEX_INPUT_INSTANCE_ID };

            VaryS ShadowVert(AttrS IN)
            {
                VaryS OUT;
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_TRANSFER_INSTANCE_ID(IN, OUT);
                float3 posWS = TransformObjectToWorld(IN.positionOS.xyz);
                float3 nWS   = TransformObjectToWorldNormal(IN.normalOS);
                #if _CASTING_PUNCTUAL_LIGHT_SHADOW
                    float3 lightDirWS = normalize(_LightPosition - posWS);
                #else
                    float3 lightDirWS = _LightDirection;
                #endif
                float4 posCS = TransformWorldToHClip(ApplyShadowBias(posWS, nWS, lightDirWS));
                #if UNITY_REVERSED_Z
                    posCS.z = min(posCS.z, UNITY_NEAR_CLIP_VALUE);
                #else
                    posCS.z = max(posCS.z, UNITY_NEAR_CLIP_VALUE);
                #endif
                OUT.positionCS = posCS;
                return OUT;
            }

            half4 ShadowFrag(VaryS IN) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(IN);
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
            Cull Back

            HLSLPROGRAM
            #pragma target 2.0
            #pragma vertex DepthVert
            #pragma fragment DepthFrag
            #pragma multi_compile_instancing

            struct AttrD { float4 positionOS : POSITION; UNITY_VERTEX_INPUT_INSTANCE_ID };
            struct VaryD { float4 positionCS : SV_POSITION; UNITY_VERTEX_INPUT_INSTANCE_ID UNITY_VERTEX_OUTPUT_STEREO };

            VaryD DepthVert(AttrD IN)
            {
                VaryD OUT = (VaryD)0;
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_TRANSFER_INSTANCE_ID(IN, OUT);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(OUT);
                OUT.positionCS = TransformObjectToHClip(IN.positionOS.xyz);
                return OUT;
            }

            half DepthFrag(VaryD IN) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(IN);
                return IN.positionCS.z;
            }
            ENDHLSL
        }

        Pass
        {
            Name "DepthNormals"
            Tags { "LightMode" = "DepthNormals" }
            ZWrite On
            Cull Back

            HLSLPROGRAM
            #pragma target 2.0
            #pragma vertex DepthNormalsVert
            #pragma fragment DepthNormalsFrag
            #pragma multi_compile_fragment _ _GBUFFER_NORMALS_OCT
            #pragma multi_compile_instancing

            #include "Packages/com.unity.render-pipelines.core/ShaderLibrary/Packing.hlsl"

            struct AttrN { float4 positionOS : POSITION; float3 normalOS : NORMAL; UNITY_VERTEX_INPUT_INSTANCE_ID };
            struct VaryN { float4 positionCS : SV_POSITION; half3 normalWS : TEXCOORD0; UNITY_VERTEX_INPUT_INSTANCE_ID UNITY_VERTEX_OUTPUT_STEREO };

            VaryN DepthNormalsVert(AttrN IN)
            {
                VaryN OUT = (VaryN)0;
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_TRANSFER_INSTANCE_ID(IN, OUT);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(OUT);
                OUT.positionCS = TransformObjectToHClip(IN.positionOS.xyz);
                OUT.normalWS = (half3)TransformObjectToWorldNormal(IN.normalOS);
                return OUT;
            }

            half4 DepthNormalsFrag(VaryN IN) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(IN);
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
    FallBack "Universal Render Pipeline/Lit"
}

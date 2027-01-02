Shader "UnityAgentWorkflow/URP_MobileStylizedWater"
{
    // Unity 6 URP 17+ Mobile GPU-Instanced Crystal Stylized Water (L-PBR-08 v3)
    // - Single continuous subdivided plane (supports gentle 3D vertex wave undulation), SRP Batcher compatible
    // - Ortho + Perspective safe scene-depth via explicit unity_OrthoParams.w branch
    // - Crystal-clear translucency + subtle URP _CameraOpaqueTexture underwater refraction
    // - Crisp thin stylized double-ring shoreline & object contact foam (primary contour + oscillating ripple ring)
    // - Soft glowing underwater caustics + crisp twinkling star-like surface sparkle motes
    // - Lively, natural flowing motion driven by _Time.y (and optional deterministic _GlobalWindTime)
    Properties
    {
        [Header(Crystal Clarity and Depth Colors)]
        _ShallowColor("Shallow Water Tint", Color) = (0.34, 0.78, 0.74, 1.0)
        _MidColor("Mid Channel Color", Color) = (0.16, 0.56, 0.58, 1.0)
        _DeepColor("Deep Water Color", Color) = (0.07, 0.28, 0.36, 1.0)
        _SkyTint("Fresnel Sky Tint", Color) = (0.76, 0.92, 0.94, 1.0)
        _MaxDepth("Depth Absorption Distance", Range(0.8, 18.0)) = 4.5
        _MinOpacity("Shallow Opacity (Crystal Clear)", Range(0.08, 0.45)) = 0.22
        _MaxOpacity("Deep Channel Opacity", Range(0.35, 0.88)) = 0.62
        _ShoreFeather("Ultra-Near Shore Softness", Range(0.01, 0.25)) = 0.04
        _RefractionStrength("Underwater Refraction Strength", Range(0.0, 0.04)) = 0.012
        _UseOpaqueRefraction("Use Opaque Texture Refraction (0 or 1)", Range(0.0, 1.0)) = 0.0

        [Header(Crisp Stylized Double Ring Contact Foam)]
        _FoamColor("Foam Color", Color) = (0.96, 0.99, 0.98, 1.0)
        _FoamWidth("Primary Crisp Line Width", Range(0.03, 0.60)) = 0.14
        _FoamSecondaryDist("Secondary Ripple Ring Distance", Range(0.15, 1.50)) = 0.48
        _FoamSecondaryWidth("Secondary Ring Thickness", Range(0.02, 0.25)) = 0.065
        _FoamNoiseScale("Foam Wave Undulation Scale", Range(0.10, 2.00)) = 0.42
        _FoamSpeed("Foam Pulse Speed", Range(0.0, 3.0)) = 0.95
        _FoamStrength("Foam Crispness", Range(0.0, 1.2)) = 0.95

        [Header(Soft Glowing Underwater Caustics)]
        _CausticsColor("Caustics Glow Tint", Color) = (0.80, 0.98, 0.95, 1.0)
        _CausticsScale("Caustics World Scale", Range(0.05, 1.2)) = 0.24
        _CausticsSpeed("Caustics Flow Speed", Range(0.0, 2.0)) = 0.55
        _CausticsStrength("Caustics Brightness", Range(0.0, 0.85)) = 0.34

        [Header(Baked Depth Fallback and Shadows)]
        _WaterDepthMap("Baked Depth Map (Optional)", 2D) = "white" {}
        _UseBakedDepthMap("Use Baked Depth Map (0=SceneDepth, 1=Baked)", Range(0.0, 1.0)) = 0.0
        _TerrainBounds("Terrain XZ Bounds (minX, minZ, sizeX, sizeZ)", Vector) = (-180.0, -180.0, 360.0, 360.0)
        _ShadowStrength("Directional Shadow Reception", Range(0.0, 0.85)) = 0.35

        [Header(3D Waves Surface Ripples and Crisp Sparkles)]
        _WaveAmp("3D Vertex Wave Amplitude", Range(0.0, 0.25)) = 0.06
        _WaveFreq("3D Vertex Wave Frequency", Range(0.05, 1.5)) = 0.28
        _WaveSpeed("3D Vertex Wave Speed", Range(0.0, 3.0)) = 1.35
        _RippleScale("Surface Ripple Scale", Range(0.05, 1.5)) = 0.22
        _RippleSpeed("Surface Ripple Flow Speed", Range(0.0, 2.0)) = 0.65
        _NormalStrength("Ripple Normal Strength", Range(0.0, 0.25)) = 0.18
        _FresnelPower("Fresnel Exponent", Range(4.0, 10.0)) = 4.6
        _FresnelStrength("Fresnel Strength", Range(0.0, 0.45)) = 0.22
        _SpecColor("Sun Specular Tint", Color) = (0.98, 1.00, 0.96, 1.0)
        _SpecPower("Sun Specular Tightness", Range(24.0, 256.0)) = 96.0
        _SpecStrength("Sun Specular Strength", Range(0.0, 1.0)) = 0.32
        _SparkleScale("Crisp Sparkle Dot Density", Range(0.2, 3.0)) = 0.68
        _SparkleSpeed("Sparkle Twinkle Speed", Range(0.0, 4.0)) = 1.85
        _SparkleStrength("Sparkle Brightness", Range(0.0, 1.5)) = 0.92
    }

    SubShader
    {
        Tags
        {
            "RenderPipeline" = "UniversalPipeline"
            "RenderType" = "Transparent"
            "Queue" = "Transparent"
            "IgnoreProjector" = "True"
        }
        LOD 200

        Pass
        {
            Name "UniversalForward"
            Tags { "LightMode" = "UniversalForward" }
            Cull Back
            ZWrite Off
            Blend SrcAlpha OneMinusSrcAlpha

            HLSLPROGRAM
            #pragma target 3.0
            #pragma vertex Vert
            #pragma fragment Frag
            #pragma multi_compile_instancing
            #pragma multi_compile_fog
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE _MAIN_LIGHT_SHADOWS_SCREEN
            #pragma multi_compile_fragment _ _SHADOWS_SOFT

            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareOpaqueTexture.hlsl"

            TEXTURE2D(_WaterDepthMap);
            SAMPLER(sampler_WaterDepthMap);

            CBUFFER_START(UnityPerMaterial)
                float4 _WaterDepthMap_ST;
                float4 _TerrainBounds;
                float _UseBakedDepthMap;
                float _ShadowStrength;
                half4 _ShallowColor;
                half4 _MidColor;
                half4 _DeepColor;
                half4 _SkyTint;
                float _MaxDepth;
                float _MinOpacity;
                float _MaxOpacity;
                float _ShoreFeather;
                float _RefractionStrength;
                float _UseOpaqueRefraction;

                half4 _FoamColor;
                float _FoamWidth;
                float _FoamSecondaryDist;
                float _FoamSecondaryWidth;
                float _FoamNoiseScale;
                float _FoamSpeed;
                float _FoamStrength;

                half4 _CausticsColor;
                float _CausticsScale;
                float _CausticsSpeed;
                float _CausticsStrength;

                float _WaveAmp;
                float _WaveFreq;
                float _WaveSpeed;
                float _RippleScale;
                float _RippleSpeed;
                float _NormalStrength;
                float _FresnelPower;
                float _FresnelStrength;
                half4 _SpecColor;
                float _SpecPower;
                float _SpecStrength;
                float _SparkleScale;
                float _SparkleSpeed;
                float _SparkleStrength;
            CBUFFER_END

            float _GlobalWindTime;
            float _GlobalWindScale;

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
                float3 posWS      : TEXCOORD0;
                float3 normalWS   : TEXCOORD1;
                half   fogFactor  : TEXCOORD2;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            float Hash12(float2 p)
            {
                float3 p3 = frac(float3(p.xyx) * 0.1031);
                p3 += dot(p3, p3.yzx + 33.33);
                return frac((p3.x + p3.y) * p3.z);
            }

            float2 Hash22(float2 p)
            {
                float3 p3 = frac(float3(p.xyx) * float3(0.1031, 0.1030, 0.0973));
                p3 += dot(p3, p3.yzx + 33.33);
                return frac((p3.xx + p3.yz) * p3.zy);
            }

            float SmoothNoise(float2 p)
            {
                float2 i = floor(p);
                float2 f = frac(p);
                float2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
                float a = Hash12(i + float2(0.0, 0.0));
                float b = Hash12(i + float2(1.0, 0.0));
                float c = Hash12(i + float2(0.0, 1.0));
                float d = Hash12(i + float2(1.0, 1.0));
                return lerp(lerp(a, b, u.x), lerp(c, d, u.x), u.y);
            }

            float WaveHeight(float2 xz, float t)
            {
                float2 uv1 = xz * _RippleScale + float2(t * 0.58, t * 0.32);
                float2 uv2 = xz * (_RippleScale * 1.75) + float2(-t * 0.42, t * 0.48) + float2(11.3, 7.1);
                float2 uv3 = xz * (_RippleScale * 3.10) + float2(t * 0.26, -t * 0.54) + float2(23.7, 19.4);
                return SmoothNoise(uv1) * 0.55 + SmoothNoise(uv2) * 0.30 + SmoothNoise(uv3) * 0.15;
            }

            // Soft luminous underwater caustic webs (delicate glowing filaments, zero noisy marbled ribbons)
            float SoftGlowingCaustics(float2 xz, float t)
            {
                float2 p = xz * _CausticsScale;
                float2 warp = float2(
                    SmoothNoise(p * 0.72 + float2(t * 0.32, -t * 0.22)),
                    SmoothNoise(p * 0.72 + float2(-t * 0.26, t * 0.30) + float2(5.2, 1.3))
                );
                float2 q = p + (warp - 0.5) * 1.15;
                float a = SmoothNoise(q * 1.35 + float2(t * 0.38, t * 0.18));
                float b = SmoothNoise(q * 1.95 - float2(t * 0.28, -t * 0.34) + float2(9.7, 4.1));
                float ridgeA = 1.0 - abs(a * 2.0 - 1.0);
                float ridgeB = 1.0 - abs(b * 2.0 - 1.0);
                float web = pow(saturate(ridgeA * ridgeB * 1.28), 3.4);
                return smoothstep(0.18, 0.88, web);
            }

            // Varied crisp twinkling pinpoint & 4-point-star sparkle motes (fwidth pixel-aware for Close-Up & Ortho parity)
            float CrispSparkleDots(float2 xz, float t, float3 normalWS, float3 halfVec)
            {
                float glintAlign = pow(saturate(dot(normalWS, halfVec)), 4.0);
                float sparkleSum = 0.0;
                // Layer 1: primary crisp twinkling pinpoint & 4-point-star glints
                {
                    float2 p = xz * _SparkleScale;
                    float px = clamp(length(fwidth(p)), 0.004, 0.14);
                    float2 cell = floor(p);
                    float2 f = frac(p);
                    float2 rnd = Hash22(cell);
                    float rnd2 = Hash12(cell + float2(7.3, 19.1));
                    if (rnd2 > 0.62)
                    {
                        float2 center = 0.16 + 0.68 * rnd + 0.05 * float2(sin(t * 0.8 + rnd.x * 6.28), cos(t * 0.7 + rnd.y * 6.28));
                        float2 delta = f - center;
                        float d = length(delta);
                        float phase = sin(t * _SparkleSpeed + rnd.x * 23.1 + rnd.y * 37.9);
                        float twinkle = smoothstep(0.20, 0.92, pow(saturate(phase * 0.5 + 0.5), 1.8));
                        float sizeJitter = lerp(0.75, 1.35, frac(rnd2 * 13.7));
                        float radius = max(lerp(0.022, 0.052, twinkle) * sizeJitter, px * lerp(0.95, 1.45, twinkle));
                        radius = min(radius, 0.19);
                        float core = 1.0 - smoothstep(radius * 0.30, radius, d);
                        // Delicate 4-point star flare on brighter motes (never oversized cartoon pixel crosses)
                        float armW = max(radius * 0.28, px * 0.42);
                        float armL = min(radius * 1.65, 0.18);
                        float starX = (1.0 - smoothstep(armW * 0.25, armW, abs(delta.y))) * (1.0 - smoothstep(armL * 0.20, armL, abs(delta.x)));
                        float starY = (1.0 - smoothstep(armW * 0.25, armW, abs(delta.x))) * (1.0 - smoothstep(armL * 0.20, armL, abs(delta.y)));
                        float star = max(starX, starY) * smoothstep(0.55, 0.96, twinkle);
                        sparkleSum += saturate(core + star * 0.36) * twinkle;
                    }
                }
                // Layer 2: finer scattered micro-pinpoints on a rotated offset grid (attenuates cleanly in far Ortho)
                {
                    float2 p2 = float2(xz.x * 0.8 - xz.y * 0.6, xz.x * 0.6 + xz.y * 0.8) * (_SparkleScale * 1.55) + float2(13.7, 29.3);
                    float px2 = clamp(length(fwidth(p2)), 0.004, 0.14);
                    float layer2Fade = smoothstep(0.14, 0.05, px2);
                    float2 cell = floor(p2);
                    float2 f = frac(p2);
                    float2 rnd = Hash22(cell + float2(41.2, 11.8));
                    float rnd2 = Hash12(cell + float2(17.9, 53.4));
                    if (rnd2 > 0.68 && layer2Fade > 0.01)
                    {
                        float2 center = 0.18 + 0.64 * rnd;
                        float d = length(f - center);
                        float phase = sin(t * (_SparkleSpeed * 1.35) + rnd.x * 41.7 + rnd.y * 19.3);
                        float twinkle = smoothstep(0.28, 0.94, pow(saturate(phase * 0.5 + 0.5), 2.0));
                        float radius = max(lerp(0.016, 0.036, twinkle), px2 * lerp(0.75, 1.10, twinkle));
                        radius = min(radius, 0.15);
                        sparkleSum += (1.0 - smoothstep(radius * 0.25, radius, d)) * twinkle * 0.88 * layer2Fade;
                    }
                }
                return saturate(sparkleSum) * lerp(0.78, 1.35, glintAlign);
            }

            Varyings Vert(Attributes IN)
            {
                Varyings OUT = (Varyings)0;
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_TRANSFER_INSTANCE_ID(IN, OUT);

                float3 posWS = TransformObjectToWorld(IN.positionOS.xyz);
                float windScale = (_GlobalWindScale > 0.00001) ? _GlobalWindScale : 1.0;
                float rawTime   = (_GlobalWindTime > 0.0 ? _GlobalWindTime : _Time.y) * windScale;

                // Gentle 3D vertex wave undulation (visible on subdivided water planes)
                float wt = rawTime * _WaveSpeed;
                float w1 = sin(posWS.x * _WaveFreq + posWS.z * (_WaveFreq * 0.72) + wt);
                float w2 = cos(posWS.x * (_WaveFreq * 0.65) - posWS.z * (_WaveFreq * 1.15) + wt * 0.82);
                posWS.y += (w1 * 0.6 + w2 * 0.4) * _WaveAmp;

                OUT.posWS      = posWS;
                OUT.positionCS = TransformWorldToHClip(posWS);
                OUT.normalWS   = TransformObjectToWorldNormal(IN.normalOS);
                OUT.fogFactor  = ComputeFogFactor(OUT.positionCS.z);
                return OUT;
            }

            half4 Frag(Varyings IN) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(IN);

                float windScale = (_GlobalWindScale > 0.00001) ? _GlobalWindScale : 1.0;
                float rawTime   = (_GlobalWindTime > 0.0 ? _GlobalWindTime : _Time.y) * windScale;

                float3 viewDirWS = GetWorldSpaceNormalizeViewDir(IN.posWS);

                // 1. Ortho + Perspective safe scene-depth calculation (unity_OrthoParams.w)
                float2 screenUV = GetNormalizedScreenSpaceUV(IN.positionCS);
                float rawSceneDepth = SampleSceneDepth(screenUV);
                #if UNITY_REVERSED_Z
                    bool isSky = (rawSceneDepth <= 0.0001);
                    float orthoScene = 1.0 - rawSceneDepth;
                    float orthoFrag  = 1.0 - IN.positionCS.z;
                #else
                    bool isSky = (rawSceneDepth >= 0.9999);
                    float orthoScene = rawSceneDepth;
                    float orthoFrag  = IN.positionCS.z;
                #endif

                float sceneWaterDepth = _MaxDepth;
                if (!isSky)
                {
                    float sceneEye = (unity_OrthoParams.w > 0.5)
                        ? lerp(_ProjectionParams.y, _ProjectionParams.z, orthoScene)
                        : LinearEyeDepth(rawSceneDepth, _ZBufferParams);
                    float fragEye = (unity_OrthoParams.w > 0.5)
                        ? lerp(_ProjectionParams.y, _ProjectionParams.z, orthoFrag)
                        : LinearEyeDepth(IN.positionCS.z, _ZBufferParams);
                    float rayDelta = max(0.0, sceneEye - fragEye);
                    sceneWaterDepth = rayDelta * max(0.40, abs(viewDirWS.y));
                }

                float waterDepth = sceneWaterDepth;
                if (_UseBakedDepthMap > 0.5)
                {
                    float2 depthUV = saturate((IN.posWS.xz - _TerrainBounds.xy) / max(float2(1.0, 1.0), _TerrainBounds.zw));
                    float bakedDepth = SAMPLE_TEXTURE2D(_WaterDepthMap, sampler_WaterDepthMap, depthUV).r * _MaxDepth;
                    // Combine baked terrain depth with live scene object depth so bridge pilings & rocks ALWAYS trigger contact foam
                    waterDepth = min(bakedDepth, sceneWaterDepth);
                }

                float depthT = saturate(waterDepth / max(0.1, _MaxDepth));

                // 2. Smooth 3-octave flowing liquid wave normals
                float tRipple = rawTime * _RippleSpeed;
                float eps = 0.26;
                float hC = WaveHeight(IN.posWS.xz, tRipple);
                float hX = WaveHeight(IN.posWS.xz + float2(eps, 0.0), tRipple);
                float hZ = WaveHeight(IN.posWS.xz + float2(0.0, eps), tRipple);
                float2 grad = float2(hC - hX, hC - hZ) * (_NormalStrength * 3.8);
                float3 normalWS = normalize(float3(grad.x, 1.0, grad.y));

                // 3. Luminous 3-stop crystal water color
                float smoothDepth = smoothstep(0.0, 1.0, depthT);
                half3 waterTint = (smoothDepth < 0.45)
                    ? lerp(_ShallowColor.rgb, _MidColor.rgb, (half)(smoothDepth / 0.45))
                    : lerp(_MidColor.rgb, _DeepColor.rgb, (half)((smoothDepth - 0.45) / 0.55));

                float4 shadowCoord = TransformWorldToShadowCoord(IN.posWS);
                Light mainLight = GetMainLight(shadowCoord);
                float NdotL = saturate(dot(normalWS, mainLight.direction));
                half shadowMod = lerp(1.0h, (half)mainLight.shadowAttenuation, (half)_ShadowStrength);
                half3 lightFactor = lerp(half3(0.88h, 0.91h, 0.93h), half3(1.08h, 1.08h, 1.05h), (half)NdotL) * shadowMod;
                waterTint *= lightFactor;

                // Optional crystal-clear underwater refraction via _CameraOpaqueTexture
                half3 waterCol = waterTint;
                float baseAlpha = lerp(_MinOpacity, _MaxOpacity, pow(depthT, 0.80));
                if (_UseOpaqueRefraction > 0.5 && !isSky)
                {
                    float2 refractOff = normalWS.xz * _RefractionStrength * saturate(waterDepth * 0.6);
                    float2 refrUV = clamp(screenUV + refractOff, 0.002, 0.998);
                    half3 sceneCol = SampleSceneColor(refrUV);
                    // Tint underwater bed cleanly without muddying it
                    half3 refractedBed = sceneCol * lerp(half3(0.92h, 0.98h, 0.97h), _ShallowColor.rgb * 1.15h, (half)(depthT * 0.55));
                    waterCol = lerp(refractedBed, waterTint, (half)baseAlpha);
                    baseAlpha = 1.0;
                }

                // 4. Soft glowing underwater caustics projected onto refracted bed (toned down in wide Ortho Iso view)
                float tCaust = rawTime * _CausticsSpeed;
                float2 bedXZ = IN.posWS.xz + normalWS.xz * saturate(waterDepth * 0.45) * 0.65;
                float caust = SoftGlowingCaustics(bedXZ, tCaust);
                float caustOrthoAtten = lerp(1.0, 0.28, step(0.5, unity_OrthoParams.w));
                float caustMask = (1.0 - smoothstep(0.15, 0.80, depthT)) * smoothstep(0.06, 0.32, waterDepth) * caustOrthoAtten;
                waterCol += _CausticsColor.rgb * (half)(caust * caustMask * _CausticsStrength);

                // 5. Organic soft-feathered stylized double-ring shoreline & object contact foam
                float tFoam = rawTime * _FoamSpeed;
                float orthoFoamScale = lerp(1.0, 0.72, step(0.5, unity_OrthoParams.w));
                float foamW = _FoamWidth * orthoFoamScale;
                float secDist = _FoamSecondaryDist * orthoFoamScale;
                float secW = _FoamSecondaryWidth * orthoFoamScale;

                float foamNoise1 = SmoothNoise(IN.posWS.xz * _FoamNoiseScale + float2(tFoam * 0.42, -tFoam * 0.30));
                float foamNoise2 = SmoothNoise(IN.posWS.xz * (_FoamNoiseScale * 2.35) - float2(tFoam * 0.28, tFoam * 0.36) + float2(7.1, 13.4));
                float shoreUndulate = ((foamNoise1 * 0.65 + foamNoise2 * 0.35) - 0.5) * (foamW * 0.85);
                float dFoam = max(0.0, waterDepth + shoreUndulate);

                // Ring 1: soft feathered organic shoreline/object foam with natural lacy breakup (never a hard jagged polygon sticker)
                float primaryBreakup = lerp(0.55, 1.0, smoothstep(0.22, 0.78, foamNoise2));
                float primaryRing = (1.0 - smoothstep(foamW * 0.22, foamW * 1.05, dFoam))
                                  * smoothstep(0.0, 0.014, waterDepth)
                                  * primaryBreakup;

                // Ring 2: delicate broken concentric ripple ring gently pulsing outward from shore/objects
                float pulse = sin(tFoam * 1.8 + SmoothNoise(IN.posWS.xz * (_FoamNoiseScale * 0.65)) * 2.5) * (secDist * 0.14);
                float secTarget = secDist + pulse;
                float secDelta = abs(dFoam - secTarget);
                float secBreakup = lerp(0.32, 0.92, smoothstep(0.24, 0.68, SmoothNoise(IN.posWS.xz * (_FoamNoiseScale * 1.7) - float2(tFoam * 0.25, tFoam * 0.35))));
                float secondaryRing = (1.0 - smoothstep(secW * 0.22, secW * 0.98, secDelta))
                                    * smoothstep(0.06, 0.18, waterDepth)
                                    * secBreakup * 0.62;

                float foamMask = saturate(max(primaryRing, secondaryRing) * _FoamStrength);

                // 6. High-exponent Ortho-safe Fresnel + sun glint + varied crisp twinkling sparkle motes
                float NdotV = saturate(dot(normalWS, viewDirWS));
                float fresnel = pow(1.0 - NdotV, _FresnelPower) * _FresnelStrength;
                fresnel *= lerp(1.0, 0.50, step(0.5, unity_OrthoParams.w));
                waterCol = lerp(waterCol, _SkyTint.rgb, (half)saturate(fresnel * smoothstep(0.04, 0.30, waterDepth)));

                float3 halfVec = normalize(mainLight.direction + viewDirWS);
                float spec = pow(saturate(dot(normalWS, halfVec)), _SpecPower) * _SpecStrength * mainLight.shadowAttenuation;
                waterCol += _SpecColor.rgb * (half)spec * (half3)mainLight.color;

                float sparkles = CrispSparkleDots(IN.posWS.xz, rawTime, normalWS, halfVec) * _SparkleStrength * smoothstep(0.06, 0.26, waterDepth) * lerp(0.55, 1.0, mainLight.shadowAttenuation);
                waterCol += half3(1.35h, 1.40h, 1.42h) * (half)sparkles;

                // Crisp white stylized foam on top
                waterCol = lerp(waterCol, _FoamColor.rgb, (half)foamMask);

                // 7. Crystal-clear alpha + crisp contact foam visibility
                float shoreFeather = smoothstep(0.0, max(0.01, _ShoreFeather), waterDepth);
                float finalAlpha = saturate(max(baseAlpha * shoreFeather, max(foamMask * 0.94, sparkles * 0.95)));

                waterCol = MixFog(waterCol, IN.fogFactor);
                return half4(waterCol, (half)finalAlpha);
            }
            ENDHLSL
        }
    }
}

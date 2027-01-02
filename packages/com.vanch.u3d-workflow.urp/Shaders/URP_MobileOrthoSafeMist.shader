Shader "UnityAgentWorkflow/URP_MobileOrthoSafeMist"
{
    // Unity 6 URP 17+ Mobile GPU-Instanced Procedural Drifting Mist (Ortho + Perspective Safe)
    // - Zero texture memory, domain-warped swirling mist clouds, deterministic _GlobalWindTime support
    // - Soft scene-depth intersection fade branching explicitly on unity_OrthoParams.w
    //   (prevents blown-out white glare in Orthographic isometric cameras!)
    Properties
    {
        _BaseColor("Mist Core Color", Color) = (0.90, 0.96, 0.95, 0.52)
        _RimTint("Sunlit Wisp Tint", Color) = (1.00, 0.93, 0.84, 1.0)
        _CloudScale("Cloud Noise Scale", Range(0.5, 6.0)) = 2.4
        _DriftSpeed("Mist Drift Speed", Range(0.0, 0.5)) = 0.065
        _SwirlStrength("Swirl Curl Strength", Range(0.0, 1.5)) = 0.45
        _Softness("Edge Feather Softness", Range(0.05, 0.5)) = 0.22
        _Density("Mist Density Multiplier", Range(0.0, 2.0)) = 1.0
        _CoreFill("Central Radial Core Fill", Range(0.0, 1.0)) = 0.35
    }

    SubShader
    {
        Tags
        {
            "RenderPipeline" = "UniversalPipeline"
            "RenderType" = "Transparent"
            "Queue" = "Transparent+5"
            "IgnoreProjector" = "True"
        }
        LOD 150

        Pass
        {
            Name "UniversalForward"
            Tags { "LightMode" = "UniversalForward" }
            Cull Off
            ZWrite Off
            Blend SrcAlpha OneMinusSrcAlpha

            HLSLPROGRAM
            #pragma target 3.0
            #pragma vertex Vert
            #pragma fragment Frag
            #pragma multi_compile_instancing
            #pragma multi_compile_fog

            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"

            CBUFFER_START(UnityPerMaterial)
                half4 _BaseColor;
                half4 _RimTint;
                float _CloudScale;
                float _DriftSpeed;
                float _SwirlStrength;
                float _Softness;
                float _Density;
                float _CoreFill;
            CBUFFER_END

            float _GlobalWindTime;
            float _GlobalWindScale;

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
                float3 posWS      : TEXCOORD1;
                half   fogFactor  : TEXCOORD2;
                float2 seedOff    : TEXCOORD3;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            float Hash12(float2 p)
            {
                float3 p3 = frac(float3(p.xyx) * 0.1031);
                p3 += dot(p3, p3.yzx + 33.33);
                return frac((p3.x + p3.y) * p3.z);
            }

            float ValueNoise(float2 p)
            {
                float2 i = floor(p);
                float2 f = frac(p);
                float2 u = f * f * (3.0 - 2.0 * f);
                float a = Hash12(i + float2(0.0, 0.0));
                float b = Hash12(i + float2(1.0, 0.0));
                float c = Hash12(i + float2(0.0, 1.0));
                float d = Hash12(i + float2(1.0, 1.0));
                return lerp(lerp(a, b, u.x), lerp(c, d, u.x), u.y);
            }

            float Fbm3(float2 p)
            {
                float v = 0.0;
                v += 0.54 * ValueNoise(p);
                v += 0.30 * ValueNoise(p * 2.07 + float2(17.3, 9.2));
                v += 0.16 * ValueNoise(p * 4.13 + float2(31.7, 43.1));
                return v;
            }

            Varyings Vert(Attributes IN)
            {
                Varyings OUT = (Varyings)0;
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_TRANSFER_INSTANCE_ID(IN, OUT);
                VertexPositionInputs posIn = GetVertexPositionInputs(IN.positionOS.xyz);
                OUT.positionCS = posIn.positionCS;
                OUT.posWS      = posIn.positionWS;
                OUT.uv         = IN.uv;
                OUT.fogFactor  = ComputeFogFactor(posIn.positionCS.z);
                float3 org = GetObjectToWorldMatrix()._m03_m13_m23;
                OUT.seedOff = float2(Hash12(org.xz * 0.17 + 1.3), Hash12(org.zx * 0.23 + 7.9)) * 13.0;
                return OUT;
            }

            half4 Frag(Varyings IN) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(IN);

                float2 centered = IN.uv - 0.5;
                float dist = length(centered) * 2.0;
                if (dist >= 1.0) discard;

                // Strict unwarped UV perimeter + outer radial guard so alpha ALWAYS reaches 0.0
                // well inside the quad bounds (zero visible rectangular quad borders in Ortho/Persp)
                float uvFadeX = smoothstep(0.0, 0.24, IN.uv.x) * smoothstep(0.0, 0.24, 1.0 - IN.uv.x);
                float uvFadeY = smoothstep(0.0, 0.24, IN.uv.y) * smoothstep(0.0, 0.24, 1.0 - IN.uv.y);
                float outerCircleGuard = 1.0 - smoothstep(0.52, 0.94, dist);
                float borderGuard = uvFadeX * uvFadeY * outerCircleGuard;

                float windScale = (_GlobalWindScale > 0.00001) ? _GlobalWindScale : 1.0;
                float t = (_GlobalWindTime > 0.0 ? _GlobalWindTime : _Time.y) * _DriftSpeed * windScale;

                float warpN = Fbm3(centered * 3.2 + IN.seedOff + float2(t * 0.4, -t * 0.3));
                float warpDist = dist + (warpN - 0.5) * 0.42;
                float radial = 1.0 - smoothstep(max(0.05, 0.88 - _Softness * 1.8), 0.96, warpDist);
                radial = radial * radial * (3.0 - 2.0 * radial) * borderGuard;

                float ang = (1.0 - dist) * _SwirlStrength + t * 0.35;
                float sa, ca;
                sincos(ang, sa, ca);
                float2 swirled = float2(centered.x * ca - centered.y * sa, centered.x * sa + centered.y * ca);

                float2 uvA = swirled * _CloudScale + IN.seedOff + float2(t * 0.85, t * 0.42);
                float2 uvB = swirled * (_CloudScale * 1.85) - IN.seedOff * 0.7 + float2(-t * 0.55, t * 0.72);
                float cloudA = Fbm3(uvA);
                float cloudB = Fbm3(uvB);
                float wispy  = smoothstep(0.32, 0.84, cloudA * 0.58 + cloudB * 0.42);

                float mask = radial * lerp(wispy, max(wispy, radial * 0.55), _CoreFill);

                // Ortho-safe scene-depth intersection fade (Game View Ortho + Scene View Perspective)
                float2 screenUV = GetNormalizedScreenSpaceUV(IN.positionCS);
                float rawSceneDepth = SampleSceneDepth(screenUV);
                float softFade = 1.0;
                if (rawSceneDepth > 0.0001 && rawSceneDepth < 0.9999)
                {
                    #if UNITY_REVERSED_Z
                        float orthoScene = 1.0 - rawSceneDepth;
                        float orthoFrag  = 1.0 - IN.positionCS.z;
                    #else
                        float orthoScene = rawSceneDepth;
                        float orthoFrag  = IN.positionCS.z;
                    #endif
                    float sceneEye = (unity_OrthoParams.w > 0.5)
                        ? lerp(_ProjectionParams.y, _ProjectionParams.z, orthoScene)
                        : LinearEyeDepth(rawSceneDepth, _ZBufferParams);
                    float fragEye = (unity_OrthoParams.w > 0.5)
                        ? lerp(_ProjectionParams.y, _ProjectionParams.z, orthoFrag)
                        : LinearEyeDepth(IN.positionCS.z, _ZBufferParams);
                    softFade = saturate((sceneEye - fragEye) / 2.6);
                }

                float3 viewDirWS = GetWorldSpaceNormalizeViewDir(IN.posWS);
                float angleFade = smoothstep(0.06, 0.32, abs(viewDirWS.y));

                half alpha = saturate((half)(mask * _Density * softFade * angleFade) * _BaseColor.a);
                alpha = min(alpha, 0.42h);

                half3 col = lerp(_BaseColor.rgb, _BaseColor.rgb * _RimTint.rgb, saturate((half)cloudA * 0.55h));
                col = MixFog(col, IN.fogFactor);
                return half4(col, alpha);
            }
            ENDHLSL
        }
    }
}

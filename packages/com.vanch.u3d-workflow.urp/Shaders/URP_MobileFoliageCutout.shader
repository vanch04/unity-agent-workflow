Shader "UnityAgentWorkflow/URP_MobileFoliageCutout"
{
    Properties
    {
        [MainTexture] _BaseMap("Foliage Cutout Atlas (RGBA)", 2D) = "white" {}
        [MainColor] _BaseColor("Tint Color", Color) = (1, 1, 1, 1)
        _BumpMap("Normal Map", 2D) = "bump" {}
        _BumpScale("Normal Scale", Range(0, 2)) = 0.75
        _Cutoff("Alpha Cutoff", Range(0.05, 0.95)) = 0.40
        _WrapLighting("Soft Wrap Lighting", Range(0.0, 0.8)) = 0.46
        _Translucency("Backlit Translucency", Range(0.0, 1.0)) = 0.42
        _TranslucencyColor("Translucency Tint", Color) = (1.0, 0.92, 0.86, 1.0)
        _InnerAOStrength("Vertex AO Strength", Range(0.0, 1.0)) = 0.65
        _WindStrength("Wind Flutter Amplitude", Range(0.0, 0.35)) = 0.04
        _WindSpeed("Wind Speed", Range(0.0, 5.0)) = 1.55
        [Header(World Space Painterly Variation)]
        _HueVarStrength("World Color Variation", Range(0.0, 1.0)) = 0.0
        _WarmCrownTint("Warm Sunlit Variation Tint", Color) = (1.0, 1.0, 1.0, 1.0)
        _CoolCrownTint("Cool Shaded Variation Tint", Color) = (1.0, 1.0, 1.0, 1.0)
        _TipSunTint("Dawn Crown Tip Highlight", Color) = (1.0, 1.0, 1.0, 1.0)
        _TipSunStrength("Crown Tip Highlight Strength", Range(0.0, 1.0)) = 0.0
    }

    SubShader
    {
        Tags
        {
            "RenderPipeline" = "UniversalPipeline"
            "RenderType" = "TransparentCutout"
            "Queue" = "AlphaTest"
        }

        HLSLINCLUDE
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"

        TEXTURE2D(_BaseMap);
        SAMPLER(sampler_BaseMap);
        TEXTURE2D(_BumpMap);
        SAMPLER(sampler_BumpMap);

        CBUFFER_START(UnityPerMaterial)
            float4 _BaseMap_ST;
            half4 _BaseColor;
            half4 _TranslucencyColor;
            half4 _WarmCrownTint;
            half4 _CoolCrownTint;
            half4 _TipSunTint;
            half _BumpScale;
            half _Cutoff;
            half _WrapLighting;
            half _Translucency;
            half _InnerAOStrength;
            half _WindStrength;
            half _WindSpeed;
            half _HueVarStrength;
            half _TipSunStrength;
        CBUFFER_END

        half FoliageHash12(float2 p)
        {
            float3 p3 = frac(float3(p.xyx) * 0.1031);
            p3 += dot(p3, p3.yzx + 33.33);
            return (half)frac((p3.x + p3.y) * p3.z);
        }

        half FoliageValueNoise(float2 p)
        {
            float2 i = floor(p);
            float2 f = frac(p);
            float2 u = f * f * (3.0 - 2.0 * f);
            half a = FoliageHash12(i + float2(0.0, 0.0));
            half b = FoliageHash12(i + float2(1.0, 0.0));
            half c = FoliageHash12(i + float2(0.0, 1.0));
            half d = FoliageHash12(i + float2(1.0, 1.0));
            return lerp(lerp(a, b, (half)u.x), lerp(c, d, (half)u.x), (half)u.y);
        }

        // Shared deterministic WorldClock uniforms (set _GlobalWindScale = 0.0001 for static QA captures)
        float _GlobalWindTime;
        float _GlobalWindScale;

        float3 ApplyFoliageWindWS(float3 posWS, half flutterMask)
        {
            float amp = _WindStrength * flutterMask * (_GlobalWindScale > 0.00001 ? _GlobalWindScale : 1.0);
            if (amp <= 1e-5) return posWS;
            float t = (_GlobalWindTime > 0.0 ? _GlobalWindTime : _Time.y) * _WindSpeed;
            float phase = posWS.x * 0.65 + posWS.z * 0.55 + posWS.y * 0.9;
            posWS.x += (sin(t + phase) + 0.35 * sin(t * 2.3 + phase * 1.7)) * amp;
            posWS.z += cos(t * 0.85 + phase * 1.15) * amp * 0.75;
            posWS.y += sin(t * 1.7 + phase) * amp * 0.25;
            return posWS;
        }
        ENDHLSL

        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            Cull Off
            ZWrite On

            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE _MAIN_LIGHT_SHADOWS_SCREEN
            #pragma multi_compile _ _SHADOWS_SOFT
            #pragma multi_compile_fog
            #pragma multi_compile_instancing

            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

            struct Attributes
            {
                float4 positionOS : POSITION;
                float3 normalOS   : NORMAL;
                float4 tangentOS  : TANGENT;
                float2 uv         : TEXCOORD0;
                half4  color      : COLOR;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float2 uv         : TEXCOORD0;
                float3 posWS      : TEXCOORD1;
                half3  normalWS   : TEXCOORD2;
                half3  tangentWS  : TEXCOORD3;
                half3  bitangentWS: TEXCOORD4;
                half4  color      : TEXCOORD5;
                half   fogFactor  : TEXCOORD6;
                half   instVar    : TEXCOORD7;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            Varyings vert(Attributes IN)
            {
                Varyings OUT;
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_TRANSFER_INSTANCE_ID(IN, OUT);
                float3 posWS = ApplyFoliageWindWS(TransformObjectToWorld(IN.positionOS.xyz), IN.color.a);
                VertexNormalInputs nrm = GetVertexNormalInputs(IN.normalOS, IN.tangentOS);
                OUT.posWS = posWS;
                OUT.positionCS = TransformWorldToHClip(posWS);
                OUT.uv = TRANSFORM_TEX(IN.uv, _BaseMap);
                OUT.normalWS = nrm.normalWS;
                OUT.tangentWS = nrm.tangentWS;
                OUT.bitangentWS = nrm.bitangentWS;
                OUT.color = IN.color;
                OUT.fogFactor = ComputeFogFactor(OUT.positionCS.z);

                // Per-instance + crown-scale world-position color variation (works both instanced & static-batched!)
                float3 objOrigin = GetObjectToWorldMatrix()._m03_m13_m23;
                half worldMacro = FoliageValueNoise(posWS.xz * 0.085 + float2(11.3, 27.9));
                half instHash = (abs(objOrigin.x) + abs(objOrigin.z) > 0.05)
                    ? FoliageHash12(floor(objOrigin.xz * 0.5) + float2(3.7, 9.1))
                    : worldMacro;
                OUT.instVar = lerp(worldMacro, instHash, 0.55h);
                return OUT;
            }

            half4 frag(Varyings IN, half facing : VFACE) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(IN);
                half4 tex = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, IN.uv);
                clip(tex.a - _Cutoff);

                half3 nTS = UnpackNormalScale(SAMPLE_TEXTURE2D(_BumpMap, sampler_BumpMap, IN.uv), _BumpScale);
                half faceSign = (facing < 0.0h) ? -1.0h : 1.0h;
                half3 sphN = normalize(IN.normalWS) * faceSign;
                half3 detailN = normalize(nTS.x * IN.tangentWS + nTS.y * IN.bitangentWS + nTS.z * sphN);
                half3 N = normalize(lerp(sphN, detailN, 0.35h));
                // Keep low-lying double-sided shrub/fern cards from lighting pitch-black when angled downward
                if (N.y < 0.10h)
                {
                    N = normalize(lerp(N, half3(0.0h, 1.0h, 0.0h), 0.38h));
                }

                // Floor vertex AO so bush/fern bases never crush to charcoal black
                half3 aoTint = max(lerp(half3(1.0h, 1.0h, 1.0h), IN.color.rgb, _InnerAOStrength), half3(0.48h, 0.50h, 0.46h));
                half3 albedo = tex.rgb * _BaseColor.rgb * aoTint;

                // Subtle painterly per-tree / world-space hue & value variation (zero extra tris!)
                if (_HueVarStrength > 0.001h)
                {
                    half3 varTint = lerp(_CoolCrownTint.rgb, _WarmCrownTint.rgb, IN.instVar);
                    albedo *= lerp(half3(1.0h, 1.0h, 1.0h), varTint, _HueVarStrength);
                }

                float4 shadowCoord = TransformWorldToShadowCoord(IN.posWS);
                Light mainLight = GetMainLight(shadowCoord);
                half3 L = normalize(mainLight.direction);
                half3 V = normalize(GetWorldSpaceViewDir(IN.posWS));

                half wrapped = saturate((dot(N, L) + _WrapLighting) / (1.0h + _WrapLighting));
                half atten = lerp(0.45h, 1.0h, mainLight.shadowAttenuation) * mainLight.distanceAttenuation;
                half3 direct = mainLight.color * (wrapped * atten);

                // Sunlit upper/outer crown tip morning highlight (luminous painterly dawn leaf & blossom rims!)
                if (_TipSunStrength > 0.001h)
                {
                    half outerMask = saturate(dot(IN.color.rgb, half3(0.33h, 0.34h, 0.33h)));
                    half topMask = saturate(sphN.y * 0.55h + 0.45h) * saturate(dot(sphN, L) * 0.5h + 0.5h);
                    half tipFactor = smoothstep(0.32h, 0.85h, outerMask * topMask) * atten * _TipSunStrength;
                    albedo = lerp(albedo, albedo * _TipSunTint.rgb, tipFactor);
                }

                half backLit = pow(saturate(dot(V, -L) * 0.5h + 0.5h), 2.5h) * saturate(0.45h + 0.55h * atten);
                half3 trans = mainLight.color * _TranslucencyColor.rgb * (backLit * _Translucency);
                half3 skyFill = max(SampleSH(half3(0.0h, 1.0h, 0.0h)) * 0.42h, half3(0.12h, 0.14h, 0.12h));
                half3 ambient = max(SampleSH(N) * 0.92h, skyFill);

                half3 col = MixFog(albedo * (direct + ambient + trans), IN.fogFactor);
                return half4(col, 1.0h);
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
            #pragma vertex vertShadow
            #pragma fragment fragShadow
            #pragma multi_compile_instancing
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Shadows.hlsl"

            float3 _LightDirection;

            struct AttrS { float4 positionOS : POSITION; float3 normalOS : NORMAL; float2 uv : TEXCOORD0; half4 color : COLOR; UNITY_VERTEX_INPUT_INSTANCE_ID };
            struct VaryS { float4 positionCS : SV_POSITION; float2 uv : TEXCOORD0; UNITY_VERTEX_INPUT_INSTANCE_ID };

            VaryS vertShadow(AttrS IN)
            {
                VaryS OUT;
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_TRANSFER_INSTANCE_ID(IN, OUT);
                float3 posWS = ApplyFoliageWindWS(TransformObjectToWorld(IN.positionOS.xyz), IN.color.a);
                float3 normalWS = TransformObjectToWorldNormal(IN.normalOS);
                OUT.positionCS = TransformWorldToHClip(ApplyShadowBias(posWS, normalWS, _LightDirection));
                #if UNITY_REVERSED_Z
                    OUT.positionCS.z = min(OUT.positionCS.z, UNITY_NEAR_CLIP_VALUE);
                #else
                    OUT.positionCS.z = max(OUT.positionCS.z, UNITY_NEAR_CLIP_VALUE);
                #endif
                OUT.uv = TRANSFORM_TEX(IN.uv, _BaseMap);
                return OUT;
            }

            half4 fragShadow(VaryS IN) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(IN);
                clip(SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, IN.uv).a - _Cutoff);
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
            #pragma vertex vertDepth
            #pragma fragment fragDepth
            #pragma multi_compile_instancing

            struct AttrD { float4 positionOS : POSITION; float2 uv : TEXCOORD0; half4 color : COLOR; UNITY_VERTEX_INPUT_INSTANCE_ID };
            struct VaryD { float4 positionCS : SV_POSITION; float2 uv : TEXCOORD0; UNITY_VERTEX_INPUT_INSTANCE_ID };

            VaryD vertDepth(AttrD IN)
            {
                VaryD OUT;
                UNITY_SETUP_INSTANCE_ID(IN);
                UNITY_TRANSFER_INSTANCE_ID(IN, OUT);
                OUT.positionCS = TransformWorldToHClip(ApplyFoliageWindWS(TransformObjectToWorld(IN.positionOS.xyz), IN.color.a));
                OUT.uv = TRANSFORM_TEX(IN.uv, _BaseMap);
                return OUT;
            }

            half fragDepth(VaryD IN) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(IN);
                clip(SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, IN.uv).a - _Cutoff);
                return 0;
            }
            ENDHLSL
        }
    }
    FallBack "Hidden/Universal Render Pipeline/FallbackError"
}

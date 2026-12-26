Shader "Custom/BIRP_MobileTerrainAntiTile"
{
    // Unity 6 Built-in Render Pipeline (BIRP) Mobile 1-Pass 4-Layer Anti-Tile Terrain Shader (u3d-terrain-craft / L-TER-05)
    // BIRP port of URP_MobileTerrainAntiTile.shader:
    //   - Heitz-Neyret Hex-Grid Stochastic Sampling (random offset + rotation + exact ddx/ddy gradients
    //     + tangent-normal counter-rotation) destroys visible texture grids on wide terrains.
    //   - Zero-texture World-Space Macro Painterly Warm/Cool Tint Modulation adds sunlit organic depth.
    //   - Full Unity Terrain GPU Instancing (drawInstanced=true) + BIRP Soft Shadows + 1-pass <= 4 layers.
    Properties
    {
        // Anti-Tiling & Stylized Macro Modulation Controls
        _AntiTileStrength("Anti-Tile Stochastic Blend", Range(0.0, 1.0)) = 1.0
        _HexGridScale("Hex Cell Scale", Range(0.25, 2.0)) = 0.72
        _HexRotateAmount("Hex Random Rotation", Range(0.0, 1.0)) = 0.85
        _MacroTintStrength("Macro Painterly Tint Strength", Range(0.0, 1.0)) = 0.65
        _MacroScale1("Macro Noise Scale Large (1/m)", Range(0.005, 0.1)) = 0.025
        _MacroScale2("Macro Noise Scale Medium (1/m)", Range(0.01, 0.2)) = 0.065
        _MacroWarmTint("Macro Sunlit Warm Tint", Color) = (1.08, 1.05, 0.93, 1)
        _MacroCoolTint("Macro Shaded Cool Tint", Color) = (0.86, 0.94, 0.90, 1)
        _Layer2Tint("Layer 2 Moss Contact AO Tint", Color) = (0.76, 0.84, 0.68, 1)

        // Set automatically by Unity Terrain engine
        [HideInInspector] _Control("Control (RGBA)", 2D) = "red" {}
        [HideInInspector] _Splat3("Layer 3 (A)", 2D) = "white" {}
        [HideInInspector] _Splat2("Layer 2 (B)", 2D) = "white" {}
        [HideInInspector] _Splat1("Layer 1 (G)", 2D) = "white" {}
        [HideInInspector] _Splat0("Layer 0 (R)", 2D) = "white" {}
        [HideInInspector] _Normal3("Normal 3 (A)", 2D) = "bump" {}
        [HideInInspector] _Normal2("Normal 2 (B)", 2D) = "bump" {}
        [HideInInspector] _Normal1("Normal 1 (G)", 2D) = "bump" {}
        [HideInInspector] _Normal0("Normal 0 (R)", 2D) = "bump" {}
        [HideInInspector] [Gamma] _Metallic0("Metallic 0", Range(0.0, 1.0)) = 0.0
        [HideInInspector] [Gamma] _Metallic1("Metallic 1", Range(0.0, 1.0)) = 0.0
        [HideInInspector] [Gamma] _Metallic2("Metallic 2", Range(0.0, 1.0)) = 0.0
        [HideInInspector] [Gamma] _Metallic3("Metallic 3", Range(0.0, 1.0)) = 0.0
        [HideInInspector] _Smoothness0("Smoothness 0", Range(0.0, 1.0)) = 0.08
        [HideInInspector] _Smoothness1("Smoothness 1", Range(0.0, 1.0)) = 0.08
        [HideInInspector] _Smoothness2("Smoothness 2", Range(0.0, 1.0)) = 0.08
        [HideInInspector] _Smoothness3("Smoothness 3", Range(0.0, 1.0)) = 0.08
        [HideInInspector] _MainTex("BaseMap (RGB)", 2D) = "white" {}
        [HideInInspector] _Color("Main Color", Color) = (1,1,1,1)
        [HideInInspector] _TerrainHolesTexture("Holes Map (RGB)", 2D) = "white" {}
    }

    SubShader
    {
        Tags
        {
            "Queue" = "Geometry-100"
            "RenderType" = "Opaque"
            "TerrainCompatible" = "True"
        }

        CGPROGRAM
        #pragma surface surf Standard vertex:AntiTileVert finalcolor:AntiTileFinalColor fullforwardshadows
        #pragma instancing_options assumeuniformscaling nomatrices nolightprobe nolightmap forwardadd
        #pragma multi_compile_fog
        #pragma multi_compile_local __ _ALPHATEST_ON
        #pragma multi_compile_local __ _NORMALMAP
        #pragma target 3.0

        #include "UnityPBSLighting.cginc"

        #if defined(SHADER_API_GLCORE) || defined(SHADER_API_GLES3) || defined(SHADER_API_GLES)
            #undef TERRAIN_USE_SEPARATE_VERTEX_SAMPLER
        #else
            #define TERRAIN_USE_SEPARATE_VERTEX_SAMPLER
        #endif

        struct Input
        {
            float4 tc;
            float3 worldPos;
            UNITY_FOG_COORDS(0)
        };

        sampler2D _Control;
        float4 _Control_ST;
        float4 _Control_TexelSize;
        sampler2D _Splat0, _Splat1, _Splat2, _Splat3;
        float4 _Splat0_ST, _Splat1_ST, _Splat2_ST, _Splat3_ST;

        #ifdef _NORMALMAP
            sampler2D _Normal0, _Normal1, _Normal2, _Normal3;
            float _NormalScale0, _NormalScale1, _NormalScale2, _NormalScale3;
        #endif

        half _Metallic0, _Metallic1, _Metallic2, _Metallic3;
        half _Smoothness0, _Smoothness1, _Smoothness2, _Smoothness3;

        float _AntiTileStrength;
        float _HexGridScale;
        float _HexRotateAmount;
        float _MacroTintStrength;
        float _MacroScale1;
        float _MacroScale2;
        half4 _MacroWarmTint;
        half4 _MacroCoolTint;
        half4 _Layer2Tint;

        #if defined(UNITY_INSTANCING_ENABLED) && !defined(SHADER_API_D3D11_9X)
            #if defined(TERRAIN_USE_SEPARATE_VERTEX_SAMPLER)
                UNITY_DECLARE_TEX2D(_TerrainHeightmapTexture);
                UNITY_DECLARE_TEX2D(_TerrainNormalmapTexture);
                SamplerState sampler__TerrainNormalmapTexture;
                SamplerState vertex_linear_clamp_sampler;
            #else
                sampler2D _TerrainHeightmapTexture;
                sampler2D _TerrainNormalmapTexture;
            #endif
            float4 _TerrainHeightmapRecipSize;
            float4 _TerrainHeightmapScale;
        #endif

        UNITY_INSTANCING_BUFFER_START(Terrain)
            UNITY_DEFINE_INSTANCED_PROP(float4, _TerrainPatchInstanceData)
        UNITY_INSTANCING_BUFFER_END(Terrain)

        #ifdef _ALPHATEST_ON
            sampler2D _TerrainHolesTexture;
        #endif

        void AntiTileVert(inout appdata_full v, out Input data)
        {
            UNITY_INITIALIZE_OUTPUT(Input, data);

            #if defined(UNITY_INSTANCING_ENABLED) && !defined(SHADER_API_D3D11_9X)
                float2 patchVertex = v.vertex.xy;
                float4 instanceData = UNITY_ACCESS_INSTANCED_PROP(Terrain, _TerrainPatchInstanceData);

                float4 uvscale = instanceData.z * _TerrainHeightmapRecipSize;
                float4 uvoffset = instanceData.xyxy * uvscale;
                uvoffset.xy += 0.5f * _TerrainHeightmapRecipSize.xy;
                float2 sampleCoords = (patchVertex.xy * uvscale.xy + uvoffset.xy);

                #if defined(TERRAIN_USE_SEPARATE_VERTEX_SAMPLER)
                    float hm = UnpackHeightmap(_TerrainHeightmapTexture.SampleLevel(vertex_linear_clamp_sampler, sampleCoords, 0));
                    float3 nor = _TerrainNormalmapTexture.SampleLevel(vertex_linear_clamp_sampler, sampleCoords, 0).xyz;
                #else
                    float hm = UnpackHeightmap(tex2Dlod(_TerrainHeightmapTexture, float4(sampleCoords, 0, 0)));
                    float3 nor = tex2Dlod(_TerrainNormalmapTexture, float4(sampleCoords, 0, 0)).xyz;
                #endif

                v.vertex.xz = (patchVertex.xy + instanceData.xy) * _TerrainHeightmapScale.xz * instanceData.z;
                v.vertex.y = hm * _TerrainHeightmapScale.y;
                v.vertex.w = 1.0f;

                v.texcoord.xy = (patchVertex.xy * uvscale.zw + uvoffset.zw);
                v.texcoord3 = v.texcoord2 = v.texcoord1 = v.texcoord;
                v.normal = 2.0f * nor - 1.0f;
                data.tc.zw = sampleCoords;
            #endif

            v.tangent.xyz = cross(v.normal, float3(0, 0, 1));
            v.tangent.w = -1;
            data.tc.xy = v.texcoord.xy;

            float4 pos = UnityObjectToClipPos(v.vertex);
            UNITY_TRANSFER_FOG(data, pos);
        }

        float2 HexHash22(float2 p)
        {
            float2 q = float2(dot(p, float2(127.1, 311.7)), dot(p, float2(269.5, 183.3)));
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

        void ComputeHexGrid(float2 uv, float hexScale, out float2 v1, out float2 v2, out float2 v3, out half3 w)
        {
            float2 skewed = float2(
                uv.x * hexScale - 0.57735027 * uv.y * hexScale,
                1.15470054 * uv.y * hexScale
            );
            float2 baseId = floor(skewed);
            float2 f = frac(skewed);
            float fz = 1.0 - f.x - f.y;

            if (fz > 0.0)
            {
                w = half3(fz, f.y, f.x);
                v1 = baseId;
                v2 = baseId + float2(0.0, 1.0);
                v3 = baseId + float2(1.0, 0.0);
            }
            else
            {
                w = half3(-fz, 1.0 - f.y, 1.0 - f.x);
                v1 = baseId + float2(1.0, 1.0);
                v2 = baseId + float2(1.0, 0.0);
                v3 = baseId + float2(0.0, 1.0);
            }

            w = w * w * w;
            w /= max(half(1e-4), w.x + w.y + w.z);
        }

        float2 Rotate2D(float2 v, float cs, float sn)
        {
            return float2(v.x * cs - v.y * sn, v.x * sn + v.y * cs);
        }

        void SampleLayerHex(
            sampler2D texAlb,
            #ifdef _NORMALMAP
            sampler2D texNrm,
            float normalScale,
            #endif
            float2 uv,
            float rotateAmt,
            out half4 outAlb,
            out half3 outNrm)
        {
            float2 duvdx = ddx(uv);
            float2 duvdy = ddy(uv);

            float2 v1, v2, v3;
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

            half4 col1 = tex2Dgrad(texAlb, uv1, dx1, dy1);
            half4 col2 = tex2Dgrad(texAlb, uv2, dx2, dy2);
            half4 col3 = tex2Dgrad(texAlb, uv3, dx3, dy3);
            half4 hexCol = col1 * w.x + col2 * w.y + col3 * w.z;

            half4 baseCol = tex2Dgrad(texAlb, uv, duvdx, duvdy);
            outAlb = lerp(baseCol, hexCol, (half)_AntiTileStrength);

            #ifdef _NORMALMAP
                float2 domUV = (w.x >= w.y && w.x >= w.z) ? uv1 : ((w.y >= w.z) ? uv2 : uv3);
                float2 domDx = (w.x >= w.y && w.x >= w.z) ? dx1 : ((w.y >= w.z) ? dx2 : dx3);
                float2 domDy = (w.x >= w.y && w.x >= w.z) ? dy1 : ((w.y >= w.z) ? dy2 : dy3);
                float domC   = (w.x >= w.y && w.x >= w.z) ? c1  : ((w.y >= w.z) ? c2  : c3);
                float domS   = (w.x >= w.y && w.x >= w.z) ? s1  : ((w.y >= w.z) ? s2  : s3);

                half3 nHex = UnpackNormalWithScale(tex2Dgrad(texNrm, domUV, domDx, domDy), normalScale);
                nHex.xy = half2(nHex.x * (half)domC + nHex.y * (half)domS, -nHex.x * (half)domS + nHex.y * (half)domC);
                half3 nBase = UnpackNormalWithScale(tex2Dgrad(texNrm, uv, duvdx, duvdy), normalScale);
                outNrm = normalize(lerp(nBase, nHex, (half)_AntiTileStrength));
            #else
                outNrm = half3(0, 0, 1);
            #endif
        }

        void surf(Input IN, inout SurfaceOutputStandard o)
        {
            #ifdef _ALPHATEST_ON
                float hole = tex2D(_TerrainHolesTexture, IN.tc.xy).r;
                clip(hole < 0.0005f ? -1 : 1);
            #endif

            float2 splatUV = (IN.tc.xy * (_Control_TexelSize.zw - 1.0f) + 0.5f) * _Control_TexelSize.xy;
            half4 splat = tex2D(_Control, splatUV);
            half weight = dot(splat, half4(1, 1, 1, 1));
            splat /= (weight + 1e-3f);

            float2 uv0 = TRANSFORM_TEX(IN.tc.xy, _Splat0);
            float2 uv1 = TRANSFORM_TEX(IN.tc.xy, _Splat1);
            float2 uv2 = TRANSFORM_TEX(IN.tc.xy, _Splat2);
            float2 uv3 = TRANSFORM_TEX(IN.tc.xy, _Splat3);

            half3 alb = half3(0, 0, 0);
            half3 nrm = half3(0, 0, 0);
            half4 c; half3 n;

            if (splat.r > 0.002h)
            {
                #ifdef _NORMALMAP
                    SampleLayerHex(_Splat0, _Normal0, _NormalScale0, uv0, _HexRotateAmount * 0.45, c, n);
                #else
                    SampleLayerHex(_Splat0, uv0, _HexRotateAmount * 0.45, c, n);
                #endif
                alb += c.rgb * splat.r;
                nrm += n * splat.r;
            }
            if (splat.g > 0.002h)
            {
                #ifdef _NORMALMAP
                    SampleLayerHex(_Splat1, _Normal1, _NormalScale1, uv1, _HexRotateAmount, c, n);
                #else
                    SampleLayerHex(_Splat1, uv1, _HexRotateAmount, c, n);
                #endif
                alb += c.rgb * splat.g;
                nrm += n * splat.g;
            }
            if (splat.b > 0.002h)
            {
                #ifdef _NORMALMAP
                    SampleLayerHex(_Splat2, _Normal2, _NormalScale2, uv2, _HexRotateAmount * 0.55, c, n);
                #else
                    SampleLayerHex(_Splat2, uv2, _HexRotateAmount * 0.55, c, n);
                #endif
                // Dark mossy fake-shadow contact AO tint under buildings, walls, fences, props & trees
                alb += (c.rgb * _Layer2Tint.rgb) * splat.b;
                nrm += n * splat.b;
            }
            if (splat.a > 0.002h)
            {
                // Layer 3 (A): Orthogonal flagstone paving (e.g. Layer_Rock_Ground_05) stays crisp & unrotated!
                half4 c3 = tex2D(_Splat3, uv3);
                #ifdef _NORMALMAP
                    half3 n3 = UnpackNormalWithScale(tex2D(_Normal3, uv3), _NormalScale3);
                #else
                    half3 n3 = half3(0, 0, 1);
                #endif
                alb += c3.rgb * splat.a;
                nrm += n3 * splat.a;
            }

            // World-Space Macro Painterly Warm/Cool Tint Modulation (0 texture fetches — matches URP_MobileTerrainAntiTile!)
            float n1 = ValueNoise2D(IN.worldPos.xz * _MacroScale1 + float2(17.3, 41.7));
            float n2 = ValueNoise2D(IN.worldPos.xz * _MacroScale2 + float2(73.1, 19.9));
            half macroT = (half)(n1 * 0.65 + n2 * 0.35);
            half3 macroTint = lerp(_MacroCoolTint.rgb, _MacroWarmTint.rgb, macroT);
            alb *= lerp(half3(1.0h, 1.0h, 1.0h), macroTint, (half)_MacroTintStrength);

            o.Albedo = alb;
            o.Alpha = weight;
            #ifdef _NORMALMAP
                nrm.z += 1e-5h;
                o.Normal = normalize(nrm);
            #endif
            o.Smoothness = dot(splat, half4(_Smoothness0, _Smoothness1, _Smoothness2, _Smoothness3));
            o.Metallic = dot(splat, half4(_Metallic0, _Metallic1, _Metallic2, _Metallic3));
        }

        void AntiTileFinalColor(Input IN, SurfaceOutputStandard o, inout fixed4 color)
        {
            color *= o.Alpha;
            UNITY_APPLY_FOG(IN.fogCoord, color);
        }
        ENDCG
    }

    Dependency "AddPassShader" = "Hidden/TerrainEngine/Splatmap/Standard-AddPass"
    Dependency "BaseMapShader" = "Hidden/TerrainEngine/Splatmap/Standard-Base"
    Dependency "BaseMapGenShader" = "Hidden/TerrainEngine/Splatmap/Standard-BaseGen"
    Fallback "Nature/Terrain/Diffuse"
}

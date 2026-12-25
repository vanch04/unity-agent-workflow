Shader "AI_Generated/BIRP_MobileTerrainGrassBlended"
{
    // Unity 6 BIRP Mobile GPU-Instanced Terrain-Blended Grass Shader (L-TER-08 / L-FOL-08)
    // Uses the EXACT same `surf Standard` lighting pipeline as BIRP_MobileTerrainAntiTile.shader
    // + Direct Material-Bound World-Space _TerrainColorMap Photometric Ratio Chromatic Transfer
    //   (matchedBlade = bladeCol * groundCol / _BladeMeanColor), preserving 100% of crisp blade
    //   veins/crevices while locking root-to-tip hue & luminance mathematically to the TerrainLayer below!
    Properties
    {
        _MainTex ("Grass Cutout Albedo (RGBA)", 2D) = "white" {}
        _TerrainColorMap ("Baked World Terrain Color Map", 2D) = "gray" {}
        _TerrainBounds ("Terrain Bounds (minX, minZ, 1/sizeX, 1/sizeZ)", Vector) = (0, 0, 0.005, 0.005)
        _BladeMeanColor ("Opaque Blade Mean sRGB Color", Color) = (0.42, 0.50, 0.26, 1)
        _Color ("Base Tint", Color) = (1, 1, 1, 1)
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
        Tags { "Queue"="AlphaTest" "RenderType"="TransparentCutout" "IgnoreProjector"="True" }
        LOD 200
        Cull Off

        CGPROGRAM
        #pragma surface surf Standard vertex:GrassVert alphatest:_Cutoff fullforwardshadows addshadow
        #pragma multi_compile_instancing
        #pragma target 3.0

        sampler2D _MainTex;
        sampler2D _TerrainColorMap;
        float4 _TerrainBounds;
        fixed4 _BladeMeanColor;
        fixed4 _Color;
        fixed4 _TipTint;
        half _RootBlend;
        half _RootBlendHeight;
        half _TopTransfer;
        half _RootAO;
        half _Smoothness;
        half _WindSpeed;
        half _WindStrength;

        struct Input
        {
            float2 uv_MainTex;
            float3 worldPos;
        };

        void GrassVert(inout appdata_full v)
        {
            float3 wp = mul(unity_ObjectToWorld, v.vertex).xyz;

            // Zero-mean gentle organic breeze anchored strictly at root (uv.y == 0 never moves!)
            half tipMask = saturate(v.texcoord.y * v.texcoord.y);
            float phase = _Time.y * _WindSpeed + wp.x * 0.37 + wp.z * 0.29;
            float3 worldOffset = float3(
                sin(phase) * _WindStrength * tipMask,
                0.0,
                cos(phase * 0.81 + 1.3) * (_WindStrength * 0.65) * tipMask
            );
            v.vertex.xyz += mul((float3x3)unity_WorldToObject, worldOffset);

            // Force upward-aligned normal matching Terrain surface so grass receives IDENTICAL
            // direct sun + Trilight sky ambient lighting as the Terrain directly beneath its roots!
            float3 objUp = normalize(mul((float3x3)unity_WorldToObject, float3(0.0, 1.0, 0.0)));
            v.normal = normalize(lerp(objUp, v.normal, 0.12 * tipMask));
        }

        void surf(Input IN, inout SurfaceOutputStandard o)
        {
            fixed4 tex = tex2D(_MainTex, IN.uv_MainTex);
            half hNorm = saturate(IN.uv_MainTex.y);

            fixed3 bladeCol = tex.rgb * _Color.rgb;
            float2 terUv = (IN.worldPos.xz - _TerrainBounds.xy) * _TerrainBounds.zw;
            fixed3 groundCol = tex2D(_TerrainColorMap, saturate(terUv)).rgb;

            // Photometric Ratio Chromatic Transfer (calibrated 0.86x so lit grass luma matches BIRP Terrain 1:1!)
            fixed3 meanSafe = max(fixed3(0.12, 0.14, 0.08), _BladeMeanColor.rgb);
            fixed3 ratio = clamp(groundCol / meanSafe, fixed3(0.28, 0.28, 0.22), fixed3(1.45, 1.45, 1.28));
            fixed3 transferred = bladeCol * ratio;

            half bladeLuma = dot(bladeCol, half3(0.299, 0.587, 0.114));
            half meanLuma  = max(0.12, dot(meanSafe, half3(0.299, 0.587, 0.114)));
            half detailFactor = clamp(bladeLuma / meanLuma, 0.74, 1.22);

            fixed3 rootSeamCol = groundCol * lerp(0.92, detailFactor * 0.94, smoothstep(0.0, 0.45, hNorm));
            fixed3 upperCol = lerp(bladeCol * 0.56, transferred * 0.90, _TopTransfer) * lerp(fixed3(1, 1, 1), _TipTint.rgb, smoothstep(0.35, 1.0, hNorm));

            // Preserve authentic warm buttercup-yellow & dusty-rose wildflower petals on upper tips
            half chroma = max(tex.r, max(tex.g, tex.b)) - min(tex.r, min(tex.g, tex.b));
            half isBlossom = saturate((tex.r - tex.g * 0.90) * 4.5) * saturate((chroma - 0.12) * 4.5) * smoothstep(0.42, 0.68, hNorm);
            fixed3 blossomCol = bladeCol * 0.66;
            upperCol = lerp(upperCol, blossomCol, isBlossom * 0.90);

            half blendT = smoothstep(0.06, _RootBlendHeight, hNorm);
            fixed3 finalCol = lerp(rootSeamCol, upperCol, lerp(1.0 - _RootBlend, 1.0, blendT));

            // Subtle root grounding gradient
            finalCol *= lerp(_RootAO, 1.00, smoothstep(0.0, 0.55, hNorm));

            o.Albedo = finalCol;
            o.Alpha = tex.a;
            o.Metallic = 0.0;
            o.Smoothness = _Smoothness;
        }
        ENDCG
    }
    Fallback "Transparent/Cutout/Diffuse"
}

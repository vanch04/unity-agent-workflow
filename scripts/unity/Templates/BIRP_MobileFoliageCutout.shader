Shader "Custom/BIRP_MobileFoliageCutout"
{
    Properties
    {
        _Color ("Tint Color", Color) = (1.06, 1.04, 0.86, 1)
        _MainTex ("Foliage Atlas RGBA", 2D) = "white" {}
        _BumpMap ("Normal Map", 2D) = "bump" {}
        _Cutoff ("Alpha Cutoff", Range(0.05, 0.95)) = 0.42
        _Wrap ("Soft Wrap Lighting", Range(0.0, 1.0)) = 0.45
        _TranslucencyColor ("Backlit Warm Glow", Color) = (0.78, 0.82, 0.28, 1)
        _TranslucencyStrength ("Translucency Strength", Range(0.0, 1.5)) = 0.42
        _WindSpeed ("Wind Speed", Range(0.0, 5.0)) = 1.45
        _WindAmp ("Wind Amplitude", Range(0.0, 0.25)) = 0.045
    }

    SubShader
    {
        Tags { "Queue"="AlphaTest" "IgnoreProjector"="True" "RenderType"="TransparentCutout" }
        LOD 250
        Cull Off

        CGPROGRAM
        #pragma surface surf FoliageWrap vertex:vert alphatest:_Cutoff addshadow fullforwardshadows
        #pragma target 3.0
        #pragma multi_compile_instancing

        sampler2D _MainTex;
        sampler2D _BumpMap;
        fixed4 _Color;
        half _Wrap;
        fixed4 _TranslucencyColor;
        half _TranslucencyStrength;
        half _WindSpeed;
        half _WindAmp;

        struct Input
        {
            float2 uv_MainTex;
            fixed4 color : COLOR;
        };

        void vert(inout appdata_full v)
        {
            float3 worldPos = mul(unity_ObjectToWorld, v.vertex).xyz;
            float phase = _Time.y * _WindSpeed + worldPos.x * 0.7 + worldPos.z * 0.9;
            float sway = sin(phase) * _WindAmp * v.color.a;
            v.vertex.x += sway;
            v.vertex.z += cos(phase * 0.83) * _WindAmp * 0.65 * v.color.a;
        }

        half4 LightingFoliageWrap(SurfaceOutput s, half3 lightDir, half3 viewDir, half atten)
        {
            half ndl = dot(s.Normal, lightDir);
            half diff = saturate((ndl + _Wrap) / (1.0 + _Wrap));
            half backLight = saturate(dot(viewDir, -lightDir) * 0.5 + 0.5);
            half3 translucency = _TranslucencyColor.rgb * s.Albedo * backLight * _TranslucencyStrength;
            half4 c;
            c.rgb = (s.Albedo * diff + translucency) * _LightColor0.rgb * atten;
            c.a = s.Alpha;
            return c;
        }

        void surf(Input IN, inout SurfaceOutput o)
        {
            fixed4 tex = tex2D(_MainTex, IN.uv_MainTex);
            // Multiply by subtle vertex-color AO + warm canopy top tint (keeps inner canopy lush, never muddy black)
            o.Albedo = tex.rgb * _Color.rgb * IN.color.rgb;
            o.Alpha = tex.a;
        }
        ENDCG
    }
    FallBack "Transparent/Cutout/Diffuse"
}

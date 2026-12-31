Shader "TrickRoom/Sample"
{
    Properties { _Color ("Color", Color) = (1,1,1,1) }
    SubShader
    {
        Tags { "RenderType"="Opaque" }
        Pass
        {
            Tags { "LightMode"="ForwardBase" }
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            #include "Lighting.cginc"
            struct Input { float4 vertex : POSITION; float3 normal : NORMAL; };
            struct Output { float4 position : SV_POSITION; float3 normal : TEXCOORD0; };
            fixed4 _Color;
            Output vert(Input input)
            {
                Output output;
                output.position = UnityObjectToClipPos(input.vertex);
                output.normal = UnityObjectToWorldNormal(input.normal);
                return output;
            }
            fixed4 frag(Output input) : SV_Target
            {
                float diffuse = max(0, dot(normalize(input.normal), normalize(_WorldSpaceLightPos0.xyz)));
                return fixed4(_Color.rgb * (0.25 + 0.75 * _LightColor0.rgb * diffuse), _Color.a);
            }
            ENDCG
        }
    }
}

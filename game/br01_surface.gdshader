// SPDX-License-Identifier: GPL-3.0-only
shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx;
uniform vec4 base_color : source_color = vec4(0.35,0.35,0.35,1.0);
uniform bool vertex_palette = false;
uniform float roughness_base : hint_range(0.0,1.0) = 0.88;
uniform float grain_per_m = 80.0;
uniform float grain_strength : hint_range(0.0,0.3) = 0.09;
uniform float macro_per_m = 0.7;
uniform float macro_strength : hint_range(0.0,0.3) = 0.10;
varying vec3 local_position;

float hash3(vec3 p) {
    p=fract(p*0.1031);
    p+=dot(p,p.yzx+33.33);
    return fract((p.x+p.y)*p.z);
}
float noise3(vec3 p) {
    vec3 i=floor(p);
    vec3 f=fract(p);
    f=f*f*(3.0-2.0*f);
    return mix(mix(mix(hash3(i),hash3(i+vec3(1,0,0)),f.x),
                   mix(hash3(i+vec3(0,1,0)),hash3(i+vec3(1,1,0)),f.x),f.y),
               mix(mix(hash3(i+vec3(0,0,1)),hash3(i+vec3(1,0,1)),f.x),
                   mix(hash3(i+vec3(0,1,1)),hash3(i+vec3(1,1,1)),f.x),f.y),f.z);
}
void vertex() {
    // All BR-01 meshes already share one metric local origin.
    local_position=VERTEX;
}
void fragment() {
    vec3 p=local_position;
    vec3 footprint=max(abs(dFdx(p)),abs(dFdy(p)));
    float fade=1.0-smoothstep(0.35,1.0,max(footprint.x,max(footprint.y,footprint.z))*grain_per_m);
    float grain=(noise3(p*grain_per_m)-0.5)*2.0*grain_strength*fade;
    float macro=(noise3(p*macro_per_m)-0.5)*2.0*macro_strength;
    vec3 base=vertex_palette?COLOR.rgb:base_color.rgb;
    ALBEDO=clamp(base*(1.0+grain+macro),vec3(0.0),vec3(1.0));
    ROUGHNESS=clamp(roughness_base+grain*0.12,0.0,1.0);
    METALLIC=0.0;
}

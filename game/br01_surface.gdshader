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
// 0: existing neutral surface, 1: generic building envelope, 2: stone wall.
uniform int architecture_mode = 0;
uniform bool building_feature_palette = false;
uniform vec4 roof_color : source_color = vec4(0.52,0.28,0.18,1.0);
uniform vec4 underside_color : source_color = vec4(0.43,0.40,0.36,1.0);
varying vec3 local_position;
varying vec3 local_normal;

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
    local_normal=NORMAL;
}
void fragment() {
    vec3 p=local_position;
    vec3 footprint=max(abs(dFdx(p)),abs(dFdy(p)));
    float fade=1.0-smoothstep(0.35,1.0,max(footprint.x,max(footprint.y,footprint.z))*grain_per_m);
    float grain=(noise3(p*grain_per_m)-0.5)*2.0*grain_strength*fade;
    float macro=(noise3(p*macro_per_m)-0.5)*2.0*macro_strength;
    vec3 base=vertex_palette?COLOR.rgb:base_color.rgb;
    bool tower=architecture_mode==1 && building_feature_palette && COLOR.a<0.5;
    if (architecture_mode == 1 && !tower) {
        // Roof envelope surfaces, not surveyed roof pitches or tile layout.
        // Downward faces are intrados, not terracotta roofs.
        float ny=normalize(local_normal).y;
        base=mix(base,roof_color.rgb,smoothstep(0.65,0.95,ny));
        base=mix(base,underside_color.rgb,smoothstep(0.65,0.95,-ny));
        // Broad variation in plaster tones, stable in the shared local frame.
        macro+=(noise3(p*0.16)-0.5)*0.12;
    } else if (architecture_mode == 2 || tower) {
        // Provisional horizontal stone courses; no surveyed masonry joints.
        // Use derivatives to fade the pattern before it aliases at distance.
        vec3 n=normalize(local_normal);
        float vertical=1.0-smoothstep(0.3,0.7,abs(n.y));
        float row=p.y/0.32;
        float screen_width=max(fwidth(row),0.0001);
        float seam=min(fract(row),1.0-fract(row));
        float mortar=(1.0-smoothstep(0.035,0.035+screen_width,seam))*
                     (1.0-smoothstep(0.18,0.65,screen_width))*vertical;
        float tone=(noise3(vec3(p.x*1.6,floor(row),p.z*1.6))-0.5)*0.12;
        base*=1.0+tone*vertical;
        base=mix(base,base*0.73,mortar*0.75);
        // Dark neutral roof envelope for the stone tower candidate.
        // No inferred roof geometry, individual joint dimensions or openings.
        if (tower) {
            base=mix(base,vec3(0.13,0.12,0.10),smoothstep(0.65,0.95,n.y));
        }
    }
    ALBEDO=clamp(base*(1.0+grain+macro),vec3(0.0),vec3(1.0));
    ROUGHNESS=clamp(roughness_base+grain*0.12,0.0,1.0);
    METALLIC=0.0;
}

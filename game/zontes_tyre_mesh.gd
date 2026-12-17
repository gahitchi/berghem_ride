# SPDX-License-Identifier: GPL-3.0-only
extends RefCounted
# Nominal envelope with optional native contact-plane deformation.
# Wheel local +Y axle. One indexed closed annulus; no duplicated seams.
const BEAD_RADIUS := 17.0*.0254/2.0
const CIRCUMFERENCE_STEPS := 128
const ARC_STEPS := 8
const SECTION_STEPS := 4*ARC_STEPS+1

# The bead and rim stay rigid. The plane is updated in the rotating wheel
# frame so the flat spot stays on the road. Sidewall displacement is visual.
static func loaded_rubber(colour: Color) -> ShaderMaterial:
    var shader:=Shader.new()
    shader.code="""
shader_type spatial;
uniform vec4 rubber : source_color;
uniform vec4 support = vec4(0.0, 0.0, 1.0, 1.0);
uniform float compression = 0.0;
void vertex() {
    float casing = smoothstep(0.216, 0.251, length(VERTEX.xz));
    float distance_to_road = dot(support.xyz, VERTEX) + support.w;
    float flex = casing * (1.0 - smoothstep(0.0, 0.065, distance_to_road));
    VERTEX.y += compression * 0.24 * flex * NORMAL.y;
    float penetration = -dot(support.xyz, VERTEX) - support.w;
    VERTEX += support.xyz * max(0.0, penetration) * casing;
    NORMAL = normalize(mix(NORMAL, -support.xyz, smoothstep(-0.003, 0.002, penetration) * casing));
}
void fragment() {
    ALBEDO = rubber.rgb;
    ROUGHNESS = 0.92;
}
"""
    var material:=ShaderMaterial.new()
    material.shader=shader
    material.set_shader_parameter("rubber",colour)
    return material

static func deform(node: MeshInstance3D,tyre: Dictionary,colour: Color) -> void:
    if not node.material_override is ShaderMaterial:
        node.material_override=loaded_rubber(colour)
    var material:=node.material_override as ShaderMaterial
    if tyre["load_n"]<=0.0:
        material.set_shader_parameter("support",Vector4(0.0,0.0,1.0,1.0))
        material.set_shader_parameter("compression",0.0)
        return
    var n: Vector3=node.global_basis.inverse()*tyre["normal"]
    var distance: float=-n.dot(node.to_local(tyre["point"]))
    material.set_shader_parameter("support",Vector4(n.x,n.y,n.z,distance))
    material.set_shader_parameter("compression",tyre["deflection_m"])

static func bead_width(front: bool) -> float:
    return (3.0 if front else 3.5)*.0254

static func section(radius: float,width: float,bead: float) -> PackedVector2Array:
    var half:=width*.5
    var height:=radius-BEAD_RADIUS
    var c:=sqrt(1.0-pow(bead/width,2))
    var angle:=asin(c)
    var stops: Array[float]=[-angle,0.0,PI*.5,PI,PI+angle]
    var points:=PackedVector2Array()
    for i in range(4):
        for j in range(ARC_STEPS):
            var t:=lerpf(stops[i],stops[i+1],float(j)/ARC_STEPS)
            points.append(Vector2(half*cos(t),BEAD_RADIUS+height*(c+sin(t))/(1.0+c)))
    points.append(Vector2(-bead*.5,BEAD_RADIUS))
    points[0]=Vector2(bead*.5,BEAD_RADIUS)
    return points

static func make(radius: float,width: float,bead: float) -> ArrayMesh:
    assert(radius>BEAD_RADIUS and width>bead and bead>0.0)
    var profile:=section(radius,width,bead)
    var st:=SurfaceTool.new()
    st.begin(Mesh.PRIMITIVE_TRIANGLES)
    for i in range(CIRCUMFERENCE_STEPS):
        var t:=TAU*float(i)/CIRCUMFERENCE_STEPS
        for p in profile:
            st.add_vertex(Vector3(p.y*cos(t),p.x,p.y*sin(t)))
    for i in range(CIRCUMFERENCE_STEPS):
        var next_i: int=(i+1)%CIRCUMFERENCE_STEPS
        for j in range(SECTION_STEPS):
            var next_j: int=(j+1)%SECTION_STEPS
            var a: int=i*SECTION_STEPS+j
            var b: int=i*SECTION_STEPS+next_j
            var c: int=next_i*SECTION_STEPS+next_j
            var d: int=next_i*SECTION_STEPS+j
            # Godot front faces use clockwise winding.
            for index in [a,b,c,a,c,d]:
                st.add_index(index)
    st.generate_normals()
    return st.commit()

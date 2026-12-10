# SPDX-License-Identifier: GPL-3.0-only
extends RefCounted
# Visual-only nominal envelope, not a loaded tyre or measured carcass.
# Wheel local +Y axle. One indexed closed annulus; no duplicated seams.
const BEAD_RADIUS := 17.0*.0254/2.0
const CIRCUMFERENCE_STEPS := 128
const ARC_STEPS := 8
const SECTION_STEPS := 4*ARC_STEPS+1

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

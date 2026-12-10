# SPDX-License-Identifier: GPL-3.0-only
extends RefCounted
# Visual-only rim cross-section. Width between bead seats and nominal
# diameter are sourced; flange/well shape is deliberately provisional.
const Tyre = preload("res://zontes_tyre_mesh.gd")
const STEPS := 128
const FLANGE_EXTRA := .005
const FLANGE_HEIGHT := .010
const WELL_DROP := .012
const INNER_DROP := .017

static func section(bead: float) -> PackedVector2Array:
    var h:=bead*.5
    var r: float=Tyre.BEAD_RADIUS
    return PackedVector2Array([
        Vector2(h+FLANGE_EXTRA,r-INNER_DROP),
        Vector2(h+FLANGE_EXTRA,r+.008),
        Vector2(h+.002,r+FLANGE_HEIGHT),
        Vector2(h,r+.008),
        Vector2(h,r),
        Vector2(h-.006,r),
        Vector2(h-.012,r-WELL_DROP),
        Vector2(-h+.012,r-WELL_DROP),
        Vector2(-h+.006,r),
        Vector2(-h,r),
        Vector2(-h,r+.008),
        Vector2(-h-.002,r+FLANGE_HEIGHT),
        Vector2(-h-FLANGE_EXTRA,r+.008),
        Vector2(-h-FLANGE_EXTRA,r-INNER_DROP)
    ])

static func make(bead: float) -> ArrayMesh:
    assert(bead>.024)
    var profile:=section(bead)
    var n:=profile.size()
    var st:=SurfaceTool.new()
    st.begin(Mesh.PRIMITIVE_TRIANGLES)
    for i in range(STEPS):
        var t:=TAU*float(i)/STEPS
        for p in profile:
            st.add_vertex(Vector3(p.y*cos(t),p.x,p.y*sin(t)))
    for i in range(STEPS):
        var next_i: int=(i+1)%STEPS
        for j in range(n):
            var next_j: int=(j+1)%n
            var a: int=i*n+j
            var b: int=i*n+next_j
            var c: int=next_i*n+next_j
            var d: int=next_i*n+j
            for index in [a,b,c,a,c,d]:
                st.add_index(index)
    st.generate_normals()
    return st.commit()

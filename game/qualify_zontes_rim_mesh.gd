# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
const Rim=preload("res://zontes_rim_mesh.gd")
const Tyre=preload("res://zontes_tyre_mesh.gd")
const TOL:=.00001
var failures:=0

func _initialize() -> void:
    for front in [true,false]:
        _case(front)
    print("GODOT_RIM_MESH "+("pass" if failures==0 else "fail"))
    quit(0 if failures==0 else 1)

func _check(ok: bool,label: String) -> void:
    if not ok:
        failures+=1
        push_error(label)

func _case(front: bool) -> void:
    var bead: float=Tyre.bead_width(front)
    var r: float=Tyre.BEAD_RADIUS
    var mesh: ArrayMesh=Rim.make(bead)
    var arr:=mesh.surface_get_arrays(0)
    var vertices: PackedVector3Array=arr[Mesh.ARRAY_VERTEX]
    var normals: PackedVector3Array=arr[Mesh.ARRAY_NORMAL]
    var indices: PackedInt32Array=arr[Mesh.ARRAY_INDEX]
    var bounds:=mesh.get_aabb()
    var expected:=Vector3(2*(r+Rim.FLANGE_HEIGHT),bead+2*Rim.FLANGE_EXTRA,2*(r+Rim.FLANGE_HEIGHT))
    _check((bounds.size-expected).length()<TOL and bounds.get_center().length()<TOL,"rim bounds")
    var n: int=Rim.STEPS*Rim.section(bead).size()
    _check(vertices.size()==n and normals.size()==n and indices.size()==n*6,"rim mesh budget")
    if vertices.size()!=n or normals.size()!=n or indices.size()!=n*6:
        return
    var edges: Dictionary={}
    var balance: Dictionary={}
    var volume:=0.0
    var good:=true
    for i in range(0,indices.size(),3):
        var a:=indices[i]
        var b:=indices[i+1]
        var c:=indices[i+2]
        if mini(a,mini(b,c))<0 or maxi(a,maxi(b,c))>=n:
            _check(false,"rim index bounds")
            return
        var face: Vector3=(vertices[c]-vertices[a]).cross(vertices[b]-vertices[a])
        good=good and face.length_squared()>1.e-16
        volume-=vertices[a].dot(vertices[b].cross(vertices[c]))/6.0
        for pair in [[a,b],[b,c],[c,a]]:
            var key:=Vector2i(mini(pair[0],pair[1]),maxi(pair[0],pair[1]))
            edges[key]=int(edges.get(key,0))+1
            balance[key]=int(balance.get(key,0))+(1 if pair[0]<pair[1] else -1)
    for key in edges:
        good=good and edges[key]==2 and balance[key]==0
    _check(good and n-edges.size()+indices.size()/3==0,"rim closed annulus")
    _check(is_finite(volume) and volume>0,"rim outward winding")
    var positive:=0
    var negative:=0
    var valid:=true
    for i in range(n):
        var v:=vertices[i]
        var radial:=Vector2(v.x,v.z).length()
        valid=valid and v.is_finite() and normals[i].is_finite()
        valid=valid and absf(normals[i].length()-1.0)<.001
        if absf(radial-r)<TOL:
            if absf(v.y-bead*.5)<TOL:
                positive+=1
            elif absf(v.y+bead*.5)<TOL:
                negative+=1
    _check(valid,"rim finite geometry and unit normals")
    _check(positive==Rim.STEPS and negative==Rim.STEPS,"rim bead seat rings")
    # Match the tyre interface positions, regardless of vertex ordering.
    var width:=.110 if front else .130
    var tyre_profile: PackedVector2Array=Tyre.section(r+.70*width,width,bead)
    _check(tyre_profile[0].distance_to(Vector2(bead*.5,r))<TOL,"positive tyre interface")
    _check(tyre_profile[tyre_profile.size()-1].distance_to(Vector2(-bead*.5,r))<TOL,"negative tyre interface")
    print("RIM ",("front" if front else "rear")," bounds_m=",bounds.size," bead_rings=",positive,"/",negative," volume_m3=",volume)

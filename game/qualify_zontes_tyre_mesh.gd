# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
const Tyre=preload("res://zontes_tyre_mesh.gd")
const TOL:=0.00001
var failures:=0

func _initialize() -> void:
    for front in [true,false]:
        _check_tyre(front)
    print("GODOT_TYRE_MESH "+("pass" if failures==0 else "fail"))
    quit(0 if failures==0 else 1)

func _check(condition: bool,label: String) -> void:
    if not condition:
        failures+=1
        push_error(label)

func _check_tyre(front: bool) -> void:
    var width:=.110 if front else .130
    var radius: float=Tyre.BEAD_RADIUS+.70*width
    var bead: float=Tyre.bead_width(front)
    var mesh: ArrayMesh=Tyre.make(radius,width,bead)
    var bounds:=mesh.get_aabb()
    _check((bounds.size-Vector3(2*radius,width,2*radius)).length()<TOL,"tyre dimensions")
    _check(bounds.get_center().length()<TOL,"tyre centered")
    var arr:=mesh.surface_get_arrays(0)
    var vertices: PackedVector3Array=arr[Mesh.ARRAY_VERTEX]
    var normals: PackedVector3Array=arr[Mesh.ARRAY_NORMAL]
    var indices: PackedInt32Array=arr[Mesh.ARRAY_INDEX]
    var count: int=Tyre.CIRCUMFERENCE_STEPS*Tyre.SECTION_STEPS
    _check(vertices.size()==count and normals.size()==count and indices.size()==count*6,"indexed mesh budget")
    if vertices.size()!=count or normals.size()!=count or indices.size()!=count*6:
        return
    var edges: Dictionary={}
    var balance: Dictionary={}
    var good:=true
    for i in range(0,indices.size(),3):
        var a:=indices[i]
        var b:=indices[i+1]
        var c:=indices[i+2]
        if mini(a,mini(b,c))<0 or maxi(a,maxi(b,c))>=count:
            _check(false,"index out of range")
            return
        good=good and (vertices[b]-vertices[a]).cross(vertices[c]-vertices[a]).length_squared()>1.e-16
        for pair in [[a,b],[b,c],[c,a]]:
            var key:=Vector2i(mini(pair[0],pair[1]),maxi(pair[0],pair[1]))
            edges[key]=int(edges.get(key,0))+1
            balance[key]=int(balance.get(key,0))+(1 if pair[0]<pair[1] else -1)
    for key in edges:
        good=good and edges[key]==2 and balance[key]==0
    _check(good and count-edges.size()+indices.size()/3==0,"closed consistently wound annulus")
    var valid_normals:=true
    for n in normals:
        valid_normals=valid_normals and n.is_finite() and absf(n.length()-1.0)<.001
    _check(valid_normals,"finite unit normals")
    _check(normals[2*Tyre.ARC_STEPS].dot(Vector3.RIGHT)>.95,"outward crown normal")
    _check(absf(vertices[0].y-bead*.5)<TOL and absf(vertices[0].x-Tyre.BEAD_RADIUS)<TOL,"positive bead seat")
    _check(absf(vertices[Tyre.SECTION_STEPS-1].y+bead*.5)<TOL,"negative bead seat")
    print("TYRE ",("front" if front else "rear")," bounds_m=",bounds.size," vertices=",vertices.size()," triangles=",indices.size()/3)

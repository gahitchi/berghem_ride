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
    var signed_volume:=0.0
    var min_corner_dot:=1.0
    for i in range(0,indices.size(),3):
        var a:=indices[i]
        var b:=indices[i+1]
        var c:=indices[i+2]
        if mini(a,mini(b,c))<0 or maxi(a,maxi(b,c))>=count:
            _check(false,"index out of range")
            return
        # Godot front faces are clockwise. Use reverse cross product for
        # their outward face normal and negative conventional signed volume.
        var face:= (vertices[c]-vertices[a]).cross(vertices[b]-vertices[a])
        good=good and face.length_squared()>1.e-16
        signed_volume-=vertices[a].dot(vertices[b].cross(vertices[c]))/6.0
        var unit_face:=face.normalized()
        min_corner_dot=minf(min_corner_dot,unit_face.dot(normals[a]))
        min_corner_dot=minf(min_corner_dot,unit_face.dot(normals[b]))
        min_corner_dot=minf(min_corner_dot,unit_face.dot(normals[c]))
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
    _check(is_finite(signed_volume) and signed_volume>0.0,"positive clockwise enclosed volume")
    _check(min_corner_dot>.5,"face and vertex normal agreement")
    # SurfaceTool.generate_normals() deindexes then reindexes by triangle
    # encounter order (Godot 4.4.1). Never assume generator vertex indices
    # survive commit. Identify complete rings by actual physical positions.
    var crown:=0
    var positive_bead:=0
    var negative_bead:=0
    var min_crown_dot:=1.0
    var valid_positions:=true
    for i in range(vertices.size()):
        var v:=vertices[i]
        var radial:=Vector3(v.x,0,v.z)
        var r:=radial.length()
        valid_positions=valid_positions and v.is_finite() and r>=Tyre.BEAD_RADIUS-TOL and r<=radius+TOL
        if absf(r-radius)<TOL and absf(v.y)<TOL:
            crown+=1
            min_crown_dot=minf(min_crown_dot,normals[i].dot(radial.normalized()))
        if absf(r-Tyre.BEAD_RADIUS)<TOL:
            if absf(v.y-bead*.5)<TOL:
                positive_bead+=1
            elif absf(v.y+bead*.5)<TOL:
                negative_bead+=1
    _check(valid_positions,"finite tyre radial envelope")
    _check(crown==Tyre.CIRCUMFERENCE_STEPS and min_crown_dot>.95,"complete outward crown ring")
    _check(positive_bead==Tyre.CIRCUMFERENCE_STEPS,"complete positive bead seat ring")
    _check(negative_bead==Tyre.CIRCUMFERENCE_STEPS,"complete negative bead seat ring")
    print("TYRE_RING_CHECKS crown=",crown," positive_bead=",positive_bead," negative_bead=",negative_bead,
          " min_crown_dot=",min_crown_dot," min_corner_dot=",min_corner_dot," volume_m3=",signed_volume)
    print("TYRE ",("front" if front else "rear")," bounds_m=",bounds.size," vertices=",vertices.size()," triangles=",indices.size()/3)

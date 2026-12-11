# SPDX-License-Identifier: GPL-3.0-only
extends Node3D
# Point-located placeholders, not actual measured tree or lamp geometry.
const SOURCE_SHA="48f7bf0874ef823738408dc17cbcc8c8d5552a093744ac1e27b5ac6063ba850e"
const LIMIT=4096
var proxies: Node3D
var markers: Node3D
var point_count:=0
var proxy_count:=0

func _material(tint: Color) -> StandardMaterial3D:
    var mat:=StandardMaterial3D.new()
    mat.albedo_color=tint
    mat.roughness=.91
    return mat

func _batch(parent: Node3D,mesh: Mesh,positions: PackedVector3Array,offset: Vector3,tint: Color) -> void:
    if positions.is_empty():
        return
    var mm:=MultiMesh.new()
    mm.transform_format=MultiMesh.TRANSFORM_3D
    mm.mesh=mesh
    mm.instance_count=positions.size()
    for i in range(positions.size()):
        mm.set_instance_transform(i,Transform3D(Basis.IDENTITY,positions[i]+offset))
    var inst:=MultiMeshInstance3D.new()
    inst.multimesh=mm
    inst.material_override=_material(tint)
    parent.add_child(inst)

func configure(folder: String,road_sha: String,origin: Array) -> bool:
    var path:=folder.path_join("roadside.json")
    if not FileAccess.file_exists(path):
        return false
    var file:=FileAccess.open(path,FileAccess.READ)
    if file==null or file.get_length()>4*1024*1024:
        return false
    var m: Variant=JSON.parse_string(file.get_as_text())
    file.close()
    if not m is Dictionary or m.get("kind")!="br01_roadside_point_inventory" or m.get("schema_version")!=1:
        return false
    if m.get("source_member_sha256")!=SOURCE_SHA or m.get("road_payload_sha256")!=road_sha or m.get("origin_east_north_height")!=origin:
        return false
    if m.get("visual_only")!=true or m.get("collision_enabled")!=false or m.get("production_admitted")!=false or m.get("proxy_dimensions_measured")!=false:
        return false
    var rows: Variant=m.get("points")
    if not rows is Array or rows.size()>LIMIT or origin.size()!=3:
        return false
    var trees:=PackedVector3Array()
    var lamps:=PackedVector3Array()
    var points:=PackedVector3Array()
    var unknown:=PackedVector3Array()
    var seen: Dictionary={}
    for row in rows:
        if not row is Dictionary:
            return false
        var layer: String=str(row.get("layer",""))
        var fid: Variant=row.get("feature_id")
        if layer!="ALBERO" and layer!="MN_ARR" and layer!="PALO":
            return false
        if not (fid is int or fid is float) or not is_finite(float(fid)) or fid<0 or floor(float(fid))!=float(fid):
            return false
        var key: String=layer+":"+str(int(fid))
        if seen.has(key):
            return false
        seen[key]=true
        var local: Variant=row.get("local_xyz")
        var source: Variant=row.get("source_xyz")
        if not local is Array or not source is Array or local.size()!=3 or source.size()!=3:
            return false
        for xyz in [local,source]:
            for x in xyz:
                if not (x is int or x is float) or not is_finite(float(x)):
                    return false
        var p:=Vector3(float(local[0]),float(local[1]),float(local[2]))
        if maxf(absf(p.x),maxf(absf(p.y),absf(p.z)))>10000.0:
            return false
        var derived:=Vector3(float(source[0])-float(origin[0]),float(source[2])-float(origin[2]),float(origin[1])-float(source[1]))
        if p.distance_to(derived)>.005 or float(source[2])==0.0:
            return false
        if not row.get("proxy_allowed") is bool or not row.get("road_clearance_conflict") is bool:
            return false
        var kind: String=str(row.get("kind_candidate",""))
        if layer=="PALO" and (kind!="pole_unknown" or row["proxy_allowed"]):
            return false
        if row["proxy_allowed"]:
            if row["road_clearance_conflict"]:
                return false
            if layer=="ALBERO" and kind=="tree":
                trees.append(p)
            elif layer=="MN_ARR" and kind=="lamp":
                lamps.append(p)
            else:
                return false
            points.append(p)
        else:
            unknown.append(p)
    proxies=Node3D.new()
    markers=Node3D.new()
    add_child(proxies)
    add_child(markers)
    # Shared low-poly meshes and bounded instance count. Generic dimensions
    # are explicit placeholders; no random tree planting or guessed species.
    var trunk:=CylinderMesh.new()
    trunk.top_radius=.13
    trunk.bottom_radius=.22
    trunk.height=3.0
    trunk.radial_segments=8
    _batch(proxies,trunk,trees,Vector3(0,1.5,0),Color(.25,.18,.12))
    var crown:=SphereMesh.new()
    crown.radius=2.0
    crown.height=4.5
    crown.radial_segments=10
    crown.rings=5
    _batch(proxies,crown,trees,Vector3(0,4.0,0),Color(.20,.36,.15))
    var pole:=CylinderMesh.new()
    pole.top_radius=.055
    pole.bottom_radius=.09
    pole.height=4.0
    pole.radial_segments=8
    _batch(proxies,pole,lamps,Vector3(0,2.0,0),Color(.22,.23,.24))
    var head:=BoxMesh.new()
    head.size=Vector3(.32,.20,.32)
    _batch(proxies,head,lamps,Vector3(0,4.0,0),Color(.55,.53,.46))
    var marker:=BoxMesh.new()
    marker.size=Vector3(.20,.70,.20)
    _batch(markers,marker,points,Vector3(0,.35,0),Color(.20,.80,.50))
    _batch(markers,marker,unknown,Vector3(0,.35,0),Color(.90,.55,.18))
    point_count=rows.size()
    proxy_count=trees.size()+lamps.size()
    markers.visible=false
    return true

func show_evidence(value: bool) -> void:
    if proxies!=null and markers!=null:
        proxies.visible=not value
        markers.visible=value

# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
# Independent Godot runtime importer qualification, no native extension required.
const LIMIT := 8*1024*1024
const TOL := 0.0001
var report: Dictionary = {"status":"failed","scope":"brake envelope runtime import only","production_admitted":false,"parts":[]}
var receipt_path := ""

func _initialize() -> void:
    call_deferred("_qualify")

func _finish(reason: String="") -> void:
    if reason.is_empty():
        report["status"]="pass"
    else:
        report["error"]=reason
        push_error(reason)
    if not receipt_path.is_empty():
        var f:=FileAccess.open(receipt_path,FileAccess.WRITE)
        if f==null:
            push_error("Cannot write Godot qualification receipt")
            quit(1)
            return
        f.store_string(JSON.stringify(report,"  ")+"\n")
        f.close()
    print("GODOT_BRAKE_ASSETS "+str(report["status"]))
    quit(0 if reason.is_empty() else 1)

func _read_bounded(path: String) -> PackedByteArray:
    var f:=FileAccess.open(path,FileAccess.READ)
    if f==null or f.get_length()<=0 or f.get_length()>LIMIT:
        return PackedByteArray()
    return f.get_buffer(f.get_length())

func _self_contained(data: PackedByteArray) -> bool:
    if data.size()<20 or data.decode_u32(0)!=0x46546c67 or data.decode_u32(4)!=2 or data.decode_u32(8)!=data.size():
        return false
    var json_len:=data.decode_u32(12)
    if json_len<=0 or json_len>data.size()-20 or data.decode_u32(16)!=0x4e4f534a:
        return false
    var doc=JSON.parse_string(data.slice(20,20+json_len).get_string_from_utf8())
    if not doc is Dictionary:
        return false
    for key in ["buffers","images"]:
        for item in doc.get(key,[]):
            if not item is Dictionary or item.has("uri"):
                return false
    return true

func _visit(node: Node, parent_xf: Transform3D, stats: Dictionary) -> bool:
    # Only plain visual nodes; reject cameras, lights, physics, scripts, etc.
    if node.get_script()!=null or (node.get_class()!="Node3D" and node.get_class()!="MeshInstance3D"):
        return false
    var n:=node as Node3D
    var xf:=parent_xf*n.transform
    if not xf.is_finite():
        return false
    if n is MeshInstance3D:
        var mesh: Mesh=n.mesh
        if mesh==null or mesh.get_surface_count()<1:
            return false
        var bounds:=xf*mesh.get_aabb()
        if not bounds.position.is_finite() or not bounds.size.is_finite():
            return false
        if int(stats["meshes"])==0:
            stats["bounds"]=bounds
        else:
            var previous: AABB=stats["bounds"]
            stats["bounds"]=previous.merge(bounds)
        stats["meshes"]+=1
    for child in node.get_children():
        if not _visit(child,xf,stats):
            return false
    return true

func _inspect(folder: String, filename: String, expected: Vector3, expected_hash: String) -> Dictionary:
    var data:=_read_bounded(folder.path_join(filename))
    var ctx:=HashingContext.new()
    if data.is_empty() or expected_hash.length()!=64 or ctx.start(HashingContext.HASH_SHA256)!=OK or ctx.update(data)!=OK:
        return {"error":"Missing asset or hash: "+filename}
    if ctx.finish().hex_encode()!=expected_hash or not _self_contained(data):
        return {"error":"Invalid hash or non-self-contained GLB: "+filename}
    var doc:=GLTFDocument.new()
    var state:=GLTFState.new()
    if doc.append_from_buffer(data,folder,state)!=OK:
        return {"error":"GLTFDocument import rejected: "+filename}
    var imported:=doc.generate_scene(state)
    if imported==null:
        return {"error":"Scene generation failed: "+filename}
    var stats: Dictionary={"meshes":0,"bounds":AABB()}
    if not _visit(imported,Transform3D.IDENTITY,stats) or stats["meshes"]!=1:
        imported.free()
        return {"error":"Expected exactly one visual mesh: "+filename}
    var bounds: AABB=stats["bounds"]
    if (bounds.size-expected).abs().length()>TOL or bounds.get_center().length()>TOL:
        imported.free()
        return {"error":"Metric bounds or axle orientation mismatch: "+filename}
    # Local +Y is the wheel axle in the native pose contract. Mount offset
    # here is just a fixture, not a measured Zontes axial offset.
    var wheel:=Node3D.new()
    root.add_child(wheel)
    var mount:=Node3D.new()
    wheel.add_child(mount)
    mount.position=Vector3(0,.045,0)
    mount.add_child(imported)
    var visual:=imported as Node3D
    var local:=visual.transform
    wheel.position=Vector3(2,3,4)
    wheel.rotation=Vector3(.32,1.1,-.18)
    var attached:=visual.global_transform.is_equal_approx(wheel.global_transform*mount.transform*local)
    wheel.free()
    if not attached:
        return {"error":"Rigid wheel attachment failed: "+filename}
    return {"file":filename,"sha256":expected_hash,"dimensions_xyz_m":[bounds.size.x,bounds.size.y,bounds.size.z],"center_xyz_m":[bounds.get_center().x,bounds.get_center().y,bounds.get_center().z],"mesh_count":1,"wheel_attachment":true}

func _qualify() -> void:
    var args:=OS.get_cmdline_user_args()
    if args.size()!=1 or not args[0].is_absolute_path():
        _finish("Supply absolute asset output folder")
        return
    var folder: String=args[0].simplify_path()
    var dest:=folder.path_join("godot-qualification.json")
    if FileAccess.file_exists(dest):
        _finish("Godot receipt already exists; preserve original and use a new generation directory for retest")
        return
    var data:=_read_bounded(folder.path_join("qualification.json"))
    if data.is_empty():
        _finish("Missing Blender qualification receipt")
        return
    var source=JSON.parse_string(data.get_string_from_utf8())
    if not source is Dictionary or source.get("status","")!="pass" or source.get("production_admitted",true)!=false or not source.get("sha256") is Dictionary:
        _finish("Blender gate did not pass")
        return
    receipt_path=dest
    report["godot"]=Engine.get_version_info()["string"]
    report["source_receipt_sha256"]=FileAccess.get_sha256(folder.path_join("qualification.json"))
    for name in ["front_disc","rear_disc"]:
        var diameter:=.300 if name=="front_disc" else .230
        for suffix in [".glb","-roundtrip.glb"]:
            var filename: String=name+suffix
            var info:=_inspect(folder,filename,Vector3(diameter,.0045,diameter),str(source["sha256"].get(filename,"")))
            report["parts"].append(info)
            if info.has("error"):
                _finish(info["error"])
                return
    _finish()

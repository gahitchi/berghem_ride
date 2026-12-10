# SPDX-License-Identifier: GPL-3.0-only
extends RefCounted
const LIMIT := 8*1024*1024
const TOL := 0.0001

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

func inspect(folder: String, filename: String, expected: Vector3, expected_hash: String) -> Dictionary:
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
    return {"node":imported,"file":filename,"sha256":expected_hash,"dimensions_xyz_m":[bounds.size.x,bounds.size.y,bounds.size.z],"center_xyz_m":[bounds.get_center().x,bounds.get_center().y,bounds.get_center().z],"mesh_count":1}

# A local receipt is a consistency check, not an authenticated signature.
# Return both original GLBs or neither; caller owns detached nodes.
func load_pair(folder: String) -> Dictionary:
    if not folder.is_absolute_path():
        return {"error":"Expected absolute asset folder"}
    var source_bytes:=_read_bounded(folder.path_join("qualification.json"))
    var godot_bytes:=_read_bounded(folder.path_join("godot-qualification.json"))
    if source_bytes.is_empty() or godot_bytes.is_empty():
        return {"error":"Both qualification receipts required"}
    var source=JSON.parse_string(source_bytes.get_string_from_utf8())
    var receipt=JSON.parse_string(godot_bytes.get_string_from_utf8())
    if not source is Dictionary or not receipt is Dictionary:
        return {"error":"Invalid receipts"}
    if source.get("status","")!="pass" or source.get("production_admitted",true)!=false or not source.get("sha256") is Dictionary:
        return {"error":"Blender qualification missing"}
    var ctx:=HashingContext.new()
    if ctx.start(HashingContext.HASH_SHA256)!=OK or ctx.update(source_bytes)!=OK:
        return {"error":"Cannot hash source receipt"}
    if receipt.get("status","")!="pass" or receipt.get("production_admitted",true)!=false or receipt.get("scope","")!="brake envelope runtime import only" or receipt.get("source_receipt_sha256","")!=ctx.finish().hex_encode():
        return {"error":"Godot qualification missing or stale"}
    if receipt.get("godot","")!=Engine.get_version_info()["string"]:
        return {"error":"Godot version differs from qualified build"}
    var entries=receipt.get("parts",[])
    if not entries is Array or entries.size()!=4:
        return {"error":"Expected four qualified GLB entries"}
    var found: Dictionary={}
    for entry in entries:
        if not entry is Dictionary:
            return {"error":"Invalid asset entry"}
        var filename: String=str(entry.get("file",""))
        if filename not in ["front_disc.glb","rear_disc.glb","front_disc-roundtrip.glb","rear_disc-roundtrip.glb"] or found.has(filename):
            return {"error":"Unexpected or duplicate GLB entry"}
        if entry.get("wheel_attachment",false)!=true or entry.get("sha256","")!=source["sha256"].get(filename,"") or str(entry.get("sha256","")).length()!=64:
            return {"error":"Inconsistent asset entry"}
        found[filename]=true
    var nodes: Array[Node3D]=[]
    for name in ["front_disc","rear_disc"]:
        var diameter:=.300 if name=="front_disc" else .230
        var filename: String=name+".glb"
        var info:=inspect(folder,filename,Vector3(diameter,.0045,diameter),str(source["sha256"].get(filename,"")))
        if info.has("error"):
            for node in nodes:
                node.free()
            return info
        nodes.append(info["node"])
    return {"nodes":nodes}

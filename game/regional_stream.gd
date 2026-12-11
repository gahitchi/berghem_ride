# SPDX-License-Identifier: GPL-3.0-only
extends Node3D
# Visual-only bounded spatial residency. No Jolt bodies are created.
const CELL:=128.0
const LOAD_RADIUS:=180.0
const RETAIN_RADIUS:=240.0
const MAX_BYTES:=32*1024*1024
const MAX_RESIDENT:=96
const MAX_PAYLOAD:=96+65536*16+131072*20
const Reader=preload("res://regional_stream_reader.gd")
const SurfaceAppearance=preload("res://br01_surface_appearance.gd")
var reader=Reader.new()
var worker:=Thread.new()
var inflight: String=""
var stale_reads:=0
const COLORS={"road":Color(.25,.26,.28),"pedestrian":Color(.55,.53,.49),
    "buildings":Color(.67,.61,.52),"walls":Color(.53,.49,.42),
    "retaining":Color(.46,.45,.40),"terrain":Color(.25,.36,.19)}
var rows: Dictionary={}
var grid: Dictionary={}
var resident: Dictionary={}
var materials: Dictionary={}
var hidden_layers: Dictionary={}
var decoder: RefCounted
var origin:=PackedFloat64Array()
var root: String
var failed:=false
var configure_error: String=""
var load_count:=0
var unload_count:=0
var resident_bytes:=0
var pending:=0
var omitted_by_budget:=0

func _number(x: Variant) -> bool:
    return (x is int or x is float) and is_finite(float(x))

func _extent(v: Variant) -> bool:
    if not v is Array or v.size()!=4:
        return false
    for x in v:
        if not _number(x) or absf(float(x))>10000.0:
            return false
    return v[0]<=v[2] and v[1]<=v[3]

func _cells(b: Array) -> Array:
    var out: Array=[]
    for x in range(floori(float(b[0])/CELL),floori(float(b[2])/CELL)+1):
        for z in range(floori(float(b[1])/CELL),floori(float(b[3])/CELL)+1):
            out.append("%d,%d" % [x,z])
    return out

func _reject(reason: String) -> Dictionary:
    configure_error=reason
    push_error("Regional stream: "+reason)
    return {}

func configure(folder: String,expected_sha: String="",ride_architecture: bool=false) -> Dictionary:
    root=folder
    var file:=FileAccess.open(root.path_join("manifest.json"),FileAccess.READ)
    if file==null or file.get_length()>4*1024*1024:
        return _reject("Cannot open spatial manifest or manifest exceeds 4 MiB: "+root.path_join("manifest.json"))
    var raw:=file.get_buffer(file.get_length())
    file.close()
    if not expected_sha.is_empty():
        var hash:=HashingContext.new()
        hash.start(HashingContext.HASH_SHA256)
        hash.update(raw)
        if hash.finish().hex_encode()!=expected_sha:
            return _reject("Spatial manifest SHA-256 mismatch")
    var m=JSON.parse_string(raw.get_string_from_utf8())
    if not m is Dictionary or m.get("kind")!="regional_visual_spatial_package" or m.get("source_member_sha256")!="48f7bf0874ef823738408dc17cbcc8c8d5552a093744ac1e27b5ac6063ba850e" or m.get("production_admitted",true)!=false or m.get("collision_enabled",true)!=false or m.get("terrain_road_fusion",true)!=false or m.get("cell_size_m")!=CELL:
        return _reject("Spatial manifest schema, source identity or admission flags rejected")
    var o: Variant=m.get("origin_east_north_height")
    if not o is Array or o.size()!=3:
        return _reject("Spatial origin must have three coordinates")
    for value in o:
        if not _number(value):
            return _reject("Spatial origin contains invalid coordinate")
        origin.append(float(value))
    if not _extent(m.get("bounds_xz")) or not _number(m.get("view_height_candidate")):
        return _reject("Spatial bounds or initial height invalid")
    var batches: Variant=m.get("batches")
    if not batches is Array or batches.is_empty() or batches.size()>512:
        return _reject("Spatial batch count invalid")
    var pattern:=RegEx.new()
    pattern.compile("^batch-[0-9]{4}$")
    var refs:=0
    var total:=0
    for b in batches:
        if not b is Dictionary:
            return _reject("Spatial batch entry is not a dictionary")
        var id:=str(b.get("id",""))
        var layer:=str(b.get("layer",""))
        if pattern.search(id)==null or rows.has(id) or not COLORS.has(layer) or not _extent(b.get("bounds_xz")):
            return _reject("Spatial batch identity, layer or extent rejected: "+id)
        var size: Variant=b.get("payload_bytes")
        if not _number(size) or size!=floorf(float(size)) or size<96 or size>MAX_PAYLOAD or str(b.get("payload_sha256","")).length()!=64:
            return _reject("Spatial batch payload size or digest invalid: "+id+"")
        total+=int(size)
        if total>128*1024*1024:
            return _reject("Spatial package exceeds aggregate byte budget")
        rows[id]=b
        # Independently derive membership from every complete batch extent.
        for cell in _cells(b["bounds_xz"]):
            if not grid.has(cell):
                grid[cell]=[]
            grid[cell].append(id)
            refs+=1
            if grid.size()>4096 or refs>32768:
                return _reject("Spatial index exceeds cell/reference budget")
    var source_grid: Variant=m.get("cells")
    if total!=m.get("total_payload_bytes") or not source_grid is Dictionary or grid.size()!=source_grid.size():
        return _reject("Spatial index total byte count or cell count mismatch")
    for cell in grid:
        if not source_grid.has(cell) or grid[cell]!=source_grid[cell]:
            return _reject("Spatial index membership mismatch at cell "+str(cell))
    if not ClassDB.class_exists("BRDiagnosticMesh"):
        return _reject("Native BRDiagnosticMesh unavailable; import project and verify GDExtension")
    decoder=ClassDB.instantiate("BRDiagnosticMesh")
    if not decoder.has_method("render_visual_payload"):
        return _reject("Native render_visual_payload missing; rebuild the native extension")
    for layer in COLORS:
        if ride_architecture:
            materials[layer]=SurfaceAppearance.scenery(layer,COLORS[layer],true)
        else:
            var mat:=StandardMaterial3D.new()
            mat.albedo_color=COLORS[layer]
            mat.roughness=.9
            materials[layer]=mat
    return m

func toggle_layer(layer: String) -> bool:
    if not COLORS.has(layer):
        return false
    if hidden_layers.has(layer):
        hidden_layers.erase(layer)
    else:
        hidden_layers[layer]=true
    for id in resident:
        if rows[id]["layer"]==layer:
            resident[id].visible=not hidden_layers.has(layer)
    return not hidden_layers.has(layer)

func _distance(b: Array,p: Vector2) -> float:
    return Vector2(maxf(maxf(float(b[0])-p.x,0.0),p.x-float(b[2])),
        maxf(maxf(float(b[1])-p.y,0.0),p.y-float(b[3]))).length()

func update_focus(p: Vector2) -> void:
    if failed or decoder==null:
        return
    var ids: Dictionary={}
    for cell in _cells([p.x-RETAIN_RADIUS,p.y-RETAIN_RADIUS,p.x+RETAIN_RADIUS,p.y+RETAIN_RADIUS]):
        for id in grid.get(cell,[]):
            ids[id]=true
    var candidates: Array=[]
    for id in ids:
        var d:=_distance(rows[id]["bounds_xz"],p)
        if d<=LOAD_RADIUS or (resident.has(id) and d<=RETAIN_RADIUS):
            candidates.append({"id":id,"distance":d})
    candidates.sort_custom(func(a,b): return a["id"]<b["id"] if a["distance"]==b["distance"] else a["distance"]<b["distance"])
    var wanted: Dictionary={}
    var bytes:=0
    omitted_by_budget=0
    for item in candidates:
        var id: String=item["id"]
        var size:=int(rows[id]["payload_bytes"])
        if wanted.size()>=MAX_RESIDENT or bytes+size>MAX_BYTES:
            omitted_by_budget+=1
            continue
        wanted[id]=true
        bytes+=size
    for id in resident.keys():
        if not wanted.has(id):
            resident[id].free()
            resident.erase(id)
            resident_bytes-=int(rows[id]["payload_bytes"])
            unload_count+=1
    # Join only completed reads. A reset/pan may obsolete a result.
    # Mesh decoding and node creation remain on the main thread.
    if worker.is_started() and not worker.is_alive():
        var data: PackedByteArray=worker.wait_to_finish()
        var completed:=inflight
        inflight=""
        if wanted.has(completed):
            if not _install(completed,data):
                failed=true
                push_error("Regional visual batch rejected: "+completed)
                return
        else:
            stale_reads+=1
    pending=0
    for id in wanted:
        if resident.has(id):
            continue
        pending+=1
        if not worker.is_started():
            inflight=id
            if worker.start(reader.read_payload.bind(root.path_join(id+".brmesh"),int(rows[id]["payload_bytes"])),Thread.PRIORITY_LOW)!=OK:
                inflight=""
                failed=true
                push_error("Regional background read could not start")
                return

func _exit_tree() -> void:
    if worker.is_started():
        worker.wait_to_finish()
    inflight=""

func _install(id: String,data: PackedByteArray) -> bool:
    var row: Dictionary=rows[id]
    if data.size()!=int(row["payload_bytes"]):
        return false
    var mesh: ArrayMesh=decoder.render_visual_payload(data,str(row["payload_sha256"]),origin)
    if mesh==null:
        return false
    var a:=mesh.get_aabb()
    var observed=[a.position.x,a.position.z,a.end.x,a.end.z]
    for j in range(4):
        if absf(float(observed[j])-float(row["bounds_xz"][j]))>.002:
            return false
    var node:=MeshInstance3D.new()
    node.mesh=mesh
    node.material_override=materials[row["layer"]]
    node.visible=not hidden_layers.has(row["layer"])
    add_child(node)
    resident[id]=node
    resident_bytes+=int(row["payload_bytes"])
    load_count+=1
    return true

func stats() -> Dictionary:
    return {"resident_batches":resident.size(),"resident_payload_bytes":resident_bytes,
        "loads":load_count,"unloads":unload_count,"pending":pending,
        "omitted_by_budget":omitted_by_budget,"failed":failed,"collision_enabled":false,
        "inflight":inflight,"stale_reads":stale_reads,"inflight_bytes":0 if inflight.is_empty() else int(rows[inflight]["payload_bytes"])}

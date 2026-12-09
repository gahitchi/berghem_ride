# SPDX-License-Identifier: GPL-3.0-only
extends Node3D
const MAX_BYTES := 64 * 1024 * 1024
const MAX_PART_BYTES := 96 + 65536 * 16 + 131072 * 20
var world: RefCounted
var camera: Camera3D
var status: Label

func _ready() -> void:
    var hud := CanvasLayer.new()
    add_child(hud)
    status = Label.new()
    status.position = Vector2(16,16)
    hud.add_child(status)
    var args := OS.get_cmdline_user_args()
    if args.size() != 1:
        _fail("Provide one collection directory")
        return
    var folder: String = args[0]
    var f := FileAccess.open(folder.path_join("collection.json"),FileAccess.READ)
    if f == null or f.get_length() > 2*1024*1024:
        _fail("Collection manifest missing or oversized")
        return
    var manifest = JSON.parse_string(f.get_as_text())
    f.close()
    if not manifest is Dictionary or manifest.get("kind","") != "same_source_diagnostic_collection" or manifest.get("production_admitted",true) != false or manifest.get("terrain_road_fusion",true) != false:
        _fail("Only same-source diagnostic collection accepted")
        return
    var parts = manifest.get("parts",[])
    if not parts is Array or parts.size() < 1 or parts.size() > 128:
        _fail("Invalid part count")
        return
    var pattern := RegEx.new()
    pattern.compile("^[A-Za-z0-9_-]{1,100}$")
    var inputs: Array = []
    var total := 0
    for p in parts:
        if not p is Dictionary:
            _fail("Invalid part entry")
            return
        var id := str(p.get("id",""))
        if pattern.search(id) == null:
            _fail("Invalid part identity")
            return
        f = FileAccess.open(folder.path_join(id).path_join("mesh.brmesh"),FileAccess.READ)
        if f == null or f.get_length() > MAX_PART_BYTES or f.get_length() != int(p.get("payload_bytes",-1)):
            _fail("Part payload missing or invalid")
            return
        total += f.get_length()
        if total > MAX_BYTES:
            _fail("Collection byte budget exceeded")
            return
        inputs.append({"id":id,"data":f.get_buffer(f.get_length()),"sha256":str(p.get("payload_sha256",""))})
        f.close()
    if not ClassDB.class_exists("BRDiagnosticCollection"):
        _fail("Native collection bridge unavailable")
        return
    world = ClassDB.instantiate("BRDiagnosticCollection")
    if not world.load_parts(inputs):
        _fail("Native collection rejected")
        return
    var first := true
    var bounds := AABB()
    for p in world.render_parts():
        var node := MeshInstance3D.new()
        node.mesh = p["mesh"]
        if node.mesh == null:
            _fail("Missing presentation mesh")
            return
        add_child(node)
        if first:
            bounds = node.get_aabb()
            first = false
        else:
            bounds = bounds.merge(node.get_aabb())
    if first:
        _fail("Empty presentation collection")
        return
    camera = Camera3D.new()
    add_child(camera)
    var center := bounds.get_center()
    var extent := maxf(maxf(bounds.size.x,bounds.size.z),maxf(bounds.size.y,1))
    camera.far = maxf(1000,extent*8)
    camera.position = center+Vector3(extent,extent,extent)
    camera.look_at(center)
    camera.current = true
    var light := DirectionalLight3D.new()
    add_child(light)
    light.rotation_degrees = Vector3(-50,-30,0)
    status.text = "Same-source diagnostic collection | %d parts\nClick a surface for native collision provenance\nNot a fused or rideable world" % parts.size()

func _fail(reason: String) -> void:
    status.text = reason
    push_error(reason)
    get_tree().quit(1)

func _unhandled_input(event: InputEvent) -> void:
    if camera == null or world == null:
        return
    if event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
        var hit: Dictionary = world.raycast(camera.project_ray_origin(event.position),camera.project_ray_normal(event.position)*camera.far)
        if hit.get("valid",false) and hit.get("hit",false):
            status.text = "Part %s | triangle %d | source %d\n%s | normal %s\nDiagnostic only" % [hit["part_id"],hit["triangle_index"],hit["source_key"],str(hit["point"]),str(hit["normal"])]
        else:
            status.text = "No valid native hit"

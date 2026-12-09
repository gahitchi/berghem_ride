# SPDX-License-Identifier: GPL-3.0-only
extends Node3D
# Explicit diagnostic viewer: one mesh only. No gameplay or production admission.
const MAX_PAYLOAD := 96 + 65536 * 16 + 131072 * 20
const MAX_MANIFEST := 32 * 1024 * 1024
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
        _fail("Supply one compiled mesh directory after --")
        return
    var folder: String = args[0]
    var manifest_file := FileAccess.open(folder.path_join("manifest.json"),FileAccess.READ)
    if manifest_file == null or manifest_file.get_length() > MAX_MANIFEST:
        _fail("Missing or oversized manifest")
        return
    var parsed = JSON.parse_string(manifest_file.get_as_text())
    manifest_file.close()
    if not parsed is Dictionary or parsed.get("production_admitted",true) != false or parsed.get("diagnostic_geometry",false) != true:
        _fail("Only explicitly diagnostic geometry is accepted")
        return
    var file := FileAccess.open(folder.path_join("mesh.brmesh"),FileAccess.READ)
    if file == null or file.get_length() > MAX_PAYLOAD or file.get_length() != int(parsed.get("payload_bytes",-1)):
        _fail("Missing or mismatched mesh")
        return
    var data := file.get_buffer(file.get_length())
    file.close()
    if not ClassDB.class_exists("BRDiagnosticMesh"):
        _fail("Native mesh bridge unavailable")
        return
    world = ClassDB.instantiate("BRDiagnosticMesh")
    if not world.load_payload(data,str(parsed.get("payload_sha256",""))):
        _fail("Native checksum or geometry rejection")
        return
    var info: Dictionary = world.describe()
    var model := MeshInstance3D.new()
    model.mesh = world.render_mesh()
    if model.mesh == null:
        _fail("Presentation mesh unavailable")
        return
    var material := StandardMaterial3D.new()
    material.albedo_color = Color(0.37,0.48,0.39)
    material.roughness = 0.9
    model.material_override = material
    add_child(model)
    var b: PackedFloat64Array = info["local_bounds"]
    var center := Vector3((b[0]+b[3])/2,(b[1]+b[4])/2,(b[2]+b[5])/2)
    var extent := maxf(maxf(b[3]-b[0],b[4]-b[1]),maxf(b[5]-b[2],1.0))
    camera = Camera3D.new()
    add_child(camera)
    camera.far = maxf(1000.0,extent*8)
    camera.position = center + Vector3(extent,extent,extent)
    camera.look_at(center)
    camera.current = true
    var light := DirectionalLight3D.new()
    add_child(light)
    light.rotation_degrees = Vector3(-50,-30,0)
    status.text = "BergamoRide | C02 diagnostic mesh\n%d vertices / %d triangles\nClick surface to query native Jolt collision\nNot a production world" % [info["vertices"],info["triangles"]]

func _fail(message: String) -> void:
    push_error(message)
    status.text = message
    get_tree().quit(1)

func _unhandled_input(event: InputEvent) -> void:
    if camera == null or world == null:
        return
    if event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
        var o := camera.project_ray_origin(event.position)
        var d := camera.project_ray_normal(event.position) * camera.far
        var hit: Dictionary = world.raycast(o,d)
        if not hit.get("valid",false):
            status.text = "Native ray rejected"
        elif not hit.get("hit",false):
            status.text = "No native surface at selected point"
        else:
            status.text = "Native Jolt hit: triangle %d, source key %d\nPosition %s\nNormal %s\nDiagnostic only" % [hit["triangle_index"],hit["source_key"],str(hit["point"]),str(hit["normal"])]

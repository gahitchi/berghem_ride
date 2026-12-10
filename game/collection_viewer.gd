# SPDX-License-Identifier: GPL-3.0-only
extends Node3D
const MAX_BYTES := 64 * 1024 * 1024
const MAX_PART_BYTES := 96 + 65536 * 16 + 131072 * 20
var world: RefCounted
var camera: Camera3D
var status: Label
@export var ambient_mode := false
const Metrics = preload("res://diagnostic_metrics.gd")
var metrics = Metrics.new()
var metrics_label: Label
var orbit_center := Vector3.ZERO
var orbit_radius := 1.0
var orbit_angle := 0.0
var orbit_running := true
var focused := true
var refresh_elapsed := 0.0
var source_hash := ""
var part_count := 0

func _ready() -> void:
    var hud := CanvasLayer.new()
    add_child(hud)
    status = Label.new()
    status.position = Vector2(16,16)
    hud.add_child(status)
    var args := OS.get_cmdline_user_args()
    if args.is_empty() and ambient_mode:
        args = PackedStringArray(["res://ambient-collection"])
    if args.size() != 1:
        _fail("Provide one collection directory")
        return
    var folder: String = args[0]
    var f := FileAccess.open(folder.path_join("collection.json"),FileAccess.READ)
    if f == null or f.get_length() > 2*1024*1024:
        _fail("Collection manifest missing or oversized")
        return
    var manifest_text := f.get_as_text()
    source_hash = manifest_text.sha256_text()
    var manifest = JSON.parse_string(manifest_text)
    f.close()
    if not manifest is Dictionary or manifest.get("kind","") != "same_source_diagnostic_collection" or manifest.get("production_admitted",true) != false or manifest.get("terrain_road_fusion",true) != false:
        _fail("Only same-source diagnostic collection accepted")
        return
    var parts = manifest.get("parts",[])
    if not parts is Array or parts.size() < 1 or parts.size() > 128:
        _fail("Invalid part count")
        return
    part_count = parts.size()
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
    if ambient_mode:
        orbit_center = center
        orbit_radius = maxf(extent*1.35,2.0)
        status.text = "Ambient environment inspection | %d parts\nDiagnostic geometry only; no riding simulation" % part_count
        metrics_label = Label.new()
        metrics_label.position = Vector2(16,78)
        hud.add_child(metrics_label)
        var panel := HBoxContainer.new()
        hud.add_child(panel)
        panel.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_LEFT)
        panel.position.y = get_viewport().get_visible_rect().size.y-64
        get_viewport().size_changed.connect(func(): panel.position.y = get_viewport().get_visible_rect().size.y-64)
        var toggle := Button.new()
        toggle.text = "Pause orbit"
        toggle.custom_minimum_size = Vector2(120,54)
        panel.add_child(toggle)
        toggle.pressed.connect(func():
            orbit_running = not orbit_running
            toggle.text = "Pause orbit" if orbit_running else "Resume orbit")
        var save := Button.new()
        save.text = "Save receipt"
        save.custom_minimum_size = Vector2(120,54)
        panel.add_child(save)
        save.pressed.connect(_save_ambient)
        _orbit_pose()

func _orbit_pose() -> void:
    camera.position = orbit_center+Vector3(cos(orbit_angle)*orbit_radius,orbit_radius*0.55,sin(orbit_angle)*orbit_radius)
    camera.look_at(orbit_center)

func _process(delta: float) -> void:
    if not ambient_mode or camera == null or metrics_label == null or not focused:
        return
    metrics.frame()
    if orbit_running:
        orbit_angle = fposmod(orbit_angle+delta*TAU/60.0,TAU)
        _orbit_pose()
    refresh_elapsed += delta
    if refresh_elapsed >= 0.5:
        refresh_elapsed = 0
        var r: Dictionary = metrics.report("ambient_environment")
        metrics_label.text = "Frame p95 %.2f ms | Draw calls %d | Primitives %d" % [r["frame"]["p95_ms"],r["draw_calls"],r["rendered_primitives"]]

func _save_ambient() -> void:
    var r: Dictionary = metrics.report("ambient_environment")
    r["manifest_sha256_text"] = source_hash
    r["parts"] = part_count
    r["orbit_angle_rad"] = orbit_angle
    r["orbit_running"] = orbit_running
    var size := get_viewport().get_visible_rect().size
    r["viewport_pixels"] = [int(size.x),int(size.y)]
    r["production_admitted"] = false
    var path := "user://ambient-%d-%d.json" % [int(Time.get_unix_time_from_system()),Time.get_ticks_usec()]
    var file := FileAccess.open(path,FileAccess.WRITE)
    if file == null:
        status.text = "Receipt write failed"
        return
    file.store_string(JSON.stringify(r,"  ")+"\n")
    file.close()
    status.text = "Ambient receipt saved: "+path

func _notification(what: int) -> void:
    if what == NOTIFICATION_APPLICATION_FOCUS_OUT or what == NOTIFICATION_APPLICATION_PAUSED:
        focused = false
        metrics.suspend_frames()
    elif what == NOTIFICATION_APPLICATION_FOCUS_IN or what == NOTIFICATION_APPLICATION_RESUMED:
        focused = true
        metrics.suspend_frames()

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

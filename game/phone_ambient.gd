# SPDX-License-Identifier: GPL-3.0-only
extends Node3D
# A self-contained, touch-friendly native mesh/ambient smoke. No device sensors.
const Metrics = preload("res://diagnostic_metrics.gd")
var metrics = Metrics.new()
var world: RefCounted
var camera: Camera3D
var status: Label
var angle := 0.0
var elapsed := 0.0
var focused := true
var orbit := true
var ready_ok := false
var manifest_hash := ""
var geometry: Dictionary = {}
var ray_ok := false
var center := Vector3.ZERO
var radius := 1.0

func _ready() -> void:
    var hud := CanvasLayer.new()
    add_child(hud)
    var panel := VBoxContainer.new()
    hud.add_child(panel)
    panel.position=Vector2(12,12)
    status=Label.new()
    status.add_theme_font_size_override("font_size",22)
    panel.add_child(status)
    var pause := Button.new()
    pause.text="Pause / resume orbit"
    pause.custom_minimum_size=Vector2(300,54)
    panel.add_child(pause)
    pause.pressed.connect(func(): orbit=not orbit; metrics.suspend_frames())
    var copy := Button.new()
    copy.text="Copy diagnostic receipt"
    copy.custom_minimum_size=Vector2(300,54)
    panel.add_child(copy)
    copy.pressed.connect(func(): DisplayServer.clipboard_set(JSON.stringify(_receipt(),"  ")))
    var mf := FileAccess.open("res://phone-ground/manifest.json",FileAccess.READ)
    if mf==null:
        _fail("Missing packaged manifest"); return
    var raw:=mf.get_as_text()
    mf.close()
    manifest_hash=raw.sha256_text()
    var m=JSON.parse_string(raw)
    if not m is Dictionary or m.get("synthetic_geometry",false)!=true or m.get("production_admitted",true)!=false:
        _fail("Invalid synthetic scope"); return
    var f:=FileAccess.open("res://phone-ground/mesh.brmesh",FileAccess.READ)
    if f==null or f.get_length()>96+65536*16+131072*20 or f.get_length()!=int(m.get("payload_bytes",-1)):
        _fail("Invalid packaged mesh"); return
    var data:=f.get_buffer(f.get_length())
    f.close()
    if not ClassDB.class_exists("BRDiagnosticMesh"):
        _fail("Native extension unavailable"); return
    world=ClassDB.instantiate("BRDiagnosticMesh")
    if not world.load_payload(data,str(m.get("payload_sha256",""))):
        _fail("Native mesh rejected"); return
    var model:=MeshInstance3D.new()
    model.mesh=world.render_mesh()
    if model.mesh==null:
        _fail("Native presentation mesh missing"); return
    var mat:=StandardMaterial3D.new()
    mat.albedo_color=Color(.42,.55,.44)
    mat.roughness=.85
    model.material_override=mat
    add_child(model)
    var info: Dictionary=world.describe()
    geometry={"vertices":info["vertices"],"triangles":info["triangles"],"mesh_version":info["mesh_version"]}
    var hit: Dictionary=world.raycast(Vector3(10,5,0),Vector3(0,-10,0))
    ray_ok=hit.get("valid",false) and hit.get("hit",false) and absf(hit["point"].y)<.0001
    if not ray_ok:
        _fail("Native flat-station ray failed"); return
    var b:=model.get_aabb()
    center=b.get_center()
    radius=maxf(b.size.x,b.size.z)*.85
    camera=Camera3D.new()
    add_child(camera)
    camera.far=maxf(500,radius*6)
    camera.current=true
    var light:=DirectionalLight3D.new()
    add_child(light)
    light.rotation_degrees=Vector3(-50,-30,0)
    _camera()
    ready_ok=true
    _refresh()

func _fail(reason: String) -> void:
    status.text="Diagnostic failed: "+reason
    ready_ok=false
    set_process(false)

func _camera() -> void:
    camera.position=center+Vector3(cos(angle)*radius,radius*.65,sin(angle)*radius)
    camera.look_at(center)

func _receipt() -> Dictionary:
    var result: Dictionary=metrics.report("android_synthetic_ambient")
    result.merge({"native_mesh_and_ray_pass":ready_ok and ray_ok,"geometry":geometry,
        "manifest_sha256":manifest_hash,"viewport":[get_viewport().size.x,get_viewport().size.y],
        "orbit_enabled":orbit,"gameplay_verified":false,"real_geography":false})
    return result

func _refresh() -> void:
    var r: Dictionary=_receipt()
    status.text="BergamoRide | synthetic Android diagnostic\nNative mesh/ray: PASS | %d triangles\nFrame p95 %.2f ms | samples %d\nNo motorcycle or real-world data" % [geometry["triangles"],r["frame"]["p95_ms"],r["frame"]["count"]]

func _process(delta: float) -> void:
    if not ready_ok or not focused:
        metrics.suspend_frames()
        return
    metrics.frame()
    if orbit:
        angle=fposmod(angle+TAU*delta/60.0,TAU)
        _camera()
    elapsed+=delta
    if elapsed>=.5:
        elapsed=0
        _refresh()

func _notification(what: int) -> void:
    if what==NOTIFICATION_APPLICATION_FOCUS_OUT or what==NOTIFICATION_APPLICATION_PAUSED:
        focused=false
        metrics.suspend_frames()
    elif what==NOTIFICATION_APPLICATION_FOCUS_IN or what==NOTIFICATION_APPLICATION_RESUMED:
        focused=true
        metrics.suspend_frames()

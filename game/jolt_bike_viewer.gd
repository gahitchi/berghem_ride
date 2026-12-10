# SPDX-License-Identifier: GPL-3.0-only
extends Node3D
# Separate upstream comparison scene. No production or Zontes admission.
const Metrics = preload("res://diagnostic_metrics.gd")
const MAX_PAYLOAD := 96 + 65536*16 + 131072*20
var metrics = Metrics.new()
var world: RefCounted
var payload: PackedByteArray
var checksum := ""
var state: Dictionary = {}
var chassis: MeshInstance3D
var wheels: Array[MeshInstance3D] = []
var camera: Camera3D
var label: Label
var speed := 0.0
var assist := false
var progressive := false
var running := false
var focused := true
var failed := false
var gear := 0
var clutch := 0.0
var ticks := 4
var notice := ""
var perf_elapsed := 0.0
var perf_text := ""

func _ready() -> void:
    var hud := CanvasLayer.new()
    add_child(hud)
    label = Label.new()
    hud.add_child(label)
    label.position = Vector2(16,16)
    var args := OS.get_cmdline_user_args()
    while args.size()>0:
        var flag: String = args[-1]
        if flag=="--lean-assist" and not assist:
            assist=true
        elif flag=="--progressive-clutch" and not progressive:
            progressive=true
        else:
            break
        args.remove_at(args.size()-1)
    if args.size()<1 or args.size()>2:
        _fail("Supply engineering ground directory and optional initial speed")
        return
    if args.size()==2:
        if not args[1].is_valid_float():
            _fail("Invalid initial speed")
            return
        speed=args[1].to_float()
    if not is_finite(speed) or speed<0 or speed>20 or Engine.physics_ticks_per_second<=0 or 240%Engine.physics_ticks_per_second!=0:
        _fail("Invalid speed or tick schedule")
        return
    ticks=int(240/Engine.physics_ticks_per_second)
    var folder: String=args[0]
    var mf:=FileAccess.open(folder.path_join("manifest.json"),FileAccess.READ)
    if mf==null or mf.get_length()>32*1024*1024:
        _fail("Missing engineering manifest")
        return
    var m=JSON.parse_string(mf.get_as_text())
    mf.close()
    if not m is Dictionary or m.get("tile_id","")!="synthetic-engineering-ground-v1" or m.get("synthetic_geometry",false)!=true or m.get("production_admitted",true)!=false:
        _fail("Only synthetic engineering ground is permitted")
        return
    checksum=str(m.get("payload_sha256",""))
    var file:=FileAccess.open(folder.path_join("mesh.brmesh"),FileAccess.READ)
    if file==null or file.get_length()>MAX_PAYLOAD or file.get_length()!=int(m.get("payload_bytes",-1)):
        _fail("Invalid mesh")
        return
    payload=file.get_buffer(file.get_length())
    file.close()
    if not ClassDB.class_exists("BRJoltBike"):
        _fail("Native baseline extension unavailable")
        return
    world=ClassDB.instantiate("BRJoltBike")
    if not _reset():
        return
    var ground:=MeshInstance3D.new()
    ground.mesh=world.render_ground()
    if ground.mesh==null:
        _fail("Ground presentation unavailable")
        return
    ground.material_override=_material(Color(0.35,0.40,0.37))
    add_child(ground)
    chassis=MeshInstance3D.new()
    var box:=BoxMesh.new()
    box.size=Vector3(.30,.38,.76)
    chassis.mesh=box
    chassis.material_override=_material(Color(.93,.39,.10))
    add_child(chassis)
    for i in range(2):
        var wheel:=MeshInstance3D.new()
        var cylinder:=CylinderMesh.new()
        cylinder.top_radius=.30
        cylinder.bottom_radius=.30
        cylinder.height=.11
        wheel.mesh=cylinder
        wheel.material_override=_material(Color(.12,.12,.14))
        var mark:=MeshInstance3D.new()
        var mark_mesh:=BoxMesh.new()
        mark_mesh.size=Vector3(.035,.012,.12)
        mark.mesh=mark_mesh
        mark.position=Vector3(.14,.061,0)
        mark.material_override=_material(Color(.9,.8,.4))
        wheel.add_child(mark)
        add_child(wheel)
        wheels.append(wheel)
    camera=Camera3D.new()
    add_child(camera)
    camera.current=true
    camera.far=400
    var light:=DirectionalLight3D.new()
    add_child(light)
    light.rotation_degrees=Vector3(-50,-30,0)
    light.shadow_enabled=true
    _mirror()

func _material(color: Color) -> StandardMaterial3D:
    var mat:=StandardMaterial3D.new()
    mat.albedo_color=color
    mat.roughness=.85
    return mat

func _fail(reason: String) -> void:
    failed=true
    running=false
    set_physics_process(false)
    push_error(reason)
    label.text="BASELINE FAULT: "+reason

func _reset() -> bool:
    running=false
    gear=0
    clutch=0
    notice=""
    perf_text=""
    metrics.reset()
    if not world.load_ground(payload,checksum,speed,assist):
        _fail("Native baseline rejected")
        return false
    state=world.snapshot()
    if not state.get("valid",false):
        _fail("Invalid initial snapshot")
        return false
    return true

func _mirror() -> void:
    if failed or chassis==null or camera==null:
        return
    chassis.position=state["chassis"]["position"]
    chassis.quaternion=state["chassis"]["rotation"]
    for i in range(2):
        wheels[i].position=state["wheels"][i]["position"]
        wheels[i].quaternion=state["wheels"][i]["rotation"]
    camera.position=chassis.position+Vector3(-2.8,1.8,3.8)
    camera.look_at(chassis.position)
    var v: Vector3=state["velocity"]
    label.text=("Jolt motorcycle comparison | %s | tick %d\n"+
        "Lean impulses: %s | synthetic, not calibrated\n"+
        "W throttle | A/D steer | S/X front/rear brake | Q/E shift\n"+
        "C/V clutch | P pause | R reset | F2 clutch mode | F3 metrics\n"+
        "Speed %.1f km/h | lean %.1f deg | RPM %.0f | gear %d | clutch %.0f%%\n"+
        "Clutch: %s | no stall or ignition model\n%s\n%s") % [
        "RUNNING" if running else "PAUSED",state["tick"],"ON" if assist else "OFF",
        v.length()*3.6,rad_to_deg(float(state["lean_rad"])),state["rpm"],state["gear"],100*clutch,
        "progressive" if progressive else "binary",notice,perf_text]

func _physics_process(_delta: float) -> void:
    if not running or failed or not focused:
        return
    var steer:=float(Input.is_physical_key_pressed(KEY_A))-float(Input.is_physical_key_pressed(KEY_D))
    var throttle:=float(Input.is_physical_key_pressed(KEY_W))
    var front:=float(Input.is_physical_key_pressed(KEY_S))
    var rear:=float(Input.is_physical_key_pressed(KEY_X))
    var next_clutch:=clutch
    if gear!=int(state["gear"]):
        next_clutch=0
    else:
        var c:=Input.is_physical_key_pressed(KEY_C)
        var v:=Input.is_physical_key_pressed(KEY_V)
        if c and v:
            v=false
        if progressive:
            next_clutch=clampf(clutch+(float(v)-float(c))*2.0*ticks/240.0,0,1)
        elif c:
            next_clutch=0
        elif v:
            next_clutch=1
    var expected: int=state["tick"]
    var before:=Time.get_ticks_usec()
    if not world.step_ticks(expected,ticks,steer,throttle,front,rear,gear,next_clutch):
        _fail("Native step rejected")
        return
    var after:=Time.get_ticks_usec()
    state=world.snapshot()
    var done:=Time.get_ticks_usec()
    if not state.get("valid",false) or int(state["tick"])!=expected+ticks or int(state["gear"])!=gear or absf(float(state["clutch"])-next_clutch)>0.000001:
        _fail("Native acceptance mismatch")
        return
    clutch=next_clutch
    metrics.batch(after-before,done-after,ticks)
    var p: Vector3=state["chassis"]["position"]
    if p.x<0 or p.x>120 or absf(p.z)>6 or p.y<-.5:
        running=false
        notice="Left flat station. Reset with R."
    _mirror()

func _process(delta: float) -> void:
    if not running or failed or not focused:
        metrics.suspend_frames()
        return
    metrics.frame()
    perf_elapsed+=delta
    if perf_elapsed>=.5:
        perf_elapsed=0
        var r: Dictionary=metrics.report("jolt_bike_comparison")
        perf_text="Frame p95 %.2f ms | native batch p95 %.2f ms | snapshot p95 %.2f ms" % [r["frame"]["p95_ms"],r["native_batch"]["p95_ms"],r["snapshot"]["p95_ms"]]

func _unhandled_key_input(event: InputEvent) -> void:
    if failed or world==null or not focused or not (event is InputEventKey) or not event.pressed or event.echo:
        return
    match event.physical_keycode:
        KEY_P:
            running=not running
        KEY_R:
            if not _reset():
                return
        KEY_Q,KEY_E:
            if running and clutch==0 and gear==int(state["gear"]):
                gear=clampi(gear+(1 if event.physical_keycode==KEY_E else -1),0,6)
                notice=""
            else:
                notice="Shift requires running, clutch disengaged, no pending shift."
        KEY_F2:
            if not running and clutch==0 and gear==int(state["gear"]):
                progressive=not progressive
                notice=""
            else:
                notice="Pause and disengage clutch before changing mode."
        KEY_F3:
            var path:="user://jolt-bike-%d-%d.json" % [int(Time.get_unix_time_from_system()),Time.get_ticks_usec()]
            notice="Saved "+path if metrics.save("jolt_bike_comparison",path) else "Receipt write failed"
    _mirror()

func _notification(what: int) -> void:
    if what==NOTIFICATION_APPLICATION_FOCUS_OUT or what==NOTIFICATION_APPLICATION_PAUSED:
        focused=false
        running=false
        metrics.suspend_frames()
        if state.get("valid",false):
            gear=int(state["gear"])
            notice="Focus lost; pending shift cancelled."
            _mirror()
    elif what==NOTIFICATION_APPLICATION_FOCUS_IN or what==NOTIFICATION_APPLICATION_RESUMED:
        focused=true

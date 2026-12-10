# SPDX-License-Identifier: GPL-3.0-only
extends Node3D
# Diagnostic mechanical scene, no Godot physics nodes or balance controller.
const MAX_PAYLOAD := 96 + 65536 * 16 + 131072 * 20
const MAX_MANIFEST := 32 * 1024 * 1024
var rig: RefCounted
var body_nodes: Array[MeshInstance3D] = []
var data: PackedByteArray
var checksum := ""
var initial_speed := 0.0
var rounded_tread := false
var station := 1
var drivetrain := false
var rider_balance := false
var rider_body := false
var rider_feet := false
# Player setting: binary manual clutch unless explicitly opted in.
var progressive_clutch := false
var clutch_engagement := 0.0
var ignition := true
var requested_gear := 0
var shift_notice := ""
# Keyboard lever slew only; not a balance, auto-shift, or anti-stall assist.
const CLUTCH_RATE := 2.0
var state: Dictionary = {}
var running := false
var failed := false
var status: Label
var camera: Camera3D
var focused := true
var ticks_per_callback := 0
const Metrics = preload("res://diagnostic_metrics.gd")
var metrics = Metrics.new()
var metrics_elapsed := 0.0
var timing_text := ""

func _ready() -> void:
    var hud := CanvasLayer.new()
    add_child(hud)
    status = Label.new()
    status.position = Vector2(16,16)
    hud.add_child(status)
    var args := OS.get_cmdline_user_args()
    var seen_station := false
    while args.size() > 0:
        var flag: String = args[args.size()-1]
        if flag == "--rider-feet" and not rider_feet:
            rider_feet = true
        elif flag == "--rider-body" and not rider_body:
            rider_body = true
        elif flag == "--rider-balance" and not rider_balance:
            rider_balance = true
        elif flag == "--progressive-clutch" and not progressive_clutch:
            progressive_clutch = true
        elif flag == "--drivetrain" and not drivetrain:
            drivetrain = true
        elif flag == "--rounded-tread" and not rounded_tread:
            rounded_tread = true
        elif flag.begins_with("--station=") and not seen_station:
            var value := flag.substr(10)
            if not value.is_valid_int():
                _fail("Invalid station")
                return
            station = value.to_int()
            seen_station = true
        else:
            break
        args.remove_at(args.size()-1)
    if rider_feet and not rider_body:
        _fail("Feet mode requires rider body")
        return
    if rider_balance and not rounded_tread:
        _fail("Rider balance requires rounded tread mode")
        return
    if progressive_clutch and not drivetrain:
        _fail("Progressive clutch requires drivetrain mode")
        return
    if station < 1 or station > 10 or (station != 1 and not rounded_tread):
        _fail("Invalid station/contact mode")
        return
    if args.size() < 1 or args.size() > 2:
        _fail("Supply engineering ground directory and optional initial speed (m/s)")
        return
    if args.size() == 2:
        if not args[1].is_valid_float():
            _fail("Invalid initial speed")
            return
        initial_speed = args[1].to_float()
    if not is_finite(initial_speed) or initial_speed < 0 or initial_speed > 20:
        _fail("Initial speed must be 0–20 m/s")
        return
    if Engine.physics_ticks_per_second <= 0 or 240 % Engine.physics_ticks_per_second != 0:
        _fail("Non-integral native tick schedule")
        return
    ticks_per_callback = int(240 / Engine.physics_ticks_per_second)
    var folder: String = args[0]
    var mf := FileAccess.open(folder.path_join("manifest.json"),FileAccess.READ)
    if mf == null or mf.get_length() > MAX_MANIFEST:
        _fail("Engineering manifest missing or oversized")
        return
    var m = JSON.parse_string(mf.get_as_text())
    mf.close()
    if not m is Dictionary or m.get("tile_id","") != "synthetic-engineering-ground-v1" or m.get("synthetic_geometry",false) != true or m.get("production_admitted",true) != false:
        _fail("Only synthetic engineering ground is permitted")
        return
    checksum = str(m.get("payload_sha256",""))
    var file := FileAccess.open(folder.path_join("mesh.brmesh"),FileAccess.READ)
    if file == null or file.get_length() > MAX_PAYLOAD or file.get_length() != int(m.get("payload_bytes",-1)):
        _fail("Invalid engineering mesh payload")
        return
    data = file.get_buffer(file.get_length())
    file.close()
    if not ClassDB.class_exists("BRSyntheticRig"):
        _fail("Native rig extension unavailable")
        return
    rig = ClassDB.instantiate("BRSyntheticRig")
    if not _load_rig():
        _fail("Native rig rejected")
        return
    var ground := MeshInstance3D.new()
    ground.mesh = rig.render_ground()
    if ground.mesh == null:
        _fail("Native render mesh unavailable")
        return
    ground.material_override = material(Color(0.35,0.40,0.37))
    add_child(ground)
    for desc in rig.geometry():
        var node := MeshInstance3D.new()
        node.name = str(desc["name"])
        if desc["kind"] == "box":
            var shape := BoxMesh.new()
            shape.size = desc["size"]
            node.mesh = shape
            var color := Color(0.93,0.39,0.10) if desc["name"] == "chassis" else Color(0.30,0.47,0.70)
            if desc["name"] == "pelvis" or desc["name"] == "torso" or str(desc["name"]).begins_with("left_") or str(desc["name"]).begins_with("right_"):
                color = Color(0.60,0.57,0.48)
            node.material_override = material(color)
        else:
            var shape := CylinderMesh.new()
            shape.top_radius = desc["radius"]
            shape.bottom_radius = desc["radius"]
            shape.height = desc["height"]
            node.mesh = shape
            node.material_override = material(Color(0.12,0.12,0.14))
            # Nonphysical marker makes wheel spin visible.
            var marker := MeshInstance3D.new()
            var marker_mesh := BoxMesh.new()
            marker_mesh.size = Vector3(0.035,0.012,0.12)
            marker.mesh = marker_mesh
            marker.position = Vector3(0.14,shape.height*0.5+0.006,0)
            marker.material_override = material(Color(0.9,0.8,0.4))
            node.add_child(marker)
        add_child(node)
        body_nodes.append(node)
    camera = Camera3D.new()
    add_child(camera)
    camera.current = true
    camera.far = 400
    var light := DirectionalLight3D.new()
    add_child(light)
    light.rotation_degrees = Vector3(-50,-30,0)
    light.shadow_enabled = true
    state = rig.snapshot()
    _mirror()

func _load_rig() -> bool:
    ignition = true
    metrics.reset()
    timing_text = ""
    clutch_engagement = 0.0
    requested_gear = 0
    shift_notice = ""
    return rig.load_station_feet(data,checksum,initial_speed,rounded_tread,station,drivetrain,rider_balance,rider_body,rider_feet)

func material(color: Color) -> StandardMaterial3D:
    var mat := StandardMaterial3D.new()
    mat.albedo_color = color
    mat.roughness = 0.85
    return mat

func _fail(reason: String) -> void:
    failed = true
    running = false
    set_physics_process(false)
    push_error(reason)
    status.text = "RIG FAULT: " + reason + "\nClose scene and inspect terminal logs."

func _mirror() -> void:
    if not state.get("valid",false) or state["bodies"].size() != body_nodes.size():
        _fail("Snapshot invalid")
        return
    for i in range(body_nodes.size()):
        var row: Dictionary = state["bodies"][i]
        body_nodes[i].position = row["position"]
        body_nodes[i].quaternion = row["rotation"]
    var target: Vector3 = state["bodies"][0]["position"]
    # Fixed world-relative view, never modifies physical pose.
    camera.position = target + Vector3(-2.8,1.8,3.8)
    camera.look_at(target)
    var velocity: Vector3 = state["bodies"][0]["velocity"]
    var a: Dictionary = state["actuation"]
    status.text = ("Synthetic mechanical rig | %s | tick %d\n" +
        "W drive | A/D steer torque | S front brake | X rear brake | P pause | R reset\n" +
        "Speed %.2f km/h | steer %.2f deg | fork %.1f mm\n" +
        "Spring forces %.0f / %.0f N | drive %.1f Nm | brake limits %.1f / %.1f Nm\n" +
        "Synthetic rig, uncalibrated tires. Not the Zontes.") % [
        "RUNNING" if running else "PAUSED",state["tick"],velocity.length()*3.6,
        rad_to_deg(state["steering_rad"]),state["fork_displacement_m"]*1000,
        state["front"]["force_n"],state["rear"]["force_n"],a["drive_torque_nm"],
        a["front_brake_limit_nm"],a["rear_brake_limit_nm"]]
    status.text += "\nStation %d | contact mode: %s" % [state["station"],state["contact_mode"]]
    if rider_balance:
        var z: Dictionary = state["balance"]
        status.text += "\nA/D turn request | balance: %s | lean %.1f / %.1f deg | steer target %.1f deg" % [z["gate"],rad_to_deg(float(z["lean_rad"])),rad_to_deg(float(z["target_lean_rad"])),rad_to_deg(float(z["target_steer_rad"]))]
        status.text += "\nHandlebar %.2f Nm | steering-only balance" % z["torque_nm"]
    else:
        status.text += "\nRaw steering torque; balance disabled"
    if rider_body:
        var posture: Dictionary = state["rider"]
        status.text += "\nArrow keys: rider shift | rider %.0f kg | total %.0f kg" % [posture["mass_kg"],state["mass_kg"]]
        if posture["evaluated"]:
            status.text += "\nRelative roll %.1f / %.1f deg | pitch %.1f / %.1f deg" % [rad_to_deg(float(posture["roll"]["angle_rad"])),rad_to_deg(float(posture["roll"]["target_rad"])),rad_to_deg(float(posture["pitch"]["angle_rad"])),rad_to_deg(float(posture["pitch"]["target_rad"]))]
    if rider_feet:
        var feet: Array = state["rider"]["feet"]
        status.text += "\nHold F/G: left/right foot down | deployment %.0f / %.0f%%" % [100.0*float(feet[0]["deployment"]),100.0*float(feet[1]["deployment"])]
        status.text += "\nBoot contact candidates L/R: %s / %s (not load)" % [str(feet[0]["ground_contact_candidate"]),str(feet[1]["ground_contact_candidate"])]
    if drivetrain:
        var d: Dictionary = state["drivetrain"]
        var actual_gear := int(d["gear"])
        status.text += "\nW throttle | C disengage clutch | V engage clutch | Q/E shift down/up"
        status.text += "\nClutch setting: %s | F2 toggle while paused and disengaged" % ("progressive (hold C/V)" if progressive_clutch else "binary (C/V)")
        status.text += "\nRPM %.0f | gear %s | clutch %.0f%% engaged | axle %.1f Nm" % [float(d["engine_rad_s"])*60.0/TAU, "N" if actual_gear == 0 else str(actual_gear),100.0*clutch_engagement,d["wheel_nm"]]
        if actual_gear != requested_gear:
            status.text += " | requested gear %d" % requested_gear
        if not shift_notice.is_empty():
            status.text += "\n" + shift_notice
        var engine_status := "FIRING" if bool(d["firing"]) else ("STOPPED / COASTING" if not bool(d["starter_active"]) else "CRANKING")
        status.text += "\nI ignition | hold K starter | %s | ignition %s" % [engine_status,"ON" if ignition else "OFF"]
        if bool(d["starter_interlocked"]):
            status.text += " | starter blocked: neutral or disengage clutch"
        status.text += "\nSynthetic drivetrain; no auto clutch."
    else:
        status.text += "\nDirect torque diagnostic (no drivetrain)"
    if rounded_tread:
        var tires: Array = state["tires"]
        if tires[0]["evaluated"] and tires[1]["evaluated"]:
            status.text += "\nLast step tire loads %.0f / %.0f N | slip %.3f / %.3f | grip %.0f / %.0f%%" % [tires[0]["load_n"],tires[1]["load_n"],tires[0]["slip_ratio"],tires[1]["slip_ratio"],100*tires[0]["friction_utilization"],100*tires[1]["friction_utilization"]]

    if not timing_text.is_empty():
        status.text += "\n"+timing_text

func _process(delta: float) -> void:
    if failed or not focused or not running:
        metrics.suspend_frames()
        return
    metrics.frame()
    metrics_elapsed += delta
    if metrics_elapsed >= 0.5:
        metrics_elapsed = 0
        var r: Dictionary = metrics.report("rig_diagnostic")
        timing_text = "Frame p95 %.2f ms | native batch p95 %.2f ms | snapshot p95 %.2f ms" % [r["frame"]["p95_ms"],r["native_batch"]["p95_ms"],r["snapshot"]["p95_ms"]]

func _physics_process(_delta: float) -> void:
    if not running or failed or not focused:
        return
    var steer := float(Input.is_physical_key_pressed(KEY_A))-float(Input.is_physical_key_pressed(KEY_D))
    var drive := float(Input.is_physical_key_pressed(KEY_W))
    var front := float(Input.is_physical_key_pressed(KEY_S))
    var rear := float(Input.is_physical_key_pressed(KEY_X))
    var expected: int = state["tick"]
    var accepted := false
    var rider_left := 0.0
    var rider_forward := 0.0
    if rider_body:
        rider_left = float(Input.is_physical_key_pressed(KEY_LEFT))-float(Input.is_physical_key_pressed(KEY_RIGHT))
        rider_forward = float(Input.is_physical_key_pressed(KEY_UP))-float(Input.is_physical_key_pressed(KEY_DOWN))
    var foot_mask := 0
    if rider_feet:
        foot_mask = int(Input.is_physical_key_pressed(KEY_F)) + 2*int(Input.is_physical_key_pressed(KEY_G))
    var next_clutch := clutch_engagement
    var step_started := Time.get_ticks_usec()
    if drivetrain:
        var actual_gear := int(state["drivetrain"]["gear"])
        # A queued shift gets one fully disengaged native batch. Engagement
        # can only resume on a later callback, after the gear is accepted.
        if requested_gear != actual_gear:
            next_clutch = 0.0
        else:
            var disengage := Input.is_physical_key_pressed(KEY_C)
            var engage := Input.is_physical_key_pressed(KEY_V)
            if progressive_clutch:
                var lever := float(engage)-float(disengage)
                next_clutch = clampf(clutch_engagement+lever*CLUTCH_RATE*float(ticks_per_callback)/240.0,0.0,1.0)
            elif disengage:
                next_clutch = 0.0
            elif engage:
                next_clutch = 1.0
        accepted = rig.step_feet_ticks(expected,ticks_per_callback,steer,drive,front,rear,requested_gear,next_clutch,true,ignition,Input.is_physical_key_pressed(KEY_K),rider_left,rider_forward,foot_mask)
    else:
        accepted = rig.step_feet_ticks(expected,ticks_per_callback,steer,drive,front,rear,0,0.0,false,true,false,rider_left,rider_forward,foot_mask)
    var step_ended := Time.get_ticks_usec()
    if not accepted:
        _fail("Native step rejected")
        return
    state = rig.snapshot()
    var snapshot_ended := Time.get_ticks_usec()
    if not state.get("valid",false) or int(state["tick"]) != expected+ticks_per_callback:
        _fail("Native tick continuity failure")
        return
    if drivetrain:
        if int(state["drivetrain"]["gear"]) != requested_gear or not bool(state["drivetrain"]["evaluated"]) or absf(float(state["drivetrain"]["clutch_engagement"])-next_clutch)>0.000001:
            _fail("Drivetrain input acceptance mismatch")
            return
        clutch_engagement = next_clutch
    metrics.batch(step_ended-step_started,snapshot_ended-step_ended,ticks_per_callback)
    var p: Vector3 = state["bodies"][0]["position"]
    if not rounded_tread and (p.x < 0 or p.x > 120 or absf(p.z)>6 or p.y < -1):
        running = false
        _mirror()
        status.text += "\nStopped: rig left flat station. Reset with R."
        return
    _mirror()

func _unhandled_key_input(event: InputEvent) -> void:
    if failed or rig == null or not focused:
        return
    if event is InputEventKey and event.pressed and not event.echo:
        if event.physical_keycode == KEY_F3:
            var path := "user://rig-%d-%d.json" % [int(Time.get_unix_time_from_system()),Time.get_ticks_usec()]
            status.text += "\nSaved: "+path if metrics.save("rig_diagnostic",path) else "\nReceipt write failed"
        elif event.physical_keycode == KEY_P:
            running = not running
            _mirror()
        elif event.physical_keycode == KEY_R:
            running = false
            if not _load_rig():
                _fail("Reset failed")
                return
            state = rig.snapshot()
            _mirror()
        elif drivetrain and event.physical_keycode == KEY_I:
            ignition = not ignition
            _mirror()
        elif drivetrain and event.physical_keycode == KEY_F2:
            if running or clutch_engagement != 0.0 or requested_gear != int(state["drivetrain"]["gear"]):
                shift_notice = "Pause with clutch disengaged before changing clutch setting."
            else:
                progressive_clutch = not progressive_clutch
                shift_notice = ""
            _mirror()
        elif drivetrain and (event.physical_keycode == KEY_Q or event.physical_keycode == KEY_E):
            var actual_gear := int(state["drivetrain"]["gear"])
            if not running or clutch_engagement != 0.0 or requested_gear != actual_gear:
                shift_notice = "Shift requires running rig, fully disengaged clutch and no pending shift."
            else:
                var direction := 1 if event.physical_keycode == KEY_E else -1
                requested_gear = clampi(actual_gear+direction,0,6)
                shift_notice = ""
            _mirror()

func _notification(what: int) -> void:
    if what == NOTIFICATION_APPLICATION_FOCUS_OUT:
        focused = false
        metrics.suspend_frames()
        running = false
        if drivetrain and state.get("valid",false):
            requested_gear = int(state["drivetrain"]["gear"])
            shift_notice = "Focus lost; pending shift cancelled."
        if status != null and not failed and state.get("valid",false):
            _mirror()
    elif what == NOTIFICATION_APPLICATION_FOCUS_IN:
        focused = true

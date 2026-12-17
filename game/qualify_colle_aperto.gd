# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
# Exercise the actual road-preview scene using the verified session launcher.
# Headless functional integration, not graphical or complete ride qualification.
var scene
var checks: Array[String]=[]

func _initialize() -> void:
    call_deferred("_qualify")

func _hold(code: Key,pressed: bool) -> void:
    var e:=InputEventKey.new()
    e.keycode=code
    e.physical_keycode=code
    e.pressed=pressed
    Input.parse_input_event(e)
    Input.flush_buffered_events()

func _check(condition: bool,caption: String) -> bool:
    if condition:
        checks.append(caption)
        return true
    push_error("Colle Aperto smoke failed: "+caption)
    if is_instance_valid(scene):
        scene.running=false
        scene.set_physics_process(false)
        scene.set_process(false)
    for code in [KEY_Y,KEY_W,KEY_V,KEY_C,KEY_S,KEY_X,KEY_F,KEY_G]:
        _hold(code,false)
    quit(1)
    return false

func _step_ride() -> bool:
    var before: int=scene.state["tick"]
    scene._physics_process(1.0/60.0)
    scene._process(1.0/60.0)
    return not scene.failed and scene.running and not scene.fallen and not scene.left_available_surface and scene.state.get("valid",false) and int(scene.state["tick"])==before+4

func _both_wheels_supported() -> bool:
    var wheels: Array=scene.state["wheels"]
    return wheels.size()==2 and wheels[0].get("evaluated",false) and wheels[1].get("evaluated",false) and wheels[0].get("contact",false) and wheels[1].get("contact",false)

func _horizontal_speed() -> float:
    var velocity: Vector3=scene.state["velocity"]
    return Vector2(velocity.x,velocity.z).length()

func _check_mouse_look() -> bool:
    var before: int=scene.state["tick"]
    var button:=InputEventMouseButton.new()
    button.button_index=MOUSE_BUTTON_RIGHT
    var drag:=InputEventMouseMotion.new()
    drag.screen_relative=Vector2(230.0,-45.0)
    for mode in [0,2]:
        scene.ride_camera.mode=mode
        scene.ride_camera.reset()
        scene._process(1.0/60.0)
        var start: Transform3D=scene.camera.transform
        button.pressed=true
        scene._input(button)
        scene._input(drag)
        scene._process(1.0/60.0)
        var moved: bool=scene.camera.basis.z.dot(start.basis.z)<.90
        button.pressed=false
        scene._input(button)
        for i in range(45):
            scene._process(1.0/60.0)
        if not _check(moved and scene.camera.transform.is_equal_approx(start)
                and scene.state["tick"]==before and scene.actuators.steer==0.0
                and not scene.ride_camera.looking,"look_and_recenter_%d"%mode):
            return false
    scene.ride_camera.mode=0
    scene.ride_camera.reset()
    return true

func _qualify() -> void:
    var packed:=load("res://jolt_bike_viewer.tscn") as PackedScene
    if not _check(packed!=null,"scene_resource"):
        return
    scene=packed.instantiate()
    root.add_child(scene)
    scene.set_process(false)
    scene.set_physics_process(false)
    scene.notification(Node.NOTIFICATION_APPLICATION_FOCUS_IN)
    if not _check(not scene.failed and scene.road_preview and scene.powertrain_candidate and (scene.ride_location=="Colle Aperto" or scene.c04_visual_ready) and scene.state.get("valid",false) and scene.state["tick"]==0 and scene.session_menu!=null and scene.session_menu.visible and not scene.running,"actual_zone_scene_and_spawn"):
        return
    var c04: bool=scene.c04_visual_ready
    if "--physics-03" in OS.get_cmdline_user_args():
        if not _check(scene.state.get("physics03",false) and scene.state["wheels"][0].has("tyre"), "native_physics03"):
            return
    if "--response-02" in OS.get_cmdline_user_args() or "--physics-03" in OS.get_cmdline_user_args():
        if not _check(scene.state.get("response02", false), "native_response02"):
            return
    if c04:
        if not _check(not scene.support_requested and not scene.facades_requested and scene.visual_stream==null and scene.terrain_support_parts.is_empty(),"single_native_ground_no_legacy_overlays"):
            return
        var parts: Array=scene.corridor_parts
        var probes: Array=[{"id":"colle-aperto","probes":scene.c04_probes}] if parts.is_empty() else parts
        for part in probes:
            var misses:=0
            var examples: Array=[]
            var data: PackedByteArray=part["probes"]
            for offset in range(0,data.size(),12):
                var p:=Vector3(data.decode_float(offset),data.decode_float(offset+4),data.decode_float(offset+8))
                var support: int=scene.world.support_below(p+Vector3.UP*.05,.10)
                if support!=1 and (parts.is_empty() or support!=3):
                    misses+=1
                    if examples.size()<16:
                        examples.append([p.x,p.y,p.z])
            print("C04_NATIVE_GROUND_PROBES "+JSON.stringify({"part":part["id"],"samples":data.size()/12,"misses":misses,"first_misses":examples}))
            if not _check(data.size()>0 and misses==0,"native_ground_all_triangle_centroids_"+str(part["id"])):
                return
        var walls: PackedByteArray=scene.c04_wall_probes
        if not walls.is_empty():
            var collider: RefCounted=ClassDB.instantiate("BRDiagnosticMesh")
            if not _check(collider.load_payload(scene.payload,scene.checksum),"native_wall_payload"):
                return
            var wall_misses:=0
            for offset in range(0,walls.size(),24):
                var start:=Vector3(walls.decode_float(offset),walls.decode_float(offset+4),walls.decode_float(offset+8))
                var ray:=Vector3(walls.decode_float(offset+12),walls.decode_float(offset+16),walls.decode_float(offset+20))
                var hit: Dictionary=collider.raycast(start,ray)
                if not hit.get("hit",false) or absf(hit.get("fraction",0.0)-.5)>.02 or absf(hit["normal"].y)>.001:
                    wall_misses+=1
            print("C04_NATIVE_WALL_PROBES "+JSON.stringify({"samples":walls.size()/24,"misses":wall_misses}))
            if not _check(wall_misses==0,"native_retaining_wall_faces"):
                return
    elif not _check(scene.support_requested and scene.facades_requested and scene.terrain_visible and scene.visual_stream!=null and scene.roadside!=null and scene.streamed_layers.has("terrain"),"real_environment_layers"):
        return
    if not scene.terrain_support_sha.is_empty():
        if not _check(scene.state.get("terrain_support_parts",0)==scene.terrain_support_parts.size() and scene.terrain_probe_points.size()==scene.terrain_support_parts.size() and scene.terrain_probe_points.size()>0,"native_terrain_support_loaded"):
            return
        for probe in scene.terrain_probe_points:
            if not _check(scene.world.support_below(probe+Vector3.UP*.1,.2)==3,"native_terrain_raycast"):
                return
    # Poll the actual streamer while paused, yielding to its worker.
    var residency: Dictionary={}
    if not c04:
        var deadline:=Time.get_ticks_msec()+30000
        while Time.get_ticks_msec()<deadline:
            scene._process(1.0/60.0)
            if scene.failed or scene.visual_stream.stats()["pending"]==0:
                break
            await create_timer(.02).timeout
        residency=scene.visual_stream.stats()
        if not _check(not scene.failed and not residency["failed"] and residency["pending"]==0 and residency["resident_batches"]>0 and residency["omitted_by_budget"]==0,"nearby_scenery_residency"):
            return
    # Advance only the normal presentation clock, then exercise the actual
    # startup/ignition path with synthetic physical input and native ticks.
    for i in range(120):
        scene._process(1.0/60.0)
    if not _check(not scene.electrics.ack and not scene.session_menu.resume_button.disabled,"startup_ready"):
        return
    scene.session_menu.resume_button.pressed.emit()
    if not _check(scene.running and not scene.session_menu.visible,"menu_enters_ride"):
        return
    if scene.state.get("response02",false) and not _check_mouse_look():
        return
    _hold(KEY_F,true)
    _hold(KEY_G,true)
    _hold(KEY_Y,true)
    var starter_seen:=false
    var engine_started:=false
    for i in range(120):
        var before: int=scene.state["tick"]
        scene._physics_process(1.0/60.0)
        if not _check(not scene.failed and scene.running and scene.state["tick"]==before+4,"native_start_step_%03d"%i):
            return
        var electrical: Dictionary=scene.state.get("electrical_candidate",{})
        starter_seen=starter_seen or electrical.get("starter_active",false)
        engine_started=engine_started or electrical.get("engine_running",false)
        if engine_started:
            break
    _hold(KEY_Y,false)
    if not _check(starter_seen and engine_started,"native_engine_started"):
        return
    # Real keyboard control path: no direct torque, gear or velocity writes.
    # Stabilize in neutral, then select first with the clutch disengaged.
    _hold(KEY_S,true)
    _hold(KEY_X,true)
    for i in range(30):
        if not _check(_step_ride(),"neutral_settle_%02d"%i):
            return
    var shift:=InputEventKey.new()
    shift.keycode=KEY_E
    shift.physical_keycode=KEY_E
    shift.pressed=true
    scene._unhandled_key_input(shift)
    if not _check(_step_ride() and scene.state["gear"]==1 and scene.clutch==0,"native_first_gear"):
        return
    _hold(KEY_S,false)
    _hold(KEY_X,false)
    _hold(KEY_F,false)
    _hold(KEY_G,false)
    var start: Vector3=scene.state["chassis"]["position"]
    var heading:=Vector2(float(scene.road_spawn[2]),float(scene.road_spawn[3])).normalized()
    var progress:=0.0
    var drive_samples:=0
    var supported:=0
    var peak_speed:=0.0
    # Progressive clutch is the normal assisted keyboard setting. A bounded
    # throttle duty cycle uses actual held-key events, not analog injection.
    _hold(KEY_V,true)
    var c04_throttle:=true
    for i in range(240):
        # C04's uphill departure needs more than the legacy fixed 1/3 duty
        # cycle. Use actual binary keyboard commands and hysteresis around
        # a bounded low-speed target, not a velocity write or weaker gate.
        var current_speed:=_horizontal_speed()
        if c04:
            if current_speed>=1.15:
                c04_throttle=false
            elif current_speed<=0.95:
                c04_throttle=true
        _hold(KEY_W,(c04_throttle if c04 else i%6<2) and current_speed<2.5)
        if not _check(_step_ride(),"drive_step_%03d"%i):
            return
        drive_samples+=1
        supported+=int(_both_wheels_supported())
        var pos: Vector3=scene.state["chassis"]["position"]
        progress=Vector2(pos.x-start.x,pos.z-start.z).dot(heading)
        peak_speed=maxf(peak_speed,_horizontal_speed())
        if progress>=1.5 and _horizontal_speed()>=0.8 and scene.clutch>=0.99:
            break
        if not _check(progress<6.0,"drive_inside_initial_corridor_%03d"%i):
            return
    _hold(KEY_W,false)
    _hold(KEY_V,false)
    var before_brake:=_horizontal_speed()
    var contact_fraction:=float(supported)/maxf(1.0,float(drive_samples))
    print("COLLE_APERTO_DRIVE "+JSON.stringify({"forward_m":progress,"peak_speed_m_s":peak_speed,"before_brake_m_s":before_brake,"drive_samples":drive_samples,"both_wheel_contact_fraction":contact_fraction,"clutch":scene.clutch}))
    if not _check(progress>=1.5 and before_brake>=0.8 and scene.clutch>=0.99 and contact_fraction>=0.90,"powered_forward_movement"):
        return
    # Normal keyboard clutch release and both brakes. No reset or artificial
    # velocity clamp is permitted until after the observed stop.
    _hold(KEY_C,true)
    _hold(KEY_S,true)
    _hold(KEY_X,true)
    for i in range(180):
        if not _check(_step_ride(),"brake_step_%03d"%i):
            return
        if scene.clutch<=0.001 and _horizontal_speed()<=0.15 and _both_wheels_supported():
            break
    var after_brake:=_horizontal_speed()
    var stopped_position: Vector3=scene.state["chassis"]["position"]
    var total_forward:=Vector2(stopped_position.x-start.x,stopped_position.z-start.z).dot(heading)
    print("COLLE_APERTO_BRAKE "+JSON.stringify({"after_brake_m_s":after_brake,"total_forward_m":total_forward,"clutch":scene.clutch}))
    if not _check(after_brake<=0.15 and after_brake<before_brake*0.25 and scene.clutch<=0.001 and _both_wheels_supported() and total_forward>=1.0 and total_forward<=9.0,"native_braking_and_stop"):
        return
    _hold(KEY_C,false)
    _hold(KEY_S,false)
    _hold(KEY_X,false)
    var tick_before_pause: int=scene.state["tick"]
    scene.request_pause()
    scene._physics_process(1.0/60.0)
    if not _check(scene.session_menu.visible and not scene.running and scene.state["tick"]==tick_before_pause,"pause_stops_native_ticks"):
        return
    _hold(KEY_F,false)
    _hold(KEY_G,false)
    scene.session_menu.restart_button.pressed.emit()
    if not _check(not scene.failed and not scene.running and scene.state["tick"]==0 and scene.state["gear"]==0 and scene.session_menu.visible,"native_restart_at_spawn"):
        return
    if not scene.terrain_support_sha.is_empty():
        if not _check(scene.state.get("terrain_support_parts",0)==scene.terrain_support_parts.size(),"native_terrain_restored_after_reset"):
            return
    print(JSON.stringify({"terrain_support_parts":scene.state.get("terrain_support_parts",0),"scope":"c04_continuous_ground_runtime_smoke" if c04 else "colle_aperto_runtime_smoke","c04_native_probe_count":scene.c04_probes.size()/12 if c04 else 0,"c04_native_wall_probe_count":scene.c04_wall_probes.size()/24 if c04 else 0,"passed":true,"checks":checks,"road_sha256":scene.checksum,"residency":residency,"starter_observed":starter_seen,"engine_started":engine_started,"powered_drive_verified":true,"brake_stop_verified":true,"forward_m":progress,"total_forward_m":total_forward,"before_brake_m_s":before_brake,"after_brake_m_s":after_brake,"both_wheel_contact_fraction":contact_fraction,"graphical_verified":false,"gameplay_verified":false}))
    scene.free()
    quit(0)

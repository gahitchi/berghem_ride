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

func _qualify() -> void:
    var packed:=load("res://jolt_bike_viewer.tscn") as PackedScene
    if not _check(packed!=null,"scene_resource"):
        return
    scene=packed.instantiate()
    root.add_child(scene)
    scene.set_process(false)
    scene.set_physics_process(false)
    scene.notification(Node.NOTIFICATION_APPLICATION_FOCUS_IN)
    if not _check(not scene.failed and scene.road_preview and scene.powertrain_candidate and scene.ride_location=="Colle Aperto" and scene.state.get("valid",false) and scene.state["tick"]==0 and scene.session_menu!=null and scene.session_menu.visible and not scene.running,"actual_zone_scene_and_spawn"):
        return
    if not _check(scene.support_requested and scene.facades_requested and scene.terrain_visible and scene.visual_stream!=null and scene.roadside!=null and scene.streamed_layers.has("terrain"),"real_environment_layers"):
        return
    # Poll the actual streamer while paused, yielding to its worker.
    var deadline:=Time.get_ticks_msec()+30000
    while Time.get_ticks_msec()<deadline:
        scene._process(1.0/60.0)
        if scene.failed or scene.visual_stream.stats()["pending"]==0:
            break
        await create_timer(.02).timeout
    var residency: Dictionary=scene.visual_stream.stats()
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
    print(JSON.stringify({"scope":"colle_aperto_runtime_smoke","passed":true,"checks":checks,"road_sha256":scene.checksum,"residency":residency,"starter_observed":starter_seen,"engine_started":engine_started,"graphical_verified":false,"gameplay_verified":false}))
    scene.free()
    quit(0)

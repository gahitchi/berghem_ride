# SPDX-License-Identifier: GPL-3.0-only
extends "res://qualify_colle_aperto.gd"
# Short keyboard launch with a native batch and normal HUD per rendered frame.
# Keep separate from both the long renderer replay and continuous native gate.

func _qualify() -> void:
    root.content_scale_mode = Window.CONTENT_SCALE_MODE_VIEWPORT
    root.content_scale_size = Vector2i(1920,1080)
    root.content_scale_aspect = Window.CONTENT_SCALE_ASPECT_KEEP
    await process_frame
    scene=load("res://jolt_bike_viewer.tscn").instantiate()
    root.add_child(scene)
    scene.set_process(false)
    scene.set_physics_process(false)
    scene.notification(Node.NOTIFICATION_APPLICATION_FOCUS_IN)
    if not _check(scene.c04_visual_ready and not scene.failed and scene.keyboard_riding,"loaded"):
        return
    scene.ride_camera.mode=2
    scene.session_menu.resume_button.pressed.emit()
    for key in [KEY_F,KEY_G,KEY_Y]:
        _hold(key,true)
    for i in range(120):
        if not _check(_step_ride(),"starter"): return
        if scene.state.electrical_candidate.engine_running: break
    if not _check(scene.state.electrical_candidate.engine_running,"running"): return
    _hold(KEY_Y,false)
    _hold(KEY_S,true)
    _hold(KEY_X,true)
    for i in range(90):
        if not _check(_step_ride(),"settle"): return
        await RenderingServer.frame_post_draw
    var e=InputEventKey.new()
    e.physical_keycode=KEY_E
    e.keycode=KEY_E
    e.pressed=true
    scene._unhandled_key_input(e)
    if not _check(_step_ride() and scene.state.gear==1,"first"): return
    for key in [KEY_F,KEY_G,KEY_S,KEY_X]:
        _hold(key,false)
    _hold(KEY_V,true)
    var start:Vector3=scene.chassis.position
    var times=PackedFloat64Array()
    var peak=0
    var throttle=true
    var last=Time.get_ticks_usec()
    for i in range(300):
        if _horizontal_speed()>=1.15: throttle=false
        if _horizontal_speed()<=.95: throttle=true
        _hold(KEY_W,throttle)
        if not _check(_step_ride(),"launch"): return
        await RenderingServer.frame_post_draw
        var now=Time.get_ticks_usec()
        times.append((now-last)/1000.0)
        last=now
        peak=maxi(peak,RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_VIDEO_MEM_USED))
    _hold(KEY_W,false)
    _hold(KEY_V,false)
    var distance=start.distance_to(scene.chassis.position)
    var size=root.get_texture().get_image().get_size()
    if not _check(distance>1.5 and size==Vector2i(1920,1080),"departure"): return
    var output=FileAccess.open(OS.get_environment("CAPTURE_DIR")+"/metrics.json",FileAccess.WRITE)
    output.store_string(JSON.stringify({"resolution":[size.x,size.y],"peak_bytes":peak,"ms":times,"gpu":RenderingServer.get_video_adapter_name(),"displacement_m":distance,"ticks_per_frame":4}))
    output.close()
    scene.running=false
    scene.ride_audio.suspend()
    scene.queue_free()
    await process_frame
    await process_frame
    quit(0)

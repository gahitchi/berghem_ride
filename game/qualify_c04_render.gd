# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree

const Viewer = preload("res://jolt_bike_viewer.tscn")
const Metrics = preload("res://diagnostic_metrics.gd")

func _initialize() -> void:
    call_deferred("_measure")

func _measure() -> void:
    var config := JSON.parse_string(OS.get_environment("BERGAMORIDE_RENDER_MEASURE")) as Dictionary
    if config.is_empty():
        _stop("Missing render measurement configuration")
        return
    var smoke: bool = config["smoke"]
    var scene = Viewer.instantiate()
    root.add_child(scene)
    if scene.failed or not scene.c04_visual_ready or scene.camera == null:
        _stop("The verified C04 scene did not load")
        return
    # Keep the normal scenery, rider, lighting and HUD. Sweep the existing
    # presentation camera from a known ride spawn with the bike parked.
    scene.set_process(false)
    scene.set_physics_process(false)
    scene.session_menu.hide()
    var backdrop_visible: bool = config["backdrop_visible"]
    var backdrop_nodes := 0
    for child in scene.get_children():
        if child.has_meta(&"c04_distant_scenery"):
            child.visible = backdrop_visible
            backdrop_nodes += 1
    if backdrop_nodes != 2:
        _stop("Expected the two verified panorama layers")
        return
    var viewport := root.get_viewport_rid()
    var adapter := RenderingServer.get_video_adapter_name()
    var renderer := RenderingServer.get_current_rendering_method()
    if not smoke and (not adapter.contains("RTX 4050") or renderer != "forward_plus"):
        _stop("Expected RTX 4050 and Forward+, got %s (%s)" % [adapter, renderer])
        return
    if not smoke:
        RenderingServer.viewport_set_measure_render_time(viewport, true)
    var clock_start := Time.get_ticks_usec()
    var warmup: float = config["warmup_s"]
    var duration: float = config["sample_s"]
    var frames := PackedFloat64Array()
    var cpu_frames := PackedFloat64Array()
    var gpu_frames := PackedFloat64Array()
    var draw_calls_peak := 0
    var primitives_peak := 0
    var memory_peak_bytes := 0
    var active_usec := 0
    var window_size := Vector2i.ZERO
    var viewport_size := Vector2i.ZERO
    var view: String = config["view"]
    while true:
        await process_frame
        var now := Time.get_ticks_usec()
        var elapsed := (now - clock_start) / 1000000.0
        var phase := fposmod(elapsed - warmup, 6.0) / 6.0
        var glance := 0.0
        if view == "panorama":
            # Face the lower city for most of this view, with a slow pan.
            glance = 0.85 + 0.15 * cos(TAU * phase)
        elif view == "sweep":
            glance = sin(TAU * phase)
        if view == "castle":
            scene.present_castle_overlook(.48*sin(TAU*phase))
        else:
            scene.ride_camera.present(scene.camera, scene.chassis, scene.wheels, 1.0 / 60.0, glance)
        if elapsed < warmup:
            continue
        if not smoke:
            window_size = root.size
            viewport_size = Vector2i(root.get_texture().get_size())
            if window_size != Vector2i(1920, 1080) or viewport_size != window_size or not root.has_focus():
                _stop("Keep the 1920 × 1080 benchmark window focused and unobscured. Window %s, viewport %s, focus %s" % [window_size, viewport_size, root.has_focus()])
                return
        if active_usec > 0:
            frames.append((now - active_usec) / 1000.0)
            if not smoke:
                cpu_frames.append(RenderingServer.viewport_get_measured_render_time_cpu(viewport))
                gpu_frames.append(RenderingServer.viewport_get_measured_render_time_gpu(viewport))
                draw_calls_peak = maxi(draw_calls_peak, int(Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME)))
                primitives_peak = maxi(primitives_peak, int(Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME)))
                memory_peak_bytes = maxi(memory_peak_bytes, int(Performance.get_monitor(Performance.RENDER_VIDEO_MEM_USED)))
        active_usec = now
        if elapsed >= warmup + duration:
            break
    if frames.size() < 5 or (not smoke and (gpu_frames.count(0.0) > gpu_frames.size() / 4 or memory_peak_bytes == 0)):
        _stop("Renderer did not return usable samples")
        return
    var metrics := Metrics.new()
    print("C04_RENDER_MEASURE " + JSON.stringify({
        "godot": Engine.get_version_info()["string"], "adapter": adapter, "renderer": renderer,
        "driver": RenderingServer.get_current_rendering_driver_name(), "display": DisplayServer.get_name(),
        "window_px": [window_size.x, window_size.y], "viewport_px": [viewport_size.x, viewport_size.y],
        "vsync_mode": DisplayServer.window_get_vsync_mode(), "scaling_3d": root.scaling_3d_scale,
        "spawn": scene.road_spawn, "view": view, "backdrop_visible": backdrop_visible,
        "frames": metrics.stats(frames),
        "viewport_cpu": metrics.stats(cpu_frames), "viewport_gpu": metrics.stats(gpu_frames),
        "draw_calls_peak": draw_calls_peak if not smoke else null,
        "rendered_primitives_peak": primitives_peak if not smoke else null,
        "godot_video_mem_peak_bytes": memory_peak_bytes if not smoke else null,
    }))
    quit()

func _stop(reason: String) -> void:
    push_error(reason)
    quit(1)

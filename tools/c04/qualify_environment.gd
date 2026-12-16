# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree

const RideScene = preload("res://jolt_bike_viewer.tscn")

func _initialize() -> void:
    call_deferred("_launch")

func _launch() -> void:
    var ride := RideScene.instantiate()
    root.add_child(ride)
    if ride.failed or not ride.c04_visual_ready or not ride.state.get("valid", false):
        push_error("Environment qualification could not load the archived ride.")
        quit(1)
        return
    var fly: InspectionCamera
    var mode := OS.get_environment("BR_ENVIRONMENT_QUALIFICATION_MODE")
    if mode == "viewer":
        ride.process_mode = Node.PROCESS_MODE_DISABLED
        ride.label.get_parent().hide()
        ride.chassis.hide()
        for wheel in ride.wheels:
            wheel.hide()
        ride.ride_audio.suspend()
        fly = InspectionCamera.new()
        var heading := Vector3(ride.road_spawn[2], 0.0, ride.road_spawn[3])
        fly.position = ride.chassis.position + Vector3.UP * 1.8
        fly.motion.set_angles(atan2(-heading.x, -heading.z), deg_to_rad(-7.0))
        fly.far = ride.camera.far
        root.add_child(fly)
    var overlay := PerformanceOverlay.new()
    root.add_child(overlay)
    if OS.get_environment("BR_ENVIRONMENT_QUALIFICATION_SMOKE") == "1":
        var deadline := Time.get_ticks_msec() + 700
        while Time.get_ticks_msec() < deadline:
            await process_frame
        var toggle := InputEventKey.new()
        toggle.pressed = true
        toggle.physical_keycode = KEY_F9
        overlay._input(toggle)
        var hidden := not overlay.visible
        overlay._input(toggle)
        if not hidden or not overlay.visible or overlay.fps <= 0.0:
            push_error("Performance overlay smoke check failed.")
            quit(2)
            return
        if fly != null and not fly.check_controls():
            push_error("Free camera smoke check failed.")
            quit(3)
            return
        if mode == "ride":
            ride.request_resume()
            var resumed: bool = ride.running
            ride.request_pause()
            if not resumed or ride.running:
                push_error("Archived ride resume and pause smoke check failed.")
                quit(4)
                return
        print(JSON.stringify({
            "mode":mode, "ready":true, "graphics":DisplayServer.get_name(),
            "render_method":RenderingServer.get_current_rendering_method(),
            "viewport_px":[root.size.x,root.size.y], "draw_calls":overlay.draw_calls,
            "vram_bytes":overlay.vram, "fps":overlay.fps, "frame_ms":overlay.frame_ms,
            "free_camera":fly != null, "overlay":overlay.readout.text,
        }))
        quit()


class PerformanceOverlay extends CanvasLayer:
    var readout := Label.new()
    var last_usec := 0
    var frames := 0
    var fps := 0.0
    var frame_ms := 0.0
    var vram := 0
    var draw_calls := 0

    func _ready() -> void:
        layer = 20
        var panel := PanelContainer.new()
        panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
        add_child(panel)
        panel.set_anchors_and_offsets_preset(Control.PRESET_TOP_RIGHT)
        panel.offset_right = -12
        panel.offset_left = -219
        panel.position.y = 12
        var style := StyleBoxFlat.new()
        style.bg_color = Color(0.035, 0.047, 0.06, 0.88)
        style.content_margin_left = 10
        style.content_margin_right = 10
        style.content_margin_top = 6
        style.content_margin_bottom = 6
        panel.add_theme_stylebox_override("panel", style)
        readout.mouse_filter = Control.MOUSE_FILTER_IGNORE
        readout.add_theme_font_size_override("font_size", 14)
        readout.text = "Performance  ·  F9\nSampling…"
        panel.add_child(readout)
        last_usec = Time.get_ticks_usec()

    func _input(event: InputEvent) -> void:
        if event is InputEventKey and event.pressed and not event.echo and event.physical_keycode == KEY_F9:
            visible = not visible
            frames = 0
            last_usec = Time.get_ticks_usec()
            get_viewport().set_input_as_handled()

    func _process(_delta: float) -> void:
        if not visible:
            return
        var now := Time.get_ticks_usec()
        frames += 1
        var elapsed := now - last_usec
        if elapsed < 500_000:
            return
        frame_ms = elapsed / (1000.0 * frames)
        fps = 1000.0 / frame_ms
        vram = RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_VIDEO_MEM_USED)
        draw_calls = RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)
        var video := "n/a" if vram <= 0 else "%.0f MiB" % (vram / 1048576.0)
        var calls := "n/a" if DisplayServer.get_name() == "headless" else str(draw_calls)
        readout.text = "%.1f FPS  ·  %.2f ms/frame\nVRAM %s  ·  Draws %s\nF9 performance" % [fps, frame_ms, video, calls]
        frames = 0
        last_usec = now


class InspectionCamera extends Camera3D:
    const FlyMotion = preload("res://inspection_fly_camera.gd")
    const HUD_CONTROLS = "WASD move  ·  Q/E down/up  ·  Mouse look\nWheel or –/= speed  ·  Shift fast  ·  Ctrl slow\nEsc release  ·  Right click capture  ·  Home reset  ·  F1 hide"
    var motion := FlyMotion.new()
    var home_position := Vector3.ZERO
    var home_angles := Vector2.ZERO
    var hint := Label.new()

    func _ready() -> void:
        current = true
        near = 0.05
        home_position = position
        home_angles = Vector2(motion.yaw, motion.pitch)
        basis = motion.orientation()
        var hud := CanvasLayer.new()
        add_child(hud)
        hud.add_child(hint)
        hint.position = Vector2(14, 12)
        hint.mouse_filter = Control.MOUSE_FILTER_IGNORE
        hint.add_theme_constant_override("outline_size", 6)
        hint.add_theme_color_override("font_outline_color", Color(0.02, 0.03, 0.04))
        _describe()

    func _notification(what: int) -> void:
        if what == NOTIFICATION_APPLICATION_FOCUS_OUT:
            Input.mouse_mode = Input.MOUSE_MODE_VISIBLE

    func _input(event: InputEvent) -> void:
        if event is InputEventMouseButton and event.pressed:
            if event.button_index == MOUSE_BUTTON_RIGHT:
                Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
            elif event.button_index == MOUSE_BUTTON_WHEEL_UP:
                _speed(1.0)
            elif event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
                _speed(-1.0)
        elif event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
            motion.look(event.relative)
            basis = motion.orientation()
        elif event is InputEventKey and event.pressed and not event.echo:
            match event.physical_keycode:
                KEY_ESCAPE:
                    Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
                KEY_MINUS:
                    _speed(-1.0)
                KEY_EQUAL:
                    _speed(1.0)
                KEY_HOME:
                    position = home_position
                    motion.set_angles(home_angles.x, home_angles.y)
                    basis = motion.orientation()
                    _describe()
                KEY_F1:
                    hint.visible = not hint.visible

    func _process(delta: float) -> void:
        if not get_window().has_focus() or Input.mouse_mode != Input.MOUSE_MODE_CAPTURED:
            return
        var intent := Vector3(
            float(Input.is_physical_key_pressed(KEY_D)) - float(Input.is_physical_key_pressed(KEY_A)),
            float(Input.is_physical_key_pressed(KEY_E)) - float(Input.is_physical_key_pressed(KEY_Q)),
            float(Input.is_physical_key_pressed(KEY_S)) - float(Input.is_physical_key_pressed(KEY_W)))
        if intent != Vector3.ZERO:
            position += motion.displacement(intent, delta, Input.is_physical_key_pressed(KEY_SHIFT),
                Input.is_physical_key_pressed(KEY_CTRL))
            _describe()

    func _speed(steps: float) -> void:
        motion.scale_speed(steps)
        _describe()

    func _describe() -> void:
        hint.text = "Free camera  ·  %.1f m/s\nLocal X %.1f  Y %.1f  Z %.1f m\n%s" % [
            motion.speed_m_s, position.x, position.y, position.z, HUD_CONTROLS]

    func check_controls() -> bool:
        var speed := motion.speed_m_s
        var wheel := InputEventMouseButton.new()
        wheel.pressed = true
        wheel.button_index = MOUSE_BUTTON_WHEEL_UP
        _input(wheel)
        var forward: Vector3 = motion.displacement(Vector3.FORWARD, 1.0)
        position += forward
        var home := InputEventKey.new()
        home.pressed = true
        home.physical_keycode = KEY_HOME
        _input(home)
        return current and is_equal_approx(motion.speed_m_s, speed * 1.25) and not forward.is_zero_approx() and position.is_equal_approx(home_position)

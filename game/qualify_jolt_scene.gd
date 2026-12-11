# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
# Test the actual interactive scene, not a second implementation of its logic.
# Discrete key handlers and focus notifications are injected directly;
# held physical keys use Godot's synthetic input event API.
var scene
var checks: Array[String] = []

func _initialize() -> void:
    call_deferred("_qualify")

func _key(code: Key, pressed: bool = true) -> InputEventKey:
    var event := InputEventKey.new()
    event.keycode = code
    event.physical_keycode = code
    event.pressed = pressed
    return event

func _hold(code: Key, pressed: bool) -> void:
    Input.parse_input_event(_key(code, pressed))
    Input.flush_buffered_events()

func _tap(code: Key) -> void:
    scene._unhandled_key_input(_key(code))

func _check(condition: bool, label: String) -> bool:
    if condition:
        checks.append(label)
        return true
    push_error("Jolt scene qualification failed: "+label)
    if is_instance_valid(scene):
        scene.set_physics_process(false)
        scene.running=false
    for code in [KEY_A,KEY_D,KEY_W,KEY_S,KEY_X,KEY_C,KEY_V]:
        _hold(code,false)
    quit(1)
    return false

func _mirror_ok() -> bool:
    if not scene.state.get("valid",false) or scene.chassis==null or scene.camera==null or scene.wheels.size()!=2:
        return false
    if not scene.chassis.position.is_finite() or scene.chassis.position!=scene.state["chassis"]["position"]:
        return false
    var q: Quaternion=scene.state["chassis"]["rotation"]
    if absf(scene.chassis.quaternion.dot(q))<0.99999:
        return false
    for i in range(2):
        var w: Dictionary=scene.state["wheels"][i]
        var rotation: Quaternion=w["rotation"]
        if not scene.wheels[i].position.is_finite() or scene.wheels[i].position!=w["position"] or absf(scene.wheels[i].quaternion.dot(rotation))<0.99999:
            return false
    return scene.camera.position.is_finite()

func _step() -> bool:
    var before: int=scene.state["tick"]
    scene._physics_process(1.0/60.0)
    return not scene.failed and int(scene.state["tick"])==before+4 and _mirror_ok()

func _qualify() -> void:
    # Same command-line contract as normal viewer: GROUND 8 --lean-assist.
    var args := OS.get_cmdline_user_args()
    if not _check(args.size()==3 and args[1]=="8" and args[2]=="--lean-assist","diagnostic_invocation"):
        return
    var packed := load("res://jolt_bike_viewer.tscn") as PackedScene
    if not _check(packed!=null,"scene_resource_load"):
        return
    scene=packed.instantiate()
    root.add_child(scene)
    scene.set_physics_process(false)
    scene.set_process(false)
    scene.notification(Node.NOTIFICATION_APPLICATION_FOCUS_IN)
    if not _check(not scene.failed and scene.state.get("valid",false) and int(scene.state["tick"])==0 and scene.ticks==4 and not scene.running and scene.assist and not scene.progressive and scene.gear==0 and scene.clutch==0 and _mirror_ok(),"paused_initial_state_and_mirror"):
        return
    scene._physics_process(1.0/60.0)
    if not _check(int(scene.state["tick"])==0,"paused_no_tick"):
        return
    # Provisional scenery materials use one shared shader contract; no
    # renderer output or photographic accuracy is asserted by this check.
    var appearance=preload("res://br01_surface_appearance.gd")
    var roof: ShaderMaterial=appearance.scenery("buildings",Color(.67,.61,.52),true)
    var wall: ShaderMaterial=appearance.scenery("walls",Color(.53,.49,.42),true)
    var terrain: ShaderMaterial=appearance.scenery("terrain",Color(.25,.36,.19),true)
    var neutral: ShaderMaterial=appearance.scenery("buildings",Color(.67,.61,.52),false)
    if not _check(roof.shader==wall.shader and wall.shader==terrain.shader and int(roof.get_shader_parameter("architecture_mode"))==1 and int(wall.get_shader_parameter("architecture_mode"))==2 and int(terrain.get_shader_parameter("architecture_mode"))==0 and int(neutral.get_shader_parameter("architecture_mode"))==0,"shared_architectural_material_contract"):
        return
    # The source-feature palette must not alter positions, normals or
    # indices. Invalid feature identity cannot be given landmark shading.
    var arrays: Array=[]
    arrays.resize(Mesh.ARRAY_MAX)
    arrays[Mesh.ARRAY_VERTEX]=PackedVector3Array([Vector3.ZERO,Vector3.UP,Vector3.RIGHT,Vector3(2,0,0),Vector3(2,1,0),Vector3(3,0,0)])
    arrays[Mesh.ARRAY_NORMAL]=PackedVector3Array([Vector3.BACK,Vector3.BACK,Vector3.BACK,Vector3.BACK,Vector3.BACK,Vector3.BACK])
    arrays[Mesh.ARRAY_INDEX]=PackedInt32Array([0,1,2,3,4,5])
    var input_mesh:=ArrayMesh.new()
    input_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,arrays)
    var landmark: Dictionary={"vertex_start":3,"vertex_count":3,"triangle_start":1,"triangle_count":1,"feature_id":26619,"source_type":"01","extrusion_type":"02","source_geometry_wkb_sha256":"fee1a3a844f099defd2d19ada02939f131dc4dfdcb79c91a322e04c16005108c","appearance_candidate":"torre_adalberto_stone_candidate","landmark_identity_confirmed":false}
    var row: Dictionary={"vertex_count":6,"triangle_count":2,"features":[{"vertex_start":0,"vertex_count":3,"triangle_start":0,"triangle_count":1},landmark]}
    var colored: ArrayMesh=appearance.building_palette(input_mesh,row,Color(.67,.61,.52))
    if not _check(colored!=null,"source_feature_palette_build"):
        return
    var output: Array=colored.surface_get_arrays(0)
    var input_arrays: Array=input_mesh.surface_get_arrays(0)
    var colors: PackedColorArray=output[Mesh.ARRAY_COLOR]
    if not _check(output[Mesh.ARRAY_VERTEX]==input_arrays[Mesh.ARRAY_VERTEX] and output[Mesh.ARRAY_INDEX]==input_arrays[Mesh.ARRAY_INDEX] and output[Mesh.ARRAY_NORMAL]==input_arrays[Mesh.ARRAY_NORMAL] and colors[0].a>.99 and absf(colors[3].a-.25)<.01,"source_feature_palette_preserves_geometry"):
        return
    landmark["feature_id"]=1
    if not _check(appearance.building_palette(input_mesh,row,Color.WHITE)==null,"source_feature_palette_rejects_wrong_identity"):
        return
    # The presentation menu itself is checked without pretending this
    # synthetic ground has a geographical identity.
    var menu=preload("res://ride_session_menu.gd").new()
    root.add_child(menu)
    menu.resume_requested.connect(scene.request_resume)
    menu.restart_requested.connect(scene.request_restart)
    menu.show_state("Blocked","Loading scenery",false,true)
    if not _check(menu.resume_button.disabled and not menu.restart_button.disabled,"session_menu_loading_guard"):
        return
    menu.show_state("Ready","Fixture",true,true)
    menu.resume_button.pressed.emit()
    if not _check(scene.running,"session_menu_resume_signal"):
        return
    scene.request_pause()
    scene.left_available_surface=true
    scene.request_resume()
    if not _check(not scene.running and not scene.session_resume_block_reason().is_empty(),"session_boundary_resume_rejected"):
        return
    menu.restart_button.pressed.emit()
    if not _check(not scene.running and not scene.left_available_surface and int(scene.state["tick"])==0,"session_menu_restart_signal"):
        return
    menu.controls_button.pressed.emit()
    if not _check(menu.controls_label.visible,"session_menu_controls_toggle"):
        return
    menu.free()
    _tap(KEY_E)
    if not _check(scene.gear==0,"paused_shift_rejected"):
        return
    _tap(KEY_P)
    _tap(KEY_E)
    if not _check(scene.running and scene.gear==1 and scene.clutch==0 and _step() and int(scene.state["gear"])==1,"disengaged_first_gear"):
        return
    _hold(KEY_V,true)
    if not _check(Input.is_physical_key_pressed(KEY_V) and _step() and scene.clutch==1,"binary_clutch_engages"):
        return
    _hold(KEY_V,false)
    _tap(KEY_E)
    if not _check(scene.gear==1 and _step() and scene.clutch==1,"engaged_shift_rejected_and_clutch_holds"):
        return
    _hold(KEY_V,true)
    _hold(KEY_C,true)
    if not _check(Input.is_physical_key_pressed(KEY_C) and Input.is_physical_key_pressed(KEY_V) and _step() and scene.clutch==0,"disengagement_has_priority"):
        return
    _hold(KEY_C,false)
    _hold(KEY_V,false)
    _tap(KEY_E)
    if not _check(scene.gear==2 and int(scene.state["gear"])==1,"pending_shift"):
        return
    scene.notification(Node.NOTIFICATION_APPLICATION_FOCUS_OUT)
    if not _check(not scene.running and not scene.focused and scene.gear==1,"focus_loss_pauses_and_cancels_shift"):
        return
    scene.notification(Node.NOTIFICATION_APPLICATION_FOCUS_IN)
    _tap(KEY_F2)
    if not _check(scene.progressive and not scene.running,"progressive_opt_in_while_paused"):
        return
    _tap(KEY_P)
    _hold(KEY_V,true)
    if not _check(_step() and absf(scene.clutch-2.0*4.0/240.0)<0.000001,"progressive_clutch_slew"):
        return
    _hold(KEY_V,false)
    _tap(KEY_F2)
    if not _check(scene.progressive,"running_mode_change_rejected"):
        return
    _tap(KEY_R)
    if not _check(not scene.running and int(scene.state["tick"])==0 and scene.gear==0 and scene.clutch==0 and scene.progressive and _mirror_ok(),"reset_preserves_session_setting"):
        return
    _tap(KEY_F2)
    if not _check(not scene.progressive,"binary_restored"):
        return
    _tap(KEY_P)
    scene.set_physics_process(true)
    await physics_frame
    var previous: int=scene.state["tick"]
    for i in range(12):
        await physics_frame
        var now: int=scene.state["tick"]
        if not _check(not scene.failed and scene.running and now==previous+4 and _mirror_ok(),"automatic_callback_%02d"%i):
            return
        previous=now
    scene.set_physics_process(false)
    _tap(KEY_P)
    if not _check(not scene.running and scene.metrics.accepted_ticks==int(scene.state["tick"]),"metrics_tick_accounting"):
        return
    print(JSON.stringify({"scope":"godot_jolt_scene_smoke","checks":checks,"passed":true,
        "automatic_callbacks":12,"native_hz":240,"physics_callback_hz":60,
        "input_method":"direct_discrete_handlers_and_synthetic_held_key_events",
        "real_keyboard_verified":false,"graphical_verified":false,"gameplay_verified":false}))
    scene.free()
    quit(0)

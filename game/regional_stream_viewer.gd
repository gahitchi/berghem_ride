# SPDX-License-Identifier: GPL-3.0-only
extends Node3D
const Stream=preload("res://regional_stream.gd")
const FlyCamera=preload("res://inspection_fly_camera.gd")
var stream
var camera: Camera3D
var label: Label
var fly=FlyCamera.new()
var focus:=Vector3.ZERO
var initial_focus:=Vector3.ZERO
var bounds: Array=[]
var distance:=130.0
var fly_mode:=true
const LAYER_KEYS={KEY_1:"road",KEY_2:"pedestrian",KEY_3:"buildings",KEY_4:"walls",KEY_5:"retaining",KEY_6:"terrain"}

func _ready() -> void:
    var hud:=CanvasLayer.new()
    add_child(hud)
    label=Label.new()
    label.position=Vector2(12,12)
    label.mouse_filter=Control.MOUSE_FILTER_IGNORE
    hud.add_child(label)
    var args:=OS.get_cmdline_user_args()
    if args.size()!=1:
        label.text="Supply regional stream directory"
        set_process(false)
        return
    stream=Stream.new()
    add_child(stream)
    var m: Dictionary=stream.configure(args[0])
    if m.is_empty():
        label.text="Regional inspection initialization failed:\n"+stream.configure_error
        set_process(false)
        return
    bounds=m["bounds_xz"]
    initial_focus=Vector3((bounds[0]+bounds[2])*.5,float(m["view_height_candidate"]),(bounds[1]+bounds[3])*.5)
    camera=Camera3D.new()
    add_child(camera)
    camera.near=.1
    camera.far=2000.0
    camera.current=true
    _reset_view()
    var light:=DirectionalLight3D.new()
    light.rotation_degrees=Vector3(-50,-35,0)
    add_child(light)
    var environment:=WorldEnvironment.new()
    environment.environment=Environment.new()
    environment.environment.background_mode=Environment.BG_COLOR
    environment.environment.background_color=Color(.15,.19,.24)
    environment.environment.ambient_light_source=Environment.AMBIENT_SOURCE_COLOR
    environment.environment.ambient_light_color=Color(.7,.74,.8)
    environment.environment.ambient_light_energy=.55
    add_child(environment)

func _reset_view() -> void:
    focus=initial_focus
    distance=130.0
    fly.speed_m_s=25.0
    fly.set_angles(0.0,-PI/4.0)
    camera.position=focus+Vector3(0,distance,distance)
    camera.basis=fly.orientation()

func _release_mouse() -> void:
    if Input.mouse_mode==Input.MOUSE_MODE_CAPTURED:
        Input.mouse_mode=Input.MOUSE_MODE_VISIBLE

func _unhandled_input(event: InputEvent) -> void:
    if camera==null or not is_processing():
        return
    if event is InputEventKey and event.pressed and not event.echo:
        if LAYER_KEYS.has(event.physical_keycode):
            stream.toggle_layer(LAYER_KEYS[event.physical_keycode])
            get_viewport().set_input_as_handled()
        elif event.physical_keycode==KEY_TAB:
            _release_mouse()
            fly_mode=not fly_mode
            if fly_mode:
                var angles:=camera.basis.get_euler(EULER_ORDER_YXZ)
                fly.set_angles(angles.y,angles.x)
            else:
                focus=camera.position-camera.basis.z*distance*sqrt(2.0)
                focus.x=clampf(focus.x,float(bounds[0]),float(bounds[2]))
                focus.z=clampf(focus.z,float(bounds[1]),float(bounds[3]))
            get_viewport().set_input_as_handled()
        elif event.physical_keycode==KEY_HOME:
            _reset_view()
            get_viewport().set_input_as_handled()
        elif event.physical_keycode==KEY_ESCAPE:
            _release_mouse()
    if not fly_mode:
        return
    if event is InputEventMouseButton:
        if event.button_index==MOUSE_BUTTON_RIGHT:
            Input.mouse_mode=Input.MOUSE_MODE_CAPTURED if event.pressed else Input.MOUSE_MODE_VISIBLE
            get_viewport().set_input_as_handled()
        elif event.pressed and event.button_index in [MOUSE_BUTTON_WHEEL_UP,MOUSE_BUTTON_WHEEL_DOWN]:
            fly.scale_speed(1.0 if event.button_index==MOUSE_BUTTON_WHEEL_UP else -1.0)
            get_viewport().set_input_as_handled()
    if event is InputEventMouseMotion and Input.mouse_mode==Input.MOUSE_MODE_CAPTURED:
        fly.look(event.relative)
        camera.basis=fly.orientation()

func _notification(what: int) -> void:
    if what==NOTIFICATION_APPLICATION_FOCUS_OUT or what==NOTIFICATION_APPLICATION_PAUSED:
        _release_mouse()

func _exit_tree() -> void:
    _release_mouse()

func _process(delta: float) -> void:
    if camera==null:
        return
    var x:=float(Input.is_physical_key_pressed(KEY_D))-float(Input.is_physical_key_pressed(KEY_A))
    var z:=float(Input.is_physical_key_pressed(KEY_S))-float(Input.is_physical_key_pressed(KEY_W))
    var y:=float(Input.is_physical_key_pressed(KEY_E))-float(Input.is_physical_key_pressed(KEY_Q))
    var controls: String
    if fly_mode:
        camera.position+=fly.displacement(Vector3(x,y,z),minf(delta,.1),Input.is_physical_key_pressed(KEY_SHIFT),Input.is_physical_key_pressed(KEY_CTRL))
        camera.position.x=clampf(camera.position.x,float(bounds[0])-150.0,float(bounds[2])+150.0)
        camera.position.z=clampf(camera.position.z,float(bounds[1])-150.0,float(bounds[3])+150.0)
        camera.position.y=clampf(camera.position.y,initial_focus.y-150.0,initial_focus.y+600.0)
        var ahead:=camera.position-camera.basis.z*minf(120.0,maxf(0.0,camera.position.y-initial_focus.y))
        stream.update_focus(Vector2(ahead.x,ahead.z))
        controls="Hold RMB + mouse: look | WASD: fly | Q/E: down/up\nShift: boost | Ctrl: precision | wheel: speed (%.0f m/s)"%fly.speed_m_s
    else:
        focus.x=clampf(focus.x+x*70.0*delta,float(bounds[0]),float(bounds[2]))
        focus.z=clampf(focus.z+z*70.0*delta,float(bounds[1]),float(bounds[3]))
        focus.y=clampf(focus.y+y*35.0*delta,initial_focus.y-150.0,initial_focus.y+600.0)
        distance=clampf(distance+(float(Input.is_physical_key_pressed(KEY_PAGEDOWN))-float(Input.is_physical_key_pressed(KEY_PAGEUP)))*100.0*delta,35.0,240.0)
        camera.position=focus+Vector3(0,distance,distance)
        camera.look_at(focus)
        stream.update_focus(Vector2(focus.x,focus.z))
        controls="WASD pan | Q/E elevation | PgUp/PgDn zoom"
    var r: Dictionary=stream.stats()
    label.text="Regional inspection | %s | no physics\n%s\nTab: change camera | Home: reset | Esc: release mouse\nResident: %d batches | %.2f MiB encoded | queued: %d\nLoads: %d | evictions: %d | budget omissions: %d" % ["FREE FLY" if fly_mode else "OVERVIEW",controls,r.resident_batches,r.resident_payload_bytes/1048576.0,r.pending,r.loads,r.unloads,r.omitted_by_budget]
    if r.failed:
        label.text+="\nBatch rejected; streaming stopped"
        _release_mouse()
        set_process(false)

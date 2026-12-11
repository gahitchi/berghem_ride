# SPDX-License-Identifier: GPL-3.0-only
extends Node3D
const Stream=preload("res://regional_stream.gd")
var stream
var camera: Camera3D
var label: Label
var focus:=Vector3.ZERO
var bounds: Array=[]
var distance:=130.0
func _ready() -> void:
    var hud:=CanvasLayer.new()
    add_child(hud)
    label=Label.new()
    label.position=Vector2(12,12)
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
        label.text="Regional spatial manifest or native API rejected"
        set_process(false)
        return
    bounds=m["bounds_xz"]
    focus=Vector3((bounds[0]+bounds[2])*.5,float(m["view_height_candidate"]),(bounds[1]+bounds[3])*.5)
    camera=Camera3D.new()
    add_child(camera)
    camera.far=1000.0
    camera.current=true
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

func _process(delta: float) -> void:
    var x:=float(Input.is_physical_key_pressed(KEY_D))-float(Input.is_physical_key_pressed(KEY_A))
    var z:=float(Input.is_physical_key_pressed(KEY_S))-float(Input.is_physical_key_pressed(KEY_W))
    focus.x=clampf(focus.x+x*70.0*delta,float(bounds[0]),float(bounds[2]))
    focus.z=clampf(focus.z+z*70.0*delta,float(bounds[1]),float(bounds[3]))
    focus.y+=(float(Input.is_physical_key_pressed(KEY_E))-float(Input.is_physical_key_pressed(KEY_Q)))*35.0*delta
    distance=clampf(distance+(float(Input.is_physical_key_pressed(KEY_PAGEDOWN))-float(Input.is_physical_key_pressed(KEY_PAGEUP)))*100.0*delta,35.0,240.0)
    camera.position=focus+Vector3(0,distance,distance)
    camera.look_at(focus)
    stream.update_focus(Vector2(focus.x,focus.z))
    var r: Dictionary=stream.stats()
    label.text="Regional visual streaming candidate | no physics\nWASD pan | Q/E elevation | PgUp/PgDn zoom\nResident: %d batches | %.2f MiB encoded | queued: %d\nLoads: %d | evictions: %d | budget omissions: %d" % [r.resident_batches,r.resident_payload_bytes/1048576.0,r.pending,r.loads,r.unloads,r.omitted_by_budget]
    if r.failed:
        label.text+="\nBatch rejected; streaming stopped"
        set_process(false)

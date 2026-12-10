# SPDX-License-Identifier: GPL-3.0-only
extends Node3D
# Local replica asset review, no game physics or scale adjustments.
var label: Label
var camera: Camera3D
var target:=Vector3.ZERO
var yaw:=0.6
var pitch:=0.18
var distance:=3.3
var loaded:=false
var orbit:=false
func _ready() -> void:
    var canvas:=CanvasLayer.new()
    add_child(canvas)
    label=Label.new()
    canvas.add_child(label)
    label.position=Vector2(12,12)
    var args:=OS.get_cmdline_user_args()
    if args.size()!=1:
        label.text="Supply local replica asset directory"
        return
    var folder:String=args[0]
    var mf:=FileAccess.open(folder.path_join("manifest.json"),FileAccess.READ)
    if mf==null or mf.get_length()>1024*1024:
        label.text="Missing replica manifest"
        return
    var m=JSON.parse_string(mf.get_as_text())
    mf.close()
    if not m is Dictionary or m.get("kind","")!="zt125u_replica_asset_candidate" or m.get("target","")!="2024 Italian ZT125-U blue/orange factory stock" or m.get("physics_admitted",true)!=false:
        label.text="Replica identity rejected"
        return
    var file:=FileAccess.open(folder.path_join("motorcycle.glb"),FileAccess.READ)
    if file==null or file.get_length()>128*1024*1024 or file.get_length()!=int(m.get("payload_bytes",-1)):
        label.text="Replica payload rejected"
        return
    var bytes:=file.get_buffer(file.get_length())
    file.close()
    var hash:=HashingContext.new()
    hash.start(HashingContext.HASH_SHA256)
    hash.update(bytes)
    if hash.finish().hex_encode()!=str(m.get("payload_sha256","")):
        label.text="Replica hash mismatch"
        return
    # Local, intentionally selected trusted authoring assets only.
    var doc:=GLTFDocument.new()
    var state:=GLTFState.new()
    if doc.append_from_buffer(bytes,"",state)!=OK:
        label.text="GLB import failed"
        return
    var model:=doc.generate_scene(state)
    if not model is Node3D:
        if model!=null:model.free()
        label.text="Invalid GLB root"
        return
    add_child(model)
    var lo=m.get("model_bounds_min",[])
    var hi=m.get("model_bounds_max",[])
    if not lo is Array or not hi is Array or lo.size()!=3 or hi.size()!=3:
        model.queue_free()
        label.text="Missing bounds"
        return
    target=Vector3((float(lo[0])+float(hi[0]))*.5,(float(lo[1])+float(hi[1]))*.5,(float(lo[2])+float(hi[2]))*.5)
    if not target.is_finite() or target.length()>5:
        model.queue_free()
        label.text="Invalid bounds"
        return
    camera=Camera3D.new()
    add_child(camera)
    camera.current=true
    var env:=WorldEnvironment.new()
    var e:=Environment.new()
    e.background_mode=Environment.BG_COLOR
    e.background_color=Color(.13,.15,.18)
    e.ambient_light_source=Environment.AMBIENT_SOURCE_COLOR
    e.ambient_light_color=Color(.83,.88,1)
    e.ambient_light_energy=.7
    env.environment=e
    add_child(env)
    var light:=DirectionalLight3D.new()
    add_child(light)
    light.rotation_degrees=Vector3(-45,-35,0)
    light.light_energy=1.5
    var fill:=DirectionalLight3D.new()
    add_child(fill)
    fill.rotation_degrees=Vector3(-35,135,0)
    fill.light_energy=.45
    var floor_node:=MeshInstance3D.new()
    var plane:=PlaneMesh.new()
    plane.size=Vector2(12,12)
    floor_node.mesh=plane
    floor_node.position.y=-.003
    var mat:=StandardMaterial3D.new()
    mat.albedo_color=Color(.25,.26,.28)
    floor_node.material_override=mat
    add_child(floor_node)
    var dimensions:Dictionary=m.get("model_measurements",{})
    label.text="ZT125-U replica candidate | NOT dimensionally verified\nWheelbase %.3f m | width %.3f m | length %.3f m\nDrag to orbit | scroll to zoom | Space turntable | 1/2/3/4 reference views" % [float(dimensions.get("wheelbase_m",0)),float(dimensions.get("width_m",0)),float(dimensions.get("length_m",0))]
    loaded=true
    _update_camera()
func _update_camera() -> void:
    camera.position=target+Vector3(sin(yaw)*cos(pitch),sin(pitch),cos(yaw)*cos(pitch))*distance
    camera.look_at(target)
func _process(delta: float) -> void:
    if loaded and orbit:
        yaw=fposmod(yaw+delta*.3,TAU)
        _update_camera()
func _unhandled_input(event: InputEvent) -> void:
    if not loaded:return
    if event is InputEventMouseMotion and event.button_mask&MOUSE_BUTTON_MASK_LEFT:
        yaw-=event.relative.x*.006
        pitch=clampf(pitch+event.relative.y*.006,-.4,1.3)
        _update_camera()
    elif event is InputEventMouseButton and event.pressed:
        if event.button_index==MOUSE_BUTTON_WHEEL_UP:distance=clampf(distance*.9,1.3,8)
        elif event.button_index==MOUSE_BUTTON_WHEEL_DOWN:distance=clampf(distance/ .9,1.3,8)
        _update_camera()
    elif event is InputEventKey and event.pressed and not event.echo:
        match event.physical_keycode:
            KEY_SPACE: orbit=not orbit
            KEY_1: yaw=PI/2;pitch=0;orbit=false
            KEY_2: yaw=-PI/2;pitch=0;orbit=false
            KEY_3: yaw=0;pitch=0;orbit=false
            KEY_4: yaw=PI;pitch=0;orbit=false
        _update_camera()

# SPDX-License-Identifier: GPL-3.0-only
extends RefCounted
# Presentation only. No collision or force changes. Follow camera heading
# is independent of chassis roll; cockpit follows the actual chassis pose.
const MODES = ["Chase", "Close chase", "Cockpit", "Side"]
var mode := 0
var initialized := false
var target_position := Vector3.ZERO
var target_rotation := Quaternion.IDENTITY
var heading := Vector3(0,0,1)
var torso_offset := 0.0
var filtered_position := Vector3.ZERO
var filtered_look := Vector3.ZERO
var looking := false
var look_angles := Vector2.ZERO
var previous_mouse_mode := Input.MOUSE_MODE_VISIBLE

func mouse_look(event: InputEventMouse) -> void:
    if event is InputEventMouseButton and event.button_index==MOUSE_BUTTON_RIGHT:
        if event.pressed and not looking:
            previous_mouse_mode=Input.mouse_mode
            looking=true
            Input.mouse_mode=Input.MOUSE_MODE_CAPTURED
        elif not event.pressed:
            end_look()
    elif looking and event is InputEventMouseMotion:
        look_angles-=event.screen_relative*.003
        look_angles.x=clampf(look_angles.x,-2.62,2.62)
        look_angles.y=clampf(look_angles.y,-.60,.70)

func end_look(immediate: bool=false) -> void:
    if looking:
        looking=false
        Input.mouse_mode=previous_mouse_mode
    if immediate:
        look_angles=Vector2.ZERO

func reset() -> void:
    end_look(true)
    initialized=false

func mode_name() -> String:
    return MODES[mode]

func cycle() -> void:
    mode=(mode+1)%MODES.size()
    reset()

func update_target(chassis: Node3D,state: Dictionary,spawn: Array) -> void:
    target_position=state["chassis"]["position"]
    target_rotation=state["chassis"]["rotation"]
    torso_offset=float(state.get("rider_offset_m",0.0))
    var flat:=target_rotation*Vector3(0,0,1)
    flat.y=0
    if flat.length_squared()>.001:
        heading=flat.normalized()
    elif not initialized and spawn.size()==4:
        heading=Vector3(float(spawn[2]),0,float(spawn[3])).normalized()

func present(camera: Camera3D,chassis: Node3D,wheels: Array[MeshInstance3D],delta: float,glance: float=0.0) -> void:
    if not looking and look_angles!=Vector2.ZERO:
        look_angles*=exp(-12.0*delta)
        if look_angles.length_squared()<.000001:
            look_angles=Vector2.ZERO
    var cockpit:=mode==2
    # The viewer hides only the local helmet in cockpit view, preserving
    # bodywork, handlebars, rider arms, wheels and the physical LCD.
    chassis.visible=true
    for w in wheels:
        w.visible=true
    if cockpit:
        camera.position=target_position+target_rotation*Vector3(torso_offset,.84,-.015)
        var aim:=(target_rotation*Quaternion(Vector3.UP,PI)*Quaternion(Vector3.RIGHT,deg_to_rad(-14.0))).normalized()
        camera.quaternion=Quaternion(Vector3.UP,deg_to_rad(83.)*glance+look_angles.x)*aim
        if look_angles.y!=0.0:
            camera.rotate_object_local(Vector3.RIGHT,look_angles.y)
        camera.fov=78
        initialized=false
        return
    var right:=Vector3.UP.cross(heading).normalized()
    var offset: Vector3
    var look:=target_position+Vector3.UP*.30
    match mode:
        0:
            offset=-heading*4.8+Vector3.UP*2.15
            look+=heading*.75
        1:
            offset=-heading*2.8+Vector3.UP*1.35
            look+=heading*.55
        _:
            offset=right*3.5-heading*.65+Vector3.UP*1.35
    var desired:=target_position+offset
    # Exponential smoothing is frame-rate independent for a fixed target.
    # Snap on reset, camera change, or a discontinuous spawn.
    if not initialized or filtered_position.distance_to(desired)>15:
        filtered_position=desired
        filtered_look=look
        initialized=true
    else:
        var a:=1-exp(-8*clampf(delta,0,.1))
        filtered_position=filtered_position.lerp(desired,a)
        filtered_look=filtered_look.lerp(look,a)
    camera.position=filtered_position
    if look_angles.x!=0.0:
        camera.position=filtered_look+(filtered_position-filtered_look).rotated(Vector3.UP,look_angles.x)
    if filtered_position.distance_squared_to(filtered_look)>.0001:
        camera.look_at(filtered_look,Vector3.UP)
        if glance!=0.0:
            camera.rotate(Vector3.UP,deg_to_rad(83.)*glance)
        if look_angles.y!=0.0:
            camera.rotate_object_local(Vector3.RIGHT,look_angles.y)
    camera.fov=68

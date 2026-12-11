# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree

const FlyCamera=preload("res://inspection_fly_camera.gd")
const Stream=preload("res://regional_stream.gd")

func _initialize() -> void:
    call_deferred("_test")

func _test() -> void:
    var fly:=FlyCamera.new()
    fly.set_angles(0.0,0.0)
    var forward:=fly.displacement(Vector3(0,0,-1),1.0)
    if not forward.is_equal_approx(Vector3(0,0,-25)):
        push_error("Free-flight forward direction rejected")
        quit(1)
        return
    fly.set_angles(PI/2.0,0.0)
    if not fly.displacement(Vector3(0,0,-1),1.0).is_equal_approx(Vector3(-25,0,0)):
        quit(2)
        return
    if not is_equal_approx(fly.displacement(Vector3(1,1,-1),1.0).length(),25.0):
        quit(3)
        return
    if not is_equal_approx(fly.displacement(Vector3.UP,1.0,true).length(),75.0) or not is_equal_approx(fly.displacement(Vector3.UP,1.0,false,true).length(),6.25):
        quit(4)
        return
    fly.look(Vector2(0,100000))
    if not is_equal_approx(fly.pitch,-deg_to_rad(89.0)):
        quit(5)
        return
    fly.scale_speed(100.0)
    if not is_equal_approx(fly.speed_m_s,160.0):
        quit(6)
        return
    fly.scale_speed(-100.0)
    if not is_equal_approx(fly.speed_m_s,2.0):
        quit(7)
        return
    var stream:=Stream.new()
    root.add_child(stream)
    var road:=MeshInstance3D.new()
    var building:=MeshInstance3D.new()
    stream.add_child(road)
    stream.add_child(building)
    stream.rows={"r":{"layer":"road"},"b":{"layer":"buildings"}}
    stream.resident={"r":road,"b":building}
    if stream.toggle_layer("road") or road.visible or not building.visible:
        quit(8)
        return
    if not stream.toggle_layer("road") or not road.visible:
        quit(9)
        return
    if load("res://regional_stream_viewer.tscn")==null:
        quit(10)
        return
    print(JSON.stringify({"scope":"godot_regional_free_flight_contract","camera_math":true,"speed_limits":true,"layer_visibility":true,"scene_load":true,"real_source_scene_verified":false,"gameplay_verified":false}))
    stream.queue_free()
    quit(0)

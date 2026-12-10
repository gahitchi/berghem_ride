# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
const BikeVisual=preload("res://bike_visual.gd")

func _initialize() -> void:
    call_deferred("_run")

func _run() -> void:
    var args:=OS.get_cmdline_user_args()
    if args.size()!=1:
        quit(1)
        return
    var ok:=_case("",false) and _case(args[0],true)
    print("GODOT_BRAKE_PREVIEW "+("pass" if ok else "fail"))
    quit(0 if ok else 1)

func _case(folder: String,expected: bool) -> bool:
    var rig:=Node3D.new()
    root.add_child(rig)
    var chassis:=MeshInstance3D.new()
    rig.add_child(chassis)
    var wheels: Array[MeshInstance3D]=[]
    for i in range(2):
        var wheel:=MeshInstance3D.new()
        rig.add_child(wheel)
        wheels.append(wheel)
    var bike:=BikeVisual.new()
    if not bike.build(chassis,wheels,true,folder):
        rig.free()
        return false
    var ok:=true
    for i in range(2):
        var wheel:=wheels[i]
        var mount:=wheel.get_node_or_null("QualifiedBrakeEnvelope") as Node3D
        if expected:
            if mount==null or mount.get_child_count()!=1:
                ok=false
                continue
            var visual:=mount.get_child(0) as Node3D
            var local:=visual.transform
            wheel.position=Vector3(i+1,2,3)
            wheel.rotation=Vector3(.3,1.2,-.4)
            ok=ok and visual.global_transform.is_equal_approx(wheel.global_transform*mount.transform*local)
        else:
            ok=ok and mount==null
    rig.free()
    return ok

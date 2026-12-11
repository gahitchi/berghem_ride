# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree

const RouteGuide = preload("res://br01_route_guide.gd")

func _initialize() -> void:
    call_deferred("_test")

func _test() -> void:
    var guide:=RouteGuide.new()
    root.add_child(guide)
    var raw: Dictionary={"schema_version":1,"guide_kind":"regional_diagnostic_path",
        "production_admitted":false,"projection_only":true,"continuous_ride_verified":false,
        "points_xz_m":[[0.0,0.0],[15.0,0.0],[30.0,0.0]],
        "segments":[{"covered":true,"covered_m":15.0},{"covered":true,"covered_m":15.0}],
        "length_m":30.0,"xy_covered_m":30.0}
    if not guide.configure(raw,Vector2.ZERO):
        push_error("regional guide rejected")
        quit(1)
        return
    guide.update_pose(Vector3(12.0,1.0,2.0),Quaternion.IDENTITY)
    if absf(guide.along_m-12.0)>.001 or absf(guide.deviation_m-2.0)>.001:
        quit(2)
        return
    var bad:=raw.duplicate(true)
    bad["segments"][0]["covered"]=false
    if guide.configure(bad,Vector2.ZERO) or guide.configure(raw,Vector2(1.0,0.0)):
        quit(3)
        return
    bad=raw.duplicate(true)
    bad["street"]="Viale delle Mura"
    if guide.configure(bad,Vector2.ZERO):
        quit(4)
        return
    var municipal:=raw.duplicate(true)
    municipal.erase("guide_kind")
    municipal["street"]="Viale delle Mura"
    if not guide.configure(municipal,Vector2.ZERO):
        quit(5)
        return
    # Compile viewer script too: integration syntax must be accepted.
    if load("res://jolt_bike_viewer.gd")==null:
        quit(6)
        return
    print(JSON.stringify({"scope":"godot_route_guide_contract","regional":true,"municipal":true,"projection":true,"negative_cases":3,"gameplay_verified":false}))
    guide.queue_free()
    quit(0)

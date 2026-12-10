# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
# Independent Godot runtime importer qualification, no native extension required.
var report: Dictionary = {"status":"failed","scope":"brake envelope runtime import only","production_admitted":false,"parts":[]}
var receipt_path := ""

func _initialize() -> void:
    call_deferred("_qualify")

func _finish(reason: String="") -> void:
    if reason.is_empty():
        report["status"]="pass"
    else:
        report["error"]=reason
        push_error(reason)
    if not receipt_path.is_empty():
        var f:=FileAccess.open(receipt_path,FileAccess.WRITE)
        if f==null:
            push_error("Cannot write Godot qualification receipt")
            quit(1)
            return
        f.store_string(JSON.stringify(report,"  ")+"\n")
        f.close()
    print("GODOT_BRAKE_ASSETS "+str(report["status"]))
    quit(0 if reason.is_empty() else 1)

const Assets = preload("res://zontes_brake_assets.gd")

func _inspect(folder: String, filename: String, expected: Vector3, expected_hash: String) -> Dictionary:
    var info:=Assets.new().inspect(folder,filename,expected,expected_hash)
    if info.has("error"):
        return info
    var imported: Node3D=info["node"]
    # Local +Y is the wheel axle in the native pose contract. Mount offset
    # here is just a fixture, not a measured Zontes axial offset.
    var wheel:=Node3D.new()
    root.add_child(wheel)
    var mount:=Node3D.new()
    wheel.add_child(mount)
    mount.position=Vector3(0,.045,0)
    mount.add_child(imported)
    var visual:=imported as Node3D
    var local:=visual.transform
    wheel.position=Vector3(2,3,4)
    wheel.rotation=Vector3(.32,1.1,-.18)
    var attached:=visual.global_transform.is_equal_approx(wheel.global_transform*mount.transform*local)
    wheel.free()
    if not attached:
        return {"error":"Rigid wheel attachment failed: "+filename}
    info.erase("node")
    info["wheel_attachment"]=true
    return info

func _qualify() -> void:
    var args:=OS.get_cmdline_user_args()
    if args.size()!=1 or not args[0].is_absolute_path():
        _finish("Supply absolute asset output folder")
        return
    var folder: String=args[0].simplify_path()
    var dest:=folder.path_join("godot-qualification.json")
    if FileAccess.file_exists(dest):
        _finish("Godot receipt already exists; preserve original and use a new generation directory for retest")
        return
    var data:=Assets.new()._read_bounded(folder.path_join("qualification.json"))
    if data.is_empty():
        _finish("Missing Blender qualification receipt")
        return
    var source=JSON.parse_string(data.get_string_from_utf8())
    if not source is Dictionary or source.get("status","")!="pass" or source.get("production_admitted",true)!=false or not source.get("sha256") is Dictionary:
        _finish("Blender gate did not pass")
        return
    receipt_path=dest
    report["godot"]=Engine.get_version_info()["string"]
    report["source_receipt_sha256"]=FileAccess.get_sha256(folder.path_join("qualification.json"))
    for name in ["front_disc","rear_disc"]:
        var diameter:=.300 if name=="front_disc" else .230
        for suffix in [".glb","-roundtrip.glb"]:
            var filename: String=name+suffix
            var info:=_inspect(folder,filename,Vector3(diameter,.0045,diameter),str(source["sha256"].get(filename,"")))
            report["parts"].append(info)
            if info.has("error"):
                _finish(info["error"])
                return
    _finish()

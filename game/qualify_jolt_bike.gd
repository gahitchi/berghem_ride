# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
# Bridge-only smoke and exact command schedule shared with the headless runner.
func _initialize() -> void:
    call_deferred("_qualify")

func _reject(message: String) -> void:
    push_error("Jolt bridge qualification: "+message)
    quit(1)

func _vec(v: Vector3) -> Array:
    return [v.x,v.y,v.z]

func _qualify() -> void:
    var args := OS.get_cmdline_user_args()
    if args.size()!=2 or not ClassDB.class_exists("BRJoltBike"):
        _reject("Expected mesh folder and output path; extension must be loaded")
        return
    var folder: String=args[0]
    var mf:=FileAccess.open(folder.path_join("manifest.json"),FileAccess.READ)
    if mf==null or mf.get_length()>32*1024*1024:
        _reject("Missing manifest")
        return
    var m=JSON.parse_string(mf.get_as_text())
    mf.close()
    if not m is Dictionary or m.get("tile_id","")!="synthetic-engineering-ground-v1" or m.get("production_admitted",true)!=false or m.get("synthetic_geometry",false)!=true:
        _reject("Wrong mesh scope")
        return
    var file:=FileAccess.open(folder.path_join("mesh.brmesh"),FileAccess.READ)
    if file==null or file.get_length()!=int(m.get("payload_bytes",-1)) or file.get_length()>96+65536*16+131072*20:
        _reject("Invalid mesh")
        return
    var data:=file.get_buffer(file.get_length())
    file.close()
    var sha:=str(m.get("payload_sha256",""))
    var world=ClassDB.instantiate("BRJoltBike")
    if not world.load_ground(data,sha,8.0,true):
        _reject("Load failed")
        return
    var result: Array=[]
    var state: Dictionary=world.snapshot()
    if not state.get("valid",false) or int(state["tick"])!=0 or world.render_ground()==null:
        _reject("Initial state")
        return
    if world.step_ticks(1,1,0,0,0,0,0,0) or world.step_ticks(0,0,0,0,0,0,0,0) or world.step_ticks(0,1,2,0,0,0,0,0) or world.step_ticks(0,1,0,0,0,0,1,1):
        _reject("Invalid command accepted")
        return
    if int(world.snapshot().get("tick",-1))!=0:
        _reject("Rejected input advanced state")
        return
    for tick in range(0,241,24):
        if tick>0 and not world.step_ticks(tick-24,24,0.1,0.0,0.0,0.0,0,0.0):
            _reject("Step failed at "+str(tick))
            return
        state=world.snapshot()
        if not state.get("valid",false) or int(state["tick"])!=tick or state["wheels"].size()!=2 or int(state["gear"])!=0 or float(state["clutch"])!=0:
            _reject("State mismatch")
            return
        var q: Quaternion=state["chassis"]["rotation"]
        var wheels: Array=[]
        for w in state["wheels"]:
            wheels.append({"position":_vec(w["position"]),"contact":w["contact"],"evaluated":w["evaluated"],
                "spin_rad_s":w["spin_rad_s"],"steer_rad":w["steer_rad"],"suspension_m":w["suspension_m"]})
        result.append({"tick":tick,"position":_vec(state["chassis"]["position"]),
            "linear_velocity":_vec(state["velocity"]),"rotation_xyzw":[q.x,q.y,q.z,q.w],
            "engine_rpm":state["rpm"],"gear":state["gear"],"clutch":state["clutch"],"wheels":wheels})
    var output:=FileAccess.open(args[1],FileAccess.WRITE)
    if output==null:
        _reject("Cannot write trace")
        return
    output.store_string(JSON.stringify({"scope":"godot_jolt_bike_bridge","samples":result,"gameplay_verified":false})+"\n")
    output.close()
    quit(0)

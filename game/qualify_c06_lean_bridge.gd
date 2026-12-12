# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
# Bridge-only parity, using the same native test pad and control schedule.
# The pad is synthetic; it is not passed off as a geographical ride scene.
func _initialize() -> void:
    call_deferred("_run")

func reject(message: String) -> void:
    push_error("C06 bridge parity: "+message)
    quit(1)

func vec(v: Vector3) -> Array:
    return [v.x,v.y,v.z]

func _run() -> void:
    var args:=OS.get_cmdline_user_args()
    if args.size()!=2 or not ClassDB.class_exists("BRJoltBike"):
        reject("Expected flat mesh and output file")
        return
    var data:=FileAccess.get_file_as_bytes(args[0])
    var sha:=FileAccess.get_sha256(args[0])
    if data.is_empty() or sha.length()!=64:
        reject("Invalid fixture")
        return
    var world=ClassDB.instantiate("BRJoltBike")
    if world==null:
        reject("Extension missing")
        return
    # Old call signature must still select original balance mode.
    if not world.load_road_preview(data,sha,8.0,true,10.0,0.0,1.0,0.0,true,.010,true,true):
        reject("Legacy load")
        return
    if not world.snapshot().get("valid",false) or world.snapshot().get("kinematic_lean",true):
        reject("Default changed")
        return
    var runs: Array=[]
    for enabled in [false,true]:
        for steer in [.12,-.12]:
            if not world.load_road_preview(data,sha,8.0,true,10.0,0.0,1.0,0.0,true,.010,true,true,enabled):
                reject("Candidate load")
                return
            var samples: Array=[]
            for tick in range(0,721,24):
                if tick>0:
                    # Same 60 Hz bridge batching as interactive viewer.
                    for start in range(tick-24,tick,4):
                        if not world.step_ticks(start,4,steer,0.0,0.0,0.0,0,0.0):
                            reject("Native step "+str(start))
                            return
                var state: Dictionary=world.snapshot()
                if not state.get("valid",false) or int(state["tick"])!=tick or state.get("kinematic_lean")!=enabled or state["wheels"].size()!=2:
                    reject("State or selection mismatch")
                    return
                if tick==0 and absf(float(state["kinematic_lean_target_rad"]))>1e-8:
                    reject("Reset retained previous target")
                    return
                var q: Quaternion=state["chassis"]["rotation"]
                var wheels: Array=[]
                for w in state["wheels"]:
                    wheels.append({"position":vec(w["position"]),"contact":w["contact"],"evaluated":w["evaluated"],
                        "spin_rad_s":w["spin_rad_s"],"steer_rad":w["steer_rad"],"suspension_m":w["suspension_m"]})
                samples.append({"tick":tick,"position":vec(state["chassis"]["position"]),
                    "linear_velocity":vec(state["velocity"]),"rotation_xyzw":[q.x,q.y,q.z,q.w],
                    "engine_rpm":state["rpm"],"gear":state["gear"],"clutch":state["clutch"],
                    "lean_rad":state["lean_rad"],"kinematic_lean_target_rad":state["kinematic_lean_target_rad"],
                    "wheels":wheels})
            runs.append({"enabled":enabled,"steer":steer,"samples":samples})
    var output:=FileAccess.open(args[1],FileAccess.WRITE)
    if output==null:
        reject("Output")
        return
    output.store_string(JSON.stringify({"scope":"c06_godot_lean_bridge","passed":true,"runs":runs,"gameplay_verified":false})+"\n")
    output.close()
    print(JSON.stringify({"scope":"c06_godot_lean_bridge","passed":true,"run_count":runs.size(),"gameplay_verified":false}))
    quit(0)

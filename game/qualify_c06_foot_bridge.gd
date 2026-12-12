# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
# Native-equivalent controls: powered cycle is stepped individually so the
# one-tick clutch ramp is identical, not approximated by a 60 Hz staircase.
func _initialize() -> void:
    call_deferred("_run")

func reject(message: String) -> void:
    push_error("C06 foot bridge: "+message)
    quit(1)

func vec(v: Vector3) -> Array:
    return [v.x,v.y,v.z]

func _run() -> void:
    var args:=OS.get_cmdline_user_args()
    if args.size()!=2 or not ClassDB.class_exists("BRJoltBike"):
        reject("Expected fixture folder and output")
        return
    var folder: String=args[0]
    var world=ClassDB.instantiate("BRJoltBike")
    var flat:=folder.path_join("flat.brmesh")
    var data:=FileAccess.get_file_as_bytes(flat)
    var sha:=FileAccess.get_sha256(flat)
    if not world.load_road_preview(data,sha,1.0,true,10.0,0.0,1.0,0.0,true,.010,true,true,true):
        reject("Legacy lean-only signature")
        return
    if not world.snapshot().get("valid",false) or world.snapshot().get("standstill_feet",true):
        reject("Default changed")
        return
    # Explicit left foot can deploy at 1 m/s, unlike automatic support.
    if not world.load_road_preview(data,sha,1.0,true,10.0,0.0,1.0,0.0,true,.010,true,true,true,true) or not world.step_ticks(0,12,0.,0.,0.,0.,0,0.,true,true,false,false,0,1):
        reject("Manual request")
        return
    var feet: Array=world.snapshot()["foot_support_candidate"]
    if not feet[0]["requested"] or float(feet[0]["deployment"])<=0.0 or feet[1]["requested"] or float(feet[1]["deployment"])!=0.0:
        reject("Manual foot selectivity")
        return
    var runs: Array=[]
    for enabled in [false,true]:
        for scenario in ["walk","hill_15"]:
            var hill: bool=scenario=="hill_15"
            var path:=folder.path_join("hill_15.brmesh") if hill else flat
            data=FileAccess.get_file_as_bytes(path)
            sha=FileAccess.get_sha256(path)
            if not world.load_road_preview(data,sha,0.0 if hill else 1.0,true,15.0 if hill else 10.0,118.0 if hill else 0.0,1.0,0.0,true,.010,true,true,true,enabled):
                reject("Fixture load")
                return
            var count:=2400 if hill else 960
            var samples: Array=[]
            for tick in range(count+1):
                if tick>0:
                    var i:=tick-1
                    var steer:=0.0 if hill else .65
                    var throttle:=0.0
                    var front:=0.0
                    var rear:=0.0
                    var gear:=0
                    var clutch:=0.0
                    var starter:=false
                    var foot_mask:=0
                    if hill:
                        if i<480:
                            starter=true
                            front=.35
                            rear=.35
                            foot_mask=3
                        elif i<600:
                            gear=1
                            front=.35
                            rear=.35
                            foot_mask=3
                        elif i<840:
                            gear=1
                            throttle=.35
                            clutch=float(i-600)/240.0
                        elif i<2160:
                            gear=1
                            throttle=.35
                            clutch=1.0
                        else:
                            gear=1
                            front=.5
                            rear=.35
                    if not world.step_ticks(i,1,steer,throttle,front,rear,gear,clutch,true,true,starter,false,0,foot_mask):
                        reject("Step "+str(i))
                        return
                if tick%24!=0:
                    continue
                var state: Dictionary=world.snapshot()
                if not state.get("valid",false) or int(state["tick"])!=tick or state.get("standstill_feet")!=enabled or not state.get("kinematic_lean",false):
                    reject("State mismatch")
                    return
                var q: Quaternion=state["chassis"]["rotation"]
                var wheels: Array=[]
                for w in state["wheels"]:
                    wheels.append({"position":vec(w["position"]),"contact":w["contact"],"evaluated":w["evaluated"],
                        "spin_rad_s":w["spin_rad_s"],"steer_rad":w["steer_rad"],"suspension_m":w["suspension_m"]})
                var foot_samples: Array=[]
                for f in state["foot_support_candidate"]:
                    foot_samples.append({"deployment":f["deployment"],"requested":f["requested"],"surface_hit":f["surface_hit"],"normal_n":f["normal_n"],"tangent_n":f["tangent_n"]})
                    if tick==0 and (float(f["deployment"])!=0.0 or float(f["normal_n"])!=0.0):
                        reject("Foot reset")
                        return
                samples.append({"tick":tick,"position":vec(state["chassis"]["position"]),
                    "linear_velocity":vec(state["velocity"]),"rotation_xyzw":[q.x,q.y,q.z,q.w],
                    "engine_rpm":state["rpm"],"gear":state["gear"],"clutch":state["clutch"],
                    "lean_rad":state["lean_rad"],"kinematic_lean_target_rad":state["kinematic_lean_target_rad"],
                    "wheels":wheels,"foot_support":foot_samples,"firing":state["electrical_candidate"]["engine_running"]})
            runs.append({"enabled":enabled,"scenario":scenario,"samples":samples})
    var output:=FileAccess.open(args[1],FileAccess.WRITE)
    if output==null:
        reject("Output")
        return
    output.store_string(JSON.stringify({"scope":"c06_godot_foot_bridge","passed":true,"manual_foot_selectivity":true,"runs":runs})+"\n")
    output.close()
    print(JSON.stringify({"scope":"c06_godot_foot_bridge","passed":true,"run_count":runs.size(),"manual_foot_selectivity":true}))
    quit(0)

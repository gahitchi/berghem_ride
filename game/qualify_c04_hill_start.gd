# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree

const Viewer = preload("res://jolt_bike_viewer.tscn")

func _initialize() -> void:
    call_deferred("_test")

func _test() -> void:
    var scene = Viewer.instantiate()
    root.add_child(scene)
    if scene.failed or not scene.c04_visual_ready:
        quit(1)
        return
    scene.set_process(false)
    scene.set_physics_process(false)
    for mode in ["keyboard", "clutch-feed", "friction-zone", "feet-down"]:
        if not scene._reset():
            quit(1)
            return
        var state: Dictionary=scene.world.snapshot()
        var start: Vector3=state["chassis"]["position"]
        var forward:=Vector3(scene.road_spawn[2],0.0,scene.road_spawn[3])
        for i in range(32*60):
            var t:=i/60.0
            var gear:=0 if t<2.0 else 1
            var throttle:=0.0
            var clutch:=0.0
            var front:=.55
            var rear:=.42
            var feet:=3
            if t>=2.5:
                var launch:=t-2.5
                var speed: float=state["velocity"].dot(forward)
                feet=3 if mode=="feet-down" and absf(speed)<.55 else 0
                match mode:
                    "keyboard":
                        throttle=1.0
                        clutch=clampf(launch*2.0,0.0,1.0)
                        front=0.0
                        rear=0.0
                    "clutch-feed":
                        throttle=1.0
                        clutch=minf(clampf((launch-.34)*.57,0.0,1.0),clampf(.32+speed*.32,.32,1.0))
                        front=.52*clampf((.86-launch)/.30,0.0,1.0)
                        rear=.35*clampf((1.04-launch)/.29,0.0,1.0)
                    _:
                        throttle=clampf(.24+(2050.0-float(state["rpm"]))*.00022,.10,.55)
                        clutch=minf(clampf((launch-.34)*.57,0.0,1.0),clampf(.32+speed*.32,.32,1.0))
                        front=.52*clampf((.86-launch)/.30,0.0,1.0)
                        rear=.35*clampf((1.04-launch)/.29,0.0,1.0)
            if not scene.world.step_ticks(state["tick"],4,0.0,throttle,front,rear,gear,clutch,true,true,t<2.0,false,0,feet):
                quit(1)
                return
            state=scene.world.snapshot()
            if i%12==11:
                var position: Vector3=state["chassis"]["position"]
                var velocity: Vector3=state["velocity"]
                var wheels: Array=state["wheels"]
                var contacts: Array=state["foot_support_candidate"]
                print("C04_HILL " + JSON.stringify({
                    "mode":mode,"s":t,"advance":(position-start).dot(forward),
                    "rise":position.y-start.y,"speed":velocity.dot(forward),
                    "rpm":state["rpm"],"gear":state["gear"],"clutch":clutch,"throttle":throttle,
                    "front_brake":front,"rear_brake":rear,
                    "firing":state["electrical_candidate"]["engine_running"],
                    "rear_spin_rad_s":wheels[1]["spin_rad_s"],
                    "rear_grip_limit_n":float(state["chassis_candidate"]["axles"][1]["grip_longitudinal_limit_nms"])*240.0,
                    "rear_normal_n":float(wheels[1]["normal_lambda_nms"])*240.0,
                    "front_contact":wheels[0]["contact"],"rear_contact":wheels[1]["contact"],
                    "foot_tangent_n":float(contacts[0]["tangent_n"])+float(contacts[1]["tangent_n"]),
                    "rolling_nm":[state["chassis_candidate"]["axles"][0]["rolling_resistance_nm"],state["chassis_candidate"]["axles"][1]["rolling_resistance_nm"]]
                }))
                if (position-start).dot(forward)>9.0:
                    break
    quit()

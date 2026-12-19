# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
var scene
var out := OS.get_environment("DAMAGE_OUTPUT")
var file: FileAccess
func _initialize():
    run.call_deferred()

func run():
    scene=load("res://jolt_bike_viewer.tscn").instantiate()
    root.add_child(scene)
    scene.set_process(false)
    scene.set_physics_process(false)
    scene.notification(Node.NOTIFICATION_APPLICATION_FOCUS_IN)
    if scene.failed or not scene.c04_visual_ready:
        quit(2)
        return
    var spawn: Array=scene.road_spawn.duplicate()
    for trial in [["park",0.,5.],["slow",2.4,2.],["turn",8.,2.],["pulse",14.,1.5],["stop",14.,4.],["light",2.5,4.],["medium",6.,3.],["hard",16.,2.],["glance",12.,2.5]]:
        var label: String=trial[0]
        scene.speed=trial[1]
        scene.road_spawn=spawn.duplicate()
        if label in ["light","medium","hard"]:
            scene.road_spawn=[1163.2158182816815,386.6086685091463,-.9797744547530004,-.20010501696224575]
        if label=="glance":
            var heading:=Vector2(-.20010501696224575,.9797744547530004).rotated(.32)
            scene.road_spawn=[1163.2158182816815,386.6086685091463,heading.x,heading.y]
        if not scene._reset():
            quit(2)
            return
        file=FileAccess.open(out+"/"+label+".csv",FileAccess.WRITE)
        file.store_line("tick,steer,brake,x,y,z,speed,lean,front,rear,f_travel,r_travel,substeps,gap,angle,set,cuts,islands,us")
        for tick in range(roundi(trial[2]*240)):
            var t:=tick/240.
            var steer:=0.
            if t>.25:
                if label=="slow":steer=.38
                if label=="turn":steer=.19
                if label=="pulse" and t<.62:steer=.24
            var brake:=1. if label=="park" or (label=="stop" and t>=.25) else 0.
            var start:=Time.get_ticks_usec()
            if not scene.world.step_ticks(tick,1,steer,0.,brake,brake,0,0.):
                push_error(label+" rejected tick "+str(tick))
                quit(3)
                return
            var us:=Time.get_ticks_usec()-start
            var s: Dictionary=scene.world.snapshot()
            scene.state=s
            var v: Vector3=s.velocity
            var x: Vector3=s.chassis.position
            var f: Dictionary=s.wheels[0]
            var r: Dictionary=s.wheels[1]
            file.store_csv_line(PackedStringArray([tick+1,steer,brake,x.x,x.y,x.z,Vector2(v.x,v.z).length(),rad_to_deg(s.lean_rad),int(f.contact),int(r.contact),f.suspension_m,r.suspension_m,s.get("substeps",1),s.get("gap",0),s.get("angle",0),s.get("plastic",0),s.get("cuts",0),s.get("islands",1),us]))
        file.close()
        print(label," ",scene.state.velocity," ",scene.state.lean_rad," ",scene.state.get("breaks",[]))
    quit(0)

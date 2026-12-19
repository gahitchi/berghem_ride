# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
var scene
var out := OS.get_environment("DAMAGE_OUTPUT")
var file: FileAccess
var graphics := DisplayServer.get_name()!="headless"
var playback := OS.get_environment("DAMAGE_REPLAY")
const Metrics=preload("res://diagnostic_metrics.gd")

func present():
    scene.running=true
    scene.session_menu.hide()
    scene._mirror()
    scene._process(1./60.)

func replay():
    var recording:=FileAccess.open_compressed(playback,FileAccess.READ,FileAccess.COMPRESSION_ZSTD)
    if not recording:
        quit(2)
        return
    var frames: Array=recording.get_var(false)
    scene.ride_camera.mode=3
    for sample in frames:
        scene.state=sample
        present()
        if not out.is_empty() and sample.tick in [40,76,84,108,136,188,300]:
            var captured: Dictionary={}
            var asset: Node3D=scene.bike_visual.detail.asset
            for obj in asset.find_children("*","MeshInstance3D",true,false):
                if not obj.is_visible_in_tree():
                    continue
                var t: Transform3D=obj.global_transform
                captured[obj.name]=[[t.origin.x,t.origin.y,t.origin.z],[t.basis.x.x,t.basis.x.y,t.basis.x.z],[t.basis.y.x,t.basis.y.y,t.basis.y.z],[t.basis.z.x,t.basis.z.y,t.basis.z.z]]
            var dest:=FileAccess.open(out+"/"+str(sample.tick)+".json",FileAccess.WRITE)
            dest.store_string(JSON.stringify(captured))
            dest.close()
        if graphics:
            await create_timer(.05).timeout
    print("Damage recording ",frames.size()," poses, final islands ",scene.state.islands)
    scene.ride_audio.suspend()
    await create_timer(.15).timeout
    quit(0)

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
    if not playback.is_empty():
        await replay()
        return
    var viewport:=root.get_viewport_rid()
    if graphics:
        if not RenderingServer.get_video_adapter_name().contains("RTX 4050") or RenderingServer.get_current_rendering_method()!="forward_plus" or root.size!=Vector2i(1920,1080):
            push_error("Expected 1080p Forward+ on RTX 4050")
            quit(2)
            return
        RenderingServer.viewport_set_measure_render_time(viewport,true)
    var spawn: Array=scene.road_spawn.duplicate()
    for trial in [["park",0.,5.],["slow",2.4,2.],["turn",8.,2.],["pulse",14.,1.5],["stop",14.,4.],["tap",1.3,6.],["touch",1.8,5.],["bump",2.1,5.],["light",2.5,4.],["medium",6.,3.],["hard",16.,2.],["glance",12.,3.2],["recover",12.,3.2]]:
        var label: String=trial[0]
        scene.speed=trial[1]
        scene.road_spawn=spawn.duplicate()
        if label in ["tap","touch","bump","light","medium","hard"]:
            scene.road_spawn=[1163.2158182816815,386.6086685091463,-.9797744547530004,-.20010501696224575]
        if label in ["glance","recover"]:
            var heading:=Vector2(-.20010501696224575,.9797744547530004).rotated(.32)
            scene.road_spawn=[1163.2158182816815,386.6086685091463,heading.x,heading.y]
        if not scene._reset():
            quit(2)
            return
        if scene.state.get("islands",1)!=1 or scene.state.get("plastic",0.)!=0. or scene.state.tick!=0:
            push_error("History survived restart")
            quit(4)
            return
        var record: Array=[]
        var frames:=PackedFloat64Array()
        var gpu:=PackedFloat64Array()
        var cpu:=PackedFloat64Array()
        var memory:=0
        var last:=0
        var batch:=4 if graphics else 1
        if graphics:
            present()
            for warmup in 60:
                await RenderingServer.frame_post_draw
            last=Time.get_ticks_usec()
        file=FileAccess.open(out+"/"+label+".csv",FileAccess.WRITE)
        file.store_line("tick,steer,brake,x,y,z,speed,lean,front,rear,f_travel,r_travel,substeps,gap,angle,set,cuts,islands,us,release_error,front_y,rear_y,wheelbase,steering,front_axle_x,front_axle_y,front_axle_z")
        for tick in range(0,roundi(trial[2]*240),batch):
            var t:=tick/240.
            var steer:=0.
            if t>.25:
                if label=="slow":steer=.38
                if label=="turn":steer=.19
                if label=="pulse" and t<.62:steer=.24
            var brake:=1. if label=="park" or (label=="stop" and t>=.25) else 0.
            if label=="recover" and t>=2.38:
                steer=-.12
                brake=.14
            var start:=Time.get_ticks_usec()
            if not scene.world.step_ticks(tick,batch,steer,0.,brake,brake,0,0.):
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
            var axle: Vector3=(s.chassis.rotation as Quaternion).inverse()*(f.rotation*Vector3.UP)
            file.store_csv_line(PackedStringArray([tick+batch,steer,brake,x.x,x.y,x.z,Vector2(v.x,v.z).length(),rad_to_deg(s.lean_rad),int(f.contact),int(r.contact),f.suspension_m,r.suspension_m,s.get("substeps",1),s.get("gap",0),s.get("angle",0),s.get("plastic",0),s.get("cuts",0),s.get("islands",1),us,s.get("release_error",0.),f.position.y,r.position.y,f.position.distance_to(r.position),f.steer_rad,axle.x,axle.y,axle.z]))
            if graphics:
                present()
                await RenderingServer.frame_post_draw
                var now:=Time.get_ticks_usec()
                frames.append((now-last)/1000.)
                last=now
                gpu.append(RenderingServer.viewport_get_measured_render_time_gpu(viewport))
                cpu.append(RenderingServer.viewport_get_measured_render_time_cpu(viewport))
                memory=maxi(memory,int(Performance.get_monitor(Performance.RENDER_VIDEO_MEM_USED)))
            elif tick%4==3:
                present()
                if label in ["turn","glance","hard"] and s.has("structure"):
                    record.append(s)
        if graphics:
            var metrics:=Metrics.new()
            print("FRAMES ",label," ",JSON.stringify({"frame":metrics.stats(frames),"gpu":metrics.stats(gpu),"cpu":metrics.stats(cpu),"bytes":memory}))
            root.get_texture().get_image().save_png(out+"/"+label+".png")
        if not record.is_empty():
            var saved:=FileAccess.open_compressed(out+"/"+label+".brpose",FileAccess.WRITE,FileAccess.COMPRESSION_ZSTD)
            saved.store_var(record,false)
            saved.close()
        file.close()
        print(label," ",scene.state.velocity," ",scene.state.lean_rad," ",scene.state.get("breaks",[]))
    scene.ride_audio.suspend()
    await create_timer(.15).timeout
    quit(0)

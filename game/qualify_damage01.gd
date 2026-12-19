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
    # Offline pose export has no audio clock to drain a generator.
    if not graphics:
        scene.ride_audio.muted=true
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
    var trials: Array=[["park",0.,5.],["slow",2.4,2.],["turn",8.,2.],["pulse",14.,1.5],["stop",14.,4.],["tap",1.3,6.],["touch",1.8,5.],["bump",2.1,5.],["light",2.5,4.],["medium",6.,3.],["hard",16.,2.],["glance",12.,3.2],["recover",12.,3.2]]
    if OS.get_environment("BR_POWER")=="1":
        trials.append_array([["up",0.,12.],["down",0.,12.],["return",12.,10.]])
    if OS.get_environment("BR_DISCONNECT")=="1":
        trials.append(["disconnect",16.,2.])
    for trial in trials:
        var label: String=trial[0]
        var select:=OS.get_environment("BR_CASES")
        if not select.is_empty() and not label in select.split(","):
            continue
        scene.speed=trial[1]
        scene.road_spawn=spawn.duplicate()
        if label in ["tap","touch","bump","light","medium","hard","disconnect"]:
            scene.road_spawn=[1163.2158182816815,386.6086685091463,-.9797744547530004,-.20010501696224575]
        if label=="up":
            scene.road_spawn=[1096.60103075,449.99811318,-.974,.225]
        if label=="down":
            scene.road_spawn=[1029.83,463.24,.982,-.192]
        if label in ["up","down"]:
            var u:=Vector2(scene.road_spawn[2],scene.road_spawn[3]).normalized()
            scene.road_spawn[2]=u.x
            scene.road_spawn[3]=u.y
        if label in ["glance","recover","return"]:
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
        var capture:=OS.get_environment("BR_CAPTURE")=="1"
        var visual_error:=0.
        var max_scale:=0.
        var timing: FileAccess
        if graphics:
            timing=FileAccess.open(out+"/"+label+"-frames.csv",FileAccess.WRITE)
            timing.store_line("tick,wall_ms,native_ms,render_cpu_ms,render_gpu_ms,vram_bytes,cuts,plastic,unix_s")

        if graphics:
            present()
            for warmup in 60:
                await RenderingServer.frame_post_draw
            last=Time.get_ticks_usec()
        file=FileAccess.open(out+"/"+label+".csv",FileAccess.WRITE)
        var meters: Array=scene.state.get("audit",{}).keys()
        file.store_line("tick,steer,brake,x,y,z,speed,lean,front,rear,f_travel,r_travel,substeps,gap,angle,set,cuts,islands,us,release_error,front_y,rear_y,wheelbase,steering,front_axle_x,front_axle_y,front_axle_z,throttle,gear_cmd,lever,starter,rpm,firing,clutch_nm,ratio,front_n,rear_n,heading_x,heading_z,grip_bias,support_path,chain,front_ground,rear_ground"+("" if meters.is_empty() else ",audit_"+",audit_".join(meters)))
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
            var throttle:=0.
            var gear:=0
            var lever:=0.
            var starter:=false
            if label in ["up","down"]:
                starter=t<1.
                brake=.4 if t<1.2 else (.36 if t>=10.3 else 0.)
                gear=0 if t<1. else (1 if t<5.4 else 2)
                lever=clampf((t-1.1)/1.4,0.,1.)
                if t>=5.2:
                    lever=clampf((t-5.45)/.42,0.,1.)
                throttle=.76 if t>=1. and t<10.25 and not (t>=5.2 and t<5.45) else 0.
                if t>10.25: lever=0.
                if t>=3.5 and t<4.: steer=.06
                if t>=4. and t<4.5: steer=-.06
                if t>=8. and t<8.5: steer=-.12
                if t>=8.5 and t<9.: steer=.12
            if label=="return" and t>=2.4:
                starter=t<3.25
                gear=2 if t>=3.4 else 0
                lever=clampf((t-3.5)/.5,0.,1.)
                throttle=.41 if t>=3.2 else 0.
                steer=-.12 if t<3.4 else (-.25 if t<6. else (-.17 if t<8. else -.06))
                if t>=4.: throttle=.54
            if label=="disconnect" and t>=.5:
                starter=true
                gear=1
                lever=1. if t>=.6 else 0.
                steer=.35
                throttle=.8
                brake=.6
            var start:=Time.get_ticks_usec()
            if not scene.world.step_ticks(tick,batch,steer,throttle,brake,brake,gear,lever,true,true,starter):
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
            var heading: Vector3=s.chassis.rotation*Vector3.BACK
            var row: Array=[tick+batch,steer,brake,x.x,x.y,x.z,Vector2(v.x,v.z).length(),rad_to_deg(s.lean_rad),int(f.contact),int(r.contact),f.suspension_m,r.suspension_m,s.get("substeps",1),s.get("gap",0),s.get("angle",0),s.get("plastic",0),s.get("cuts",0),s.get("islands",1),us,s.get("release_error",0.),f.position.y,r.position.y,f.position.distance_to(r.position),f.steer_rad,axle.x,axle.y,axle.z,throttle,gear,lever,int(starter),s.rpm,int(s.electrical_candidate.engine_running),s.crank.clutch_nm,s.crank.ratio,f.normal_lambda_nms*240./batch,r.normal_lambda_nms*240./batch,heading.x,heading.z,s.get("grip_bias",0.),int(s.get("support_path",true)),int(s.get("chain",true)),f.contact_surface,r.contact_surface]
            for key in meters:
                row.append(s.audit[key])
            file.store_csv_line(PackedStringArray(row))
            if graphics or tick%4==3:
                present()
                if s.has("structure"):
                    var detail=scene.bike_visual.detail
                    for obj in detail.binds:
                        var key: String=detail.BIND[String(obj.name)]
                        var part: Dictionary=s.structure[key]
                        var pose:=Basis(part.rotation as Quaternion)
                        var expected: Vector3=part.position+pose*(detail.binds[obj].origin-part.rest)
                        if part.has("phase"): expected=part.position
                        visual_error=maxf(visual_error,obj.global_position.distance_to(expected))
                        max_scale=maxf(max_scale,obj.global_basis.get_scale().abs().length())
                    if not is_finite(max_scale) or visual_error>.003:
                        push_error("Visual registration failed at "+label+" "+str(tick))
                        quit(5)
                        return
            if graphics:
                await RenderingServer.frame_post_draw
                var now:=Time.get_ticks_usec()
                frames.append((now-last)/1000.)
                last=now
                gpu.append(RenderingServer.viewport_get_measured_render_time_gpu(viewport))
                cpu.append(RenderingServer.viewport_get_measured_render_time_cpu(viewport))
                memory=maxi(memory,int(Performance.get_monitor(Performance.RENDER_VIDEO_MEM_USED)))
                timing.store_csv_line(PackedStringArray([tick+batch,frames[-1],us/1000.,cpu[-1],gpu[-1],Performance.get_monitor(Performance.RENDER_VIDEO_MEM_USED),s.get("cuts",0),s.get("plastic",0),Time.get_unix_time_from_system()]))
                if capture and ((label=="hard" and tick in [40,60,64,68,72,80,92,112,148]) or (label=="medium" and tick in [168,176,184,192,216,248,480]) or (label=="return" and tick in [472,480,500,1300,2000])):
                    root.get_texture().get_image().save_png(out+"/"+label+"-"+str(tick+batch)+".png")
            elif tick%4==3:
                if label in ["turn","glance","medium","hard","return"] and s.has("structure"):
                    record.append(s)
        if graphics:
            timing.close()
            var metrics:=Metrics.new()
            print("FRAMES ",label," ",JSON.stringify({"frame":metrics.stats(frames),"gpu":metrics.stats(gpu),"cpu":metrics.stats(cpu),"bytes":memory}))
            root.get_texture().get_image().save_png(out+"/"+label+".png")
        if not record.is_empty():
            var saved:=FileAccess.open_compressed(out+"/"+label+".brpose",FileAccess.WRITE,FileAccess.COMPRESSION_ZSTD)
            saved.store_var(record,false)
            saved.close()
        if scene.state.has("paths"):
            var islands: Array=[]
            for member in scene.state.structure.values():
                islands.append(member.island)
            var summary:=FileAccess.open(out+"/"+label+".json",FileAccess.WRITE)
            summary.store_string(JSON.stringify({"registration_m":visual_error,"max_scale_norm":max_scale,"paths":scene.state.paths,"partition":islands,"audit":scene.state.audit},"  ",true,true))
            summary.close()
        file.close()
        print(label," ",scene.state.velocity," ",scene.state.lean_rad," ",scene.state.get("breaks",[]))
    if not scene._reset() or scene.state.tick!=0 or scene.state.get("islands",1)!=1 or scene.state.get("plastic",0.)!=0. or scene.state.get("cuts",0)!=0:
        push_error("Final reset failed")
        quit(4)
        return
    print("Final reset clean")
    scene.ride_audio.suspend()
    await create_timer(.15).timeout
    quit(0)

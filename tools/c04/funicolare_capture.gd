# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree

const Scene = preload("res://jolt_bike_viewer.tscn")
var folder := OS.get_environment("CAPTURE_DIR")
var trace := OS.get_environment("C06_TRACE")
var failed := false
var mura := OS.get_environment("MURA_WINDOW")
var window := {}

func _init():
    if not mura.is_empty():
        window=JSON.parse_string(FileAccess.get_file_as_string(mura))

func _initialize():
    call_deferred("capture")

func shot(cam, tag, crop=false):
    for i in range(8):
        await RenderingServer.frame_post_draw
    var im := root.get_texture().get_image()
    print(tag," ",cam.global_transform," vfov=",cam.fov," ",im.get_size())
    if crop:
        var w := roundi(im.get_height()*861.0/725.0)
        im = im.get_region(Rect2((im.get_width()-w)/2,0,w,im.get_height()))
    if im.save_png(folder+"/"+tag+".png") != OK:
        failed = true

func capture():
    root.content_scale_mode = Window.CONTENT_SCALE_MODE_VIEWPORT
    root.content_scale_size = Vector2i(1280,720) if OS.get_environment("VIALE_FILM_ONLY")=="1" else Vector2i(1920,1080)
    root.content_scale_aspect = Window.CONTENT_SCALE_ASPECT_KEEP
    await process_frame
    var ride=Scene.instantiate()
    root.add_child(ride)
    if ride.failed or not ride.c04_visual_ready or not ride.state.get("valid",false):
        quit(1)
        return
    ride.process_mode=Node.PROCESS_MODE_DISABLED
    ride.ride_audio.suspend()
    ride.ride_camera.mode=2
    ride._mirror()
    ride.label.get_parent().hide()
    ride.ride_camera.present(ride.camera,ride.chassis,ride.wheels,0.0)
    var avenue = OS.get_environment("VIALE_CAMERAS")
    if OS.get_environment("VIALE_FILM_ONLY")=="1":
        await film(ride)
        quit(2 if failed else 0)
        return
    if not avenue.is_empty():
        await viale(ride,avenue)
    else:
        await station(ride)
    await profile(ride)

func station(ride):
    await shot(ride.camera,"rider")
    ride.chassis.hide()
    for w in ride.wheels:
        w.hide()
    ride.camera.position=Vector3(657.913,-85.72,725.745)
    ride.camera.look_at(Vector3(657.9,-84,705.2))
    ride.camera.fov=52
    await shot(ride.camera,"street")
    ride.camera.position=Vector3(666.41814,-85.82610,718.76902)
    ride.camera.look_at(Vector3(677.85411,-85.75721,707.52764))
    ride.camera.fov=44.096
    await shot(ride.camera,"approach")
    # Convert the Blender photo axes to the Godot station frame.
    var fit = JSON.parse_string(FileAccess.get_file_as_string(trace+"/../model.json")).params
    var station := Basis(Vector3.UP,-atan2(.22154419,.97515033))
    var datum := Vector3(658.198,-87.00458,705.1695)
    var axes := Basis(Vector3.RIGHT,-PI/2)
    var orientation := Basis.from_euler(Vector3(PI/2+fit[4],fit[5],fit[3]),EULER_ORDER_ZYX)
    ride.camera.transform=Transform3D(station*axes*orientation,datum+station*Vector3(fit[0],fit[2],fit[1]))
    ride.camera.fov=rad_to_deg(2*atan(362.5/fit[6]))
    await shot(ride.camera,"reference",true)
    ride.camera.position=datum+station*Vector3(-1.175,1.66,6.65)
    ride.camera.look_at(datum+station*Vector3(-1.175,1.99,0))
    ride.camera.fov=47
    await shot(ride.camera,"entrance")
    ride.camera.position=Vector3(671,-85.2,711)
    ride.camera.look_at(Vector3(691,-82,723))
    ride.camera.fov=62
    await shot(ride.camera,"opposite")

func profile(ride):
    var size := root.get_texture().get_image().get_size()
    if size != Vector2i(1920,1080):
        push_error("Unexpected render target")
        quit(3)
        return
    var samples = avenue_samples() if not OS.get_environment("VIALE_CAMERAS").is_empty() else JSON.parse_string(FileAccess.get_file_as_string(trace+"/replay.json"))
    ride.chassis.show()
    for wheel in ride.wheels:
        wheel.show()
    var times := PackedFloat64Array()
    var peak := 0
    var draws := 0
    for i in range(90):
        pose(ride,samples[0])
        await RenderingServer.frame_post_draw
    var last := Time.get_ticks_usec()
    for frame in samples:
        pose(ride,frame)
        await RenderingServer.frame_post_draw
        var now := Time.get_ticks_usec()
        times.append((now-last)/1000.0)
        last=now
        peak=maxi(peak,RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_VIDEO_MEM_USED))
        draws=maxi(draws,RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME))
    var log_file := FileAccess.open(folder+"/metrics.json",FileAccess.WRITE)
    log_file.store_string(JSON.stringify({"resolution":[size.x,size.y],"peak_bytes":peak,"max_draws":draws,"ms":times,"gpu":RenderingServer.get_video_adapter_name()}))
    log_file.close()
    if OS.get_environment("C06_FILM")=="1":
        await film(ride)
    quit(2 if failed else 0)

func vec(a):
    return Vector3(a[0],a[1],a[2])

func rot(a):
    return Quaternion(a[0],a[1],a[2],a[3]).normalized()

# Jolt GetWheelWorldTransform uses local +Y as the model axle and
# +Z as its reference up. The telemetry omits angular phase.
func wheel_rotation(q,front,steer,spin):
    var axle=Basis(Vector3.FORWARD,Vector3.LEFT,Vector3.UP).get_rotation_quaternion()
    var axis=Vector3.UP.rotated(Vector3.RIGHT,deg_to_rad(-25.0)) if front else Vector3.UP
    return q*Quaternion(axis,steer)*Quaternion(Vector3.RIGHT,spin)*axle

func pose(ride,frame):
    var cam=ride.camera
    var q=rot(frame.rotation)
    ride.chassis.position=vec(frame.position)
    ride.chassis.quaternion=q
    for i in range(2):
        ride.wheels[i].position=ride.chassis.position+q*Vector3(0,-.52,.68 if i==0 else -.66)
        ride.wheels[i].quaternion=q
        if frame.has("wheels"):
            ride.wheels[i].position=vec(frame.wheels[i].position)
            ride.wheels[i].quaternion=wheel_rotation(q,i==0,frame.wheels[i].steer_rad,0)
            ride.state.wheels[i].steer_rad=frame.wheels[i].steer_rad
    if frame.has("wheels"):
        ride.state.rider_offset_m=frame.offset
        ride.bike_visual.update_pose(ride.state)
    cam.position=vec(frame.position)+q*Vector3(0,.84,-.015)
    cam.quaternion=q*Quaternion(Vector3.UP,PI)*Quaternion(Vector3.RIGHT,deg_to_rad(-14))
    cam.fov=78

func film(ride):
    var source := FileAccess.open(trace+"/ride.jsonl",FileAccess.READ)
    var encoder={}
    var stream: FileAccess
    if OS.get_environment("VIALE_FILM_ONLY")=="1":
        encoder=OS.execute_with_pipe("ffmpeg",["-nostdin","-loglevel","error","-f","mjpeg","-framerate","10","-i","pipe:0","-pix_fmt","yuv420p","-c:v","libx264","-preset","veryfast","-crf","25","-maxrate","2800k","-bufsize","5600k","-threads","4","-movflags","+faststart",folder+"/ride.mp4"])
        stream=encoder.get("stdio")
    else:
        stream=FileAccess.open(folder+"/ride.mjpeg",FileAccess.WRITE)
    if stream == null:
        push_error("Could not start recording")
        failed=true
        return
    var a=JSON.parse_string(source.get_line())
    ride.ride_camera.mode=0
    ride.ride_camera.reset()
    ride.bike_visual.set_cockpit(false)
    var spin=[0.0,0.0]
    var frames=0
    var avenue=not OS.get_environment("VIALE_CAMERAS").is_empty()
    var limit=810 if avenue else 105
    if not window.is_empty():
        for i in range(window.first):
            a=JSON.parse_string(source.get_line())
        limit=window.end_m
    var steps=1 if avenue else 3
    var dt=0.1/steps
    while not source.eof_reached():
        var b=JSON.parse_string(source.get_line())
        if b.get("route",{}).get("along_m",0)>limit: break
        for j in range(steps):
            var t=float(j)/steps
            var q=rot(a.rotation_xyzw).slerp(rot(b.rotation_xyzw),t)
            ride.chassis.position=vec(a.position).lerp(vec(b.position),t)
            ride.chassis.quaternion=q
            ride.state.chassis.position=ride.chassis.position
            ride.state.chassis.rotation=q
            for i in range(2):
                var wheel=ride.wheels[i]
                wheel.position=vec(a.wheels[i].position).lerp(vec(b.wheels[i].position),t)
                spin[i]+=a.wheels[i].spin_rad_s*dt
                wheel.quaternion=wheel_rotation(q,i==0,a.wheels[i].steer_rad,spin[i])
                ride.state.wheels[i].steer_rad=a.wheels[i].steer_rad
            ride.state.rider_offset_m=a.rider_offset_m
            ride.bike_visual.update_pose(ride.state)
            ride.ride_camera.update_target(ride.chassis,ride.state,ride.road_spawn)
            ride.ride_camera.present(ride.camera,ride.chassis,ride.wheels,dt)
            await RenderingServer.frame_post_draw
            var im := root.get_texture().get_image()
            if im.get_size()!=Vector2i(1280,720):
                im.resize(1280,720,Image.INTERPOLATE_BILINEAR)
            stream.store_buffer(im.save_jpg_to_buffer(.89))
            frames+=1
        a=b
    stream.close()
    if not encoder.is_empty():
        while OS.is_process_running(encoder.pid):
            await process_frame
        if OS.get_process_exit_code(encoder.pid)!=0:
            failed=true
            push_error("Encoder failed")
    print("replay frames ",frames)

func avenue_samples():
    var source := FileAccess.open(trace+"/ride.jsonl",FileAccess.READ)
    var samples=[]
    while not source.eof_reached():
        var frame=JSON.parse_string(source.get_line())
        var along=frame.get("route",{}).get("along_m",0.0)
        if not window.is_empty() and along<window.begin_m:
            continue
        if along > window.get("end_m",810):
            break
        samples.append({"position":frame.position,"rotation":frame.rotation_xyzw,"along":along,"wheels":frame.wheels,"offset":frame.rider_offset_m})
    return samples

func viale(ride,path):
    var cam=ride.camera
    var samples=avenue_samples()
    var index=0
    var stations=window.get("stations",[128,230,314,405,535,630,706,752,785,805])
    for distance in stations:
        var target=distance if window.is_empty() else window.targets[str(int(distance))]
        while samples[index].along<target:
            index+=1
        var sample=samples[index]
        pose(ride,sample)
        ride.chassis.show()
        for w in ride.wheels:
            w.show()
        await shot(cam,"rider-%03d"%distance)
        ride.chassis.hide()
        for w in ride.wheels:
            w.hide()
        var q=rot(sample.rotation)
        cam.position=vec(sample.position)+q*Vector3(0,1.08,0)
        cam.look_at(cam.position+q*Vector3(0,.085,1))
        cam.fov=57
        await shot(cam,"street-%03d"%distance)
    var setup=JSON.parse_string(FileAccess.get_file_as_string(path))
    var fits=JSON.parse_string(FileAccess.get_file_as_string(path.get_base_dir()+"/../cameras/fits.json"))
    if not window.is_empty():
        for key in window.views:
            var view=window.views[key]
            cam.position=vec(view[0])
            cam.look_at(vec(view[1]))
            cam.fov=view[2]
            await shot(cam,key)
    for key in setup.cameras:
        var f=setup.cameras[key]
        var p=fits[key].params
        var across=Basis(Vector3.UP,-atan2(f.right[1],f.right[0]))
        var axes=Basis(Vector3.RIGHT,-PI/2)
        var orientation=Basis.from_euler(Vector3(PI/2+p[4],p[5],p[3]),EULER_ORDER_ZYX)
        cam.transform=Transform3D(across*axes*orientation,vec(f.origin)+across*Vector3(p[0],p[2],p[1]))
        cam.fov=rad_to_deg(2*atan(fits[key].pixels[1]*.5/p[6]))
        await shot(cam,key)

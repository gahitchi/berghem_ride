# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree

const Scene = preload("res://jolt_bike_viewer.tscn")
var folder := OS.get_environment("CAPTURE_DIR")
var trace := OS.get_environment("C06_TRACE")
var failed := false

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
    root.content_scale_size = Vector2i(1920,1080)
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
    var size := root.get_texture().get_image().get_size()
    if size != Vector2i(1920,1080):
        push_error("Unexpected render target")
        quit(3)
        return
    var samples = JSON.parse_string(FileAccess.get_file_as_string(trace+"/replay.json"))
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

func pose(ride,frame):
    var cam=ride.camera
    var q=rot(frame.rotation)
    ride.chassis.position=vec(frame.position)
    ride.chassis.quaternion=q
    for i in range(2):
        ride.wheels[i].position=ride.chassis.position+q*Vector3(0,-.52,.68 if i==0 else -.66)
        ride.wheels[i].quaternion=q
    cam.position=vec(frame.position)+q*Vector3(0,.84,-.015)
    cam.quaternion=q*Quaternion(Vector3.UP,PI)*Quaternion(Vector3.RIGHT,deg_to_rad(-14))
    cam.fov=78

func film(ride):
    var source := FileAccess.open(trace+"/ride.jsonl",FileAccess.READ)
    var stream := FileAccess.open(folder+"/ride.mjpeg",FileAccess.WRITE)
    var a=JSON.parse_string(source.get_line())
    ride.ride_camera.mode=0
    ride.ride_camera.reset()
    ride.bike_visual.set_cockpit(false)
    var spin=[0.0,0.0]
    var frames=0
    while not source.eof_reached():
        var b=JSON.parse_string(source.get_line())
        if b.get("route",{}).get("along_m",0)>105: break
        for j in range(3):
            var t=j/3.0
            var q=rot(a.rotation_xyzw).slerp(rot(b.rotation_xyzw),t)
            ride.chassis.position=vec(a.position).lerp(vec(b.position),t)
            ride.chassis.quaternion=q
            ride.state.chassis.position=ride.chassis.position
            ride.state.chassis.rotation=q
            for i in range(2):
                var wheel=ride.wheels[i]
                wheel.position=vec(a.wheels[i].position).lerp(vec(b.wheels[i].position),t)
                spin[i]+=a.wheels[i].spin_rad_s/30.0
                wheel.quaternion=q*Quaternion(Vector3.UP,a.wheels[i].steer_rad)*Quaternion(Vector3.RIGHT,spin[i])
            ride.ride_camera.update_target(ride.chassis,ride.state,ride.road_spawn)
            ride.ride_camera.present(ride.camera,ride.chassis,ride.wheels,1.0/30)
            await RenderingServer.frame_post_draw
            var im := root.get_texture().get_image()
            im.resize(1280,720,Image.INTERPOLATE_BILINEAR)
            stream.store_buffer(im.save_jpg_to_buffer(.89))
            frames+=1
        a=b
    stream.close()
    print("replay frames ",frames)

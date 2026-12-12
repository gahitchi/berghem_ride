# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
# Headless Dummy audio-driver scheduling smoke; no actual device validation.
const Ride=preload("res://ride_audio.gd")

func _initialize() -> void:
    call_deferred("_run")

func fail(label: String) -> void:
    push_error(label)
    quit(1)

func state_at(t: float) -> Dictionary:
    var rpm:=4500.0+1800.0*sin(t*1.7)
    return {"valid":true,"powertrain_candidate":true,"tick":int(t*240.0),"rpm":rpm,"gear":2,"clutch":1.0,"velocity":Vector3(0,0,15),"chassis":{"position":Vector3.ZERO,"rotation":Quaternion.IDENTITY},"wheels":[{"contact":true},{"contact":true,"spin_rad_s":40.0}],"audio_candidate":{"throttle_request":.6},"electrical_candidate":{"engine_running":true}}

func run_mode(bank: String, spatial: bool,seconds: float,v3: bool=false) -> Dictionary:
    OS.set_environment("BR_AUDIO_ZONTES_V3","1" if v3 else "0")
    OS.set_environment("BR_AUDIO_BUFFER_SECONDS",str(seconds))
    OS.set_environment("BR_AUDIO_SPATIAL","1" if spatial else "0")
    OS.set_environment("BR_AUDIO_LOOP_BANK",bank)
    var ride=Ride.new()
    root.add_child(ride)
    if (v3 and not ride.use_zontes_v3) or (not v3 and ride.sample_bank==null) or (ride.spatial!=null)!=spatial:
        ride.queue_free()
        return {}
    var start:=Time.get_ticks_msec()
    var callbacks:=0
    var max_us:=0
    var warmup: Dictionary={}
    var last_frames:=0
    var progress_callbacks:=0
    while Time.get_ticks_msec()-start<5000:
        var t:=float(Time.get_ticks_msec()-start)/1000.0
        var before:=Time.get_ticks_usec()
        ride.present(state_at(t),true,t>=2.5)
        max_us=maxi(max_us,Time.get_ticks_usec()-before)
        callbacks+=1
        var current: Dictionary=ride.audio_stats()
        var submitted:=int(current["submitted_frames"])
        if submitted>last_frames:
            progress_callbacks+=1
        last_frames=submitted
        if t>=1.0 and warmup.is_empty():
            warmup=current.duplicate()
        await process_frame
    var stats: Dictionary=ride.audio_stats()
    if warmup.is_empty():
        ride.queue_free()
        return {}
    stats["steady_underrun_events"]=int(stats["underrun_events"])-int(warmup["underrun_events"])
    stats["steady_submitted_frames"]=int(stats["submitted_frames"])-int(warmup["submitted_frames"])
    stats["startup_underrun_events"]=warmup["underrun_events"]
    stats["progress_callbacks"]=progress_callbacks
    stats["callbacks"]=callbacks
    stats["elapsed_ms"]=Time.get_ticks_msec()-start
    stats["max_present_ms"]=float(max_us)/1000.0
    stats["active_before_pause"]=ride.active
    ride.present({},false,false)
    stats["paused"]=not ride.active and ride.playback==null
    ride.reset_audio()
    stats["reset"]=ride.audio_stats()["submitted_frames"]==0 and ride.audio_stats()["underrun_events"]==0
    ride.queue_free()
    await process_frame
    return stats

func _run() -> void:
    var args:=OS.get_cmdline_user_args()
    if args.size()!=1:
        fail("bank path required")
        return
    Engine.max_fps=60
    var camera:=Camera3D.new()
    root.add_child(camera)
    camera.position=Vector3(0,2,-4)
    camera.look_at(Vector3.ZERO)
    camera.current=true
    var results: Array[Dictionary]=[]
    for seconds in [.065,.13]:
        for spatial in [false,true]:
            var row: Dictionary=await run_mode(args[0],spatial,seconds)
            if row.is_empty():
                fail("mode setup")
                return
            results.append(row)
    for spatial in [false,true]:
        var row: Dictionary=await run_mode(args[0],spatial,.13,true)
        if row.is_empty():
            fail("V3 setup")
            return
        results.append(row)
    # Measure skips and pushes, but do not claim actual device behavior.
    var passed:=true
    for row in results:
        passed=passed and row["submitted_frames"]>0 and row["paused"] and row["reset"] and row["active_before_pause"] and row["buffer_failures"]==0 and row["steady_submitted_frames"]>70000
    # A comparative gate for this controlled driver, not a real-device claim.
    var improved: bool=int(results[2]["steady_underrun_events"])<int(results[0]["steady_underrun_events"]) and int(results[3]["steady_underrun_events"])<int(results[1]["steady_underrun_events"])
    var stable: bool=int(results[2]["steady_underrun_events"])==0 and int(results[3]["steady_underrun_events"])==0 and int(results[4]["steady_underrun_events"])==0 and int(results[5]["steady_underrun_events"])==0
    print(JSON.stringify({"scope":"c05_audio_dummy_driver","passed":passed and stable,"device_verified":false,"mixer_rate_hz":AudioServer.get_mix_rate(),"steady_state_zero_skips":stable,"improved":improved,"results":results}))
    quit(0 if passed and stable else 1)

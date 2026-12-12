# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
const Synth=preload("res://ride_audio_synth.gd")
const Spatial=preload("res://ride_audio_spatial.gd")
const Ride=preload("res://ride_audio.gd")

func _initialize() -> void:
    call_deferred("_run")

func require(ok: bool,label: String) -> bool:
    if not ok:
        push_error(label)
        quit(1)
        return false
    return true

func energy(frames: PackedVector2Array) -> float:
    var total:=0.0
    for s in frames:
        if not s.is_finite() or absf(s.x)>=1.0 or absf(s.y)>=1.0:
            return -1.0
        total+=s.x*s.x
    return total

func _run() -> void:
    var synth=Synth.new()
    var quiet: PackedVector2Array=synth.render(1024,{},true)
    if not require(energy(quiet)==0.0 and energy(synth.exhaust_stem)==0.0 and energy(synth.engine_stem)==0.0,"quiet stems"):return
    var ambient: PackedVector2Array=synth.render(2048,{"rpm":6000.0,"firing":true,"demand":.6},true)
    if not require(energy(ambient)==0.0 and energy(synth.exhaust_stem)>0.0 and energy(synth.engine_stem)>0.0,"engine is not duplicated into ambient"):return
    synth=Synth.new()
    ambient=synth.render(2048,{"speed":20.0,"road":1.0},true)
    if not require(energy(ambient)>0.0 and energy(synth.exhaust_stem)==0.0 and energy(synth.engine_stem)==0.0,"independent road ambience"):return
    var a=Synth.new()
    var b=Synth.new()
    var target: Dictionary={"rpm":6000.0,"demand":.6,"firing":true}
    for i in range(24):
        a.render(1000,target,true)
        var inside:=target.duplicate()
        inside["cockpit"]=true
        b.render(1000,inside,true)
    if not require(energy(b.exhaust_stem)<energy(a.exhaust_stem) and energy(b.exhaust_stem)>0.0,"cockpit attenuation"):return
    if not require(a.pulse_count==b.pulse_count,"one crank clock"):return
    var rig=Spatial.new()
    root.add_child(rig)
    rig.configure(Synth.RATE,.065)
    var q:=Quaternion(Vector3.UP,PI*.5)
    var p:=Vector3(10,2,3)
    if not require(rig.update_pose({"chassis":{"position":p,"rotation":q}}),"native pose"):return
    if not require(rig.emitters[0].global_position.is_equal_approx(p+q*Spatial.EXHAUST_LOCAL) and rig.emitters[1].global_position.is_equal_approx(p+q*Spatial.ENGINE_LOCAL),"chassis relative emitters"):return
    if not require(not rig.update_pose({"chassis":{"position":p}}),"reject incomplete pose"):return
    rig.stop()
    if not require(rig.available()==0 and rig.underruns()==0,"stopped streams"):return
    rig.queue_free()
    OS.set_environment("BR_AUDIO_SPATIAL","1")
    var ride=Ride.new()
    root.add_child(ride)
    if not require(ride.spatial!=null and ride.audio_stats()["spatial"],"opt-in emitter creation"):return
    ride.suspend()
    ride.reset_audio()
    if not require(ride.audio_stats()["underrun_events"]==0 and ride.audio_stats()["buffer_failures"]==0,"reset diagnostics"):return
    ride.queue_free()
    print(JSON.stringify({"scope":"c05_spatial_audio_contract","passed":true,"device_verified":false,"acoustically_calibrated":false}))
    quit(0)

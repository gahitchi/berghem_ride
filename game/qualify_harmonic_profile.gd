# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
const Synth=preload("res://ride_audio_synth.gd")
const Ride=preload("res://ride_audio.gd")
const Profile=preload("res://harmonic_profile.gd")

func _initialize() -> void:
    call_deferred("_run")

func require(ok: bool,label: String) -> bool:
    if not ok:
        push_error(label)
        quit(1)
        return false
    return true

func _run() -> void:
    var args:=OS.get_cmdline_user_args()
    if not require(args.size()==1,"profile argument"):return
    var p=Profile.new()
    if not require(p.load_profile(args[0]),"load numeric profile"):return
    if not require(p.rpms.size()==3 and p.rpms[0]==3000.0,"fixture anchors"):return
    for i in range(256):
        var phase:=float(i)/256.0
        var a: float=p.sample(3000.0,phase)
        var b: float=p.sample(6000.0,phase)
        if not require(absf(p.sample(4500.0,phase)-(a+b)*.5)<.00001,"interpolation"):return
        if not require(absf(p.sample(900.0,phase)-a)<.00001 and absf(p.sample(3000.0,phase+1.0)-a)<.00001,"clamp and wrap"):return
    if not require(not p.load_profile(args[0]+".missing") and p.rpms.size()==3,"transactional rejection"):return
    var synth=Synth.new()
    synth.harmonic_profile=p
    var baseline=Synth.new()
    var difference:=0.0
    for b in range(24):
        var target: Dictionary={"rpm":6000.0,"firing":true,"demand":.6}
        var x: PackedVector2Array=synth.render(1000,target)
        var y: PackedVector2Array=baseline.render(1000,target)
        for i in range(x.size()):
            if not require(x[i].is_finite() and absf(x[i].x)<1.0,"bounded output"):return
            difference+=absf(x[i].x-y[i].x)
    if not require(difference>1.0 and synth.pulse_count==baseline.pulse_count,"different tone same cadence"):return
    OS.unset_environment("BR_AUDIO_LOOP_BANK")
    OS.set_environment("BR_AUDIO_HARMONIC_PROFILE",args[0])
    var ride=Ride.new()
    root.add_child(ride)
    if not require(ride.harmonic_profile!=null,"runtime opt in"):return
    ride.reset_audio()
    if not require(ride.synth.harmonic_profile==ride.harmonic_profile,"reset retains profile"):return
    ride.queue_free()
    print(JSON.stringify({"scope":"c05_independent_harmonic_playback","passed":true,"actual_zontes_analyzed":false,"acoustically_calibrated":false}))
    quit(0)

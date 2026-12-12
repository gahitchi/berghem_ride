# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
const Bank=preload("res://engine_loop_bank.gd")
const Synth=preload("res://ride_audio_synth.gd")
const Ride=preload("res://ride_audio.gd")

func _initialize() -> void:
    call_deferred("_run")

func require(ok: bool, label: String) -> bool:
    if not ok:
        push_error(label)
        quit(1)
        return false
    return true

func _run() -> void:
    var args:=OS.get_cmdline_user_args()
    if not require(args.size()==1,"bank directory required"):return
    var b=Bank.new()
    if not require(b.load_bank(args[0]),"load verified bank"):return
    for rpm in range(0,13001,17):
        var w:=Bank.weights(float(rpm))
        if not require(absf(w.z*w.z+w.w*w.w-1.0)<1e-5,"equal power"):return
    var mid:=Bank.weights(sqrt(4500.0*6000.0))
    if not require(absf(mid.z-mid.w)<1e-5 and int(mid.x)==3 and int(mid.y)==4,"logarithmic midpoint"):return
    if not require(not b.load_bank(args[0].path_join("nonexistent")) and b.banks.size()==2,"failed load is transactional"):return
    var out:=PackedFloat32Array()
    for i in range(24000):
        var x: float=b.sample(6000.0,.6,24000.0)
        if not require(is_finite(x),"finite output"):return
        out.append(x)
    if not require(absf(b.cycle_clock-50.0)<.00001,"firing clock"):return
    b.clear()
    for i in range(24000):
        if not require(absf(b.sample(6000.0,.6,24000.0)-out[i])<1e-6,"deterministic playback"):return
    var synth=Synth.new()
    b.clear()
    synth.sample_bank=b
    var quiet: PackedVector2Array=synth.render(1024,{})
    for x in quiet:
        if not require(x==Vector2.ZERO,"engine off silence"):return
    var energy:=0.0
    for i in range(24):
        var frames: PackedVector2Array=synth.render(1000,{"rpm":6000.0,"demand":.6,"firing":true})
        for x in frames:
            if not require(x.is_finite() and absf(x.x)<1.0,"bounded output"):return
            energy+=x.x*x.x
    if not require(energy>0.0,"audible energy"):return
    var ride=Ride.new()
    OS.set_environment("BR_AUDIO_LOOP_BANK",args[0])
    root.add_child(ride)
    if not require(ride.sample_bank!=null,"runtime opt-in"):return
    ride.reset_audio()
    if not require(ride.synth.sample_bank==ride.sample_bank and ride.sample_bank.cycle_clock==0.0,"reset retains bank"):return
    ride.queue_free()
    print(JSON.stringify({"scope":"c05_loop_playback_contract","passed":true,"device_verified":false,"acoustically_calibrated":false}))
    quit(0)

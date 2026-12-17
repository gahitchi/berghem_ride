# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
# Pure synthesis contract; no audio device or native extension required.
const Synth = preload("res://ride_audio_synth.gd")
var checks: Array[String]=[]

func _initialize() -> void:
    call_deferred("_run")

func _require(ok: bool,reason: String) -> bool:
    if not ok:
        push_error("Audio qualification failed: "+reason)
        quit(1)
        return false
    checks.append(reason)
    return true

func _run() -> void:
    var synth=Synth.new()
    var quiet: PackedVector2Array=synth.render(1024,{})
    var silence:=true
    for s in quiet:
        if s!=Vector2.ZERO:
            silence=false
    if not _require(silence,"stationary_engine_off_silence"):
        return
    if not _require(synth.render(2049,{}).is_empty(),"frame_budget"):
        return
    var target: Dictionary={"rpm":6000.0,"firing":true,"demand":.6}
    # Settle pitch for one second before counting crank events.
    for i in range(24):
        synth.render(1000,target)
    var previous: int=synth.pulse_count
    var peak:=0.0
    var energy:=0.0
    var finite:=true
    for i in range(24):
        var block: PackedVector2Array=synth.render(1000,target)
        for s in block:
            finite=finite and s.is_finite()
            peak=maxf(peak,absf(s.x))
            energy+=s.x*s.x
    if not _require(finite and peak<1.0 and energy>0.0,"finite_bounded_combustion"):
        return
    if not _require(abs(synth.pulse_count-previous-50)<=1,"four_stroke_6000rpm_50hz"):
        return
    var a=Synth.new()
    var b=Synth.new()
    if not _require(a.render(1024,target)==b.render(1024,target),"repeatable_synthesis"):
        return
    var rolling: PackedVector2Array=a.render(1024,{"speed":12.0,"road":1.0})
    if not _require(rolling.size()==1024,"rolling_transition"):
        return
    var loaded:=Synth.new()
    var sliding:=Synth.new()
    var healthy:=true
    var extra_power:=0.0
    for i in range(4):
        var dry:=loaded.render(1024,{"speed":12.0,"road":1.0})
        var skid:=sliding.render(1024,{"speed":12.0,"road":1.0,"scrub":1.0})
        for j in range(1024):
            healthy=healthy and skid[j].is_finite() and absf(skid[j].x)<1.0
            extra_power+=skid[j].length_squared()-dry[j].length_squared()
    if not _require(healthy and extra_power>0.0,"bounded_sliding_noise"):
        return
    print(JSON.stringify({"scope":"ride_audio_synthesis_contract","checks":checks,"passed":true,"acoustically_calibrated":false,"device_verified":false}))
    quit(0)

# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
const Filter=preload("res://exhaust_response.gd")
const Synth=preload("res://ride_audio_synth.gd")

func _initialize() -> void:
    call_deferred("_run")

func require(ok: bool, label: String) -> bool:
    if not ok:
        push_error(label)
        quit(1)
        return false
    return true

func _run() -> void:
    var f=Filter.new()
    if not require(f.process(.25)==.25,"default bypass"):return
    if not require(f.configure(PackedFloat32Array([.5,.25,-.125])),"configure"):return
    for expected in [.5,.25,-.125,0.0,0.0]:
        var actual: float=f.process(1.0 if expected==.5 else 0.0)
        if not require(absf(actual-expected)<1e-6,"impulse response"):return
    f.clear()
    var input := PackedFloat32Array([1,.25,-.5,.75,0,-1,.3,0])
    var taps := PackedFloat32Array([.5,.25,-.125])
    for i in range(input.size()):
        var expected:=0.0
        for j in range(mini(i+1,taps.size())):
            expected+=input[i-j]*taps[j]
        if not require(absf(f.process(input[i])-expected)<1e-6,"direct FIR parity"):return
    if not require(not f.configure(PackedFloat32Array([5.0])),"invalid gain rejected"):return
    if not require(not f.configure(PackedFloat32Array()),"empty response rejected"):return
    f.clear()
    if not require(f.process(0.0)==0.0,"history reset"):return
    var baseline=Synth.new()
    var candidate=Synth.new()
    var target: Dictionary={"rpm":4500.0,"firing":true,"demand":.4}
    if not require(baseline.render(1024,target)==candidate.render(1024,target),"default determinism"):return
    baseline=Synth.new()
    candidate=Synth.new()
    if not require(candidate.configure_exhaust_response(PackedFloat32Array([.5,.25,-.125])),"synth configure"):return
    var a: PackedVector2Array=baseline.render(1024,target)
    var b: PackedVector2Array=candidate.render(1024,target)
    if not require(a!=b,"response affects combustion audio"):return
    for sample in b:
        if not require(sample.is_finite() and absf(sample.x)<1.0,"finite bounded output"):return
    print(JSON.stringify({"scope":"upstream_exhaust_response_contract","passed":true,"acoustically_calibrated":false}))
    quit(0)

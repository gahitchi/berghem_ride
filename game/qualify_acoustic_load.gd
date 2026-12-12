# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
const Observer=preload("res://acoustic_load.gd")

func _initialize() -> void:
    call_deferred("_run")

func require(ok: bool, label: String) -> bool:
    if not ok:
        push_error(label)
        quit(1)
        return false
    return true

func state(tick: int,work: float,rpm: float,throttle: float,gear: int=0,clutch: float=0.0,firing: bool=true) -> Dictionary:
    return {"valid":true,"powertrain_candidate":true,"tick":tick,"rpm":rpm,"gear":gear,"clutch":clutch,"audio_candidate":{"throttle_request":throttle},"electrical_candidate":{"engine_running":firing},"thermal_candidate":{"shaft_j":work},"wheels":[{},{"contact":true,"spin_rad_s":10.0}]}

func _run() -> void:
    var o=Observer.new()
    var a: Dictionary=o.observe(state(0,0.0,6000.0,.8))
    if not require(a["source"]=="throttle_fallback" and a["demand"]==.8,"initial fallback"):return
    var work := 6.5*TAU*100.0*.1
    var b: Dictionary=o.observe(state(24,work,6000.0,.8))
    if not require(b["source"]=="native_positive_shaft_work" and absf(float(b["demand"])-.5)<1e-6,"work to torque"):return
    if not require(o.observe(state(24,work,6000.0,.8))==b,"duplicate snapshot"):return
    var c: Dictionary=o.observe(state(48,work*2,6000.0,0.0,2,1.0))
    if not require(c["overrun_candidate"] and c["demand"]==0.0,"closed throttle coupled overrun candidate"):return
    var d: Dictionary=o.observe(state(72,work*3,6000.0,0.0,2,0.0))
    if not require(not d["overrun_candidate"] and absf(float(d["demand"])-.5)<1e-6,"disengaged clutch"):return
    var e: Dictionary=o.observe(state(96,work*3,6000.0,.8,2,1.0,false))
    if not require(e["demand"]==0.0 and e["source"]=="not_firing","ignition cutoff"):return
    if not require(o.observe(state(0,0.0,6000.0,.3))["source"]=="throttle_fallback","tick rewind"):return
    if not require(o.observe(state(24,1e9,6000.0,.3))["source"]=="throttle_fallback","implausible work"):return
    o.clear()
    if not require(o.observe(state(100,10.0,6000.0,.3))["source"]=="throttle_fallback","explicit clear"):return
    if not require(o.observe(state(300,20.0,6000.0,.3))["source"]=="throttle_fallback","long gap"):return
    var invalid := state(301,20.0,6000.0,.3)
    invalid["thermal_candidate"]={}
    if not require(o.observe(invalid)["source"]=="throttle_fallback","legacy snapshot"):return
    print(JSON.stringify({"scope":"c05_acoustic_load_contract","passed":true,"measured_load":false}))
    quit(0)

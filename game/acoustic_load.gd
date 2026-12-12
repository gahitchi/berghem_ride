# SPDX-License-Identifier: GPL-3.0-only
extends RefCounted
# Read-only observation of the existing native 240 Hz thermal work counter.
# No signed clutch torque, real fuel-cut model or measured acoustic load.
const TICK_RATE := 240.0
const MAX_CRANK_TORQUE_NM := 13.0 # native/zontes_powertrain_candidate.hpp
const MAX_CRANK_POWER_W := 10800.0
const MAX_GAP_TICKS := 120
var previous_tick := -1
var previous_work := 0.0
var previous_rpm := 0.0
var result: Dictionary = {}

func clear() -> void:
    previous_tick=-1
    previous_work=0.0
    previous_rpm=0.0
    result={}

func observe(state: Dictionary) -> Dictionary:
    var acoustic: Dictionary=state.get("audio_candidate",{})
    var electrical: Dictionary=state.get("electrical_candidate",{})
    var thermal: Dictionary=state.get("thermal_candidate",{})
    var throttle := float(acoustic.get("throttle_request",0.0))
    if not is_finite(throttle):
        throttle=0.0
    throttle=clampf(throttle,0.0,1.0)
    var firing := bool(electrical.get("engine_running",false))
    var fallback := {"demand":throttle if firing else 0.0,"source":"throttle_fallback","shaft_w":0.0,"overrun_candidate":false}
    if not state.get("valid",false) or not state.get("powertrain_candidate",false) or not thermal.has("shaft_j"):
        clear()
        return fallback
    var tick := int(state.get("tick",-1))
    var work := float(thermal["shaft_j"])
    var rpm := float(state.get("rpm",0.0))
    var clutch := float(state.get("clutch",0.0))
    if tick<0 or not is_finite(work) or work<0.0 or not is_finite(rpm) or rpm<0.0 or rpm>13000.0 or not is_finite(clutch) or clutch<0.0 or clutch>1.0:
        clear()
        return fallback
    # Repeated presentation callbacks do not create fake zero-work intervals.
    if tick==previous_tick and work==previous_work and rpm==previous_rpm:
        return result.duplicate()
    var gap := tick-previous_tick
    var power := 0.0
    var mean_rpm := (rpm+previous_rpm)*.5
    var usable := previous_tick>=0 and gap>0 and gap<=MAX_GAP_TICKS and work>=previous_work and mean_rpm>=450.0
    if usable:
        power=(work-previous_work)*TICK_RATE/float(gap)
        usable=is_finite(power) and power>=0.0 and power<=MAX_CRANK_POWER_W*1.001
    previous_tick=tick
    previous_work=work
    previous_rpm=rpm
    result=fallback
    if not firing:
        result["source"]="not_firing"
        return result.duplicate()
    if not usable:
        return result.duplicate()
    var torque := power/(mean_rpm*TAU/60.0)
    var demand := clampf(torque/MAX_CRANK_TORQUE_NM,0.0,1.0)
    var wheels: Array=state.get("wheels",[])
    var rear_contact := false
    var rear_spin := 0.0
    if wheels.size()==2 and wheels[1] is Dictionary:
        rear_contact=bool(wheels[1].get("contact",false))
        rear_spin=float(wheels[1].get("spin_rad_s",0.0))
    # Closed-throttle coupled rolling state is only an overrun candidate,
    # not proof of negative crank torque or ECU fuel cut.
    var overrun := throttle<=.02 and int(state.get("gear",0))>0 and clutch>=.9 and rear_contact and is_finite(rear_spin) and rear_spin>1.0 and rpm>2200.0
    if overrun:
        demand=0.0
    result={"demand":demand,"source":"native_positive_shaft_work","shaft_w":power,"overrun_candidate":overrun}
    return result.duplicate()

# SPDX-License-Identifier: GPL-3.0-only
extends RefCounted
# Optional keyboard command shaping, not a rider or tyre force controller.
# Rates are provisional gameplay parameters, expressed per simulated second.
const STEER_RISE := 4.0
const STEER_RETURN := 6.0
const THROTTLE_RISE := 2.0
const THROTTLE_RETURN := 8.0
const PRECISION_THROTTLE := .35
var steer := 0.0
var throttle := 0.0

func reset() -> void:
    steer=0.0
    throttle=0.0

func advance(left: bool,right: bool,gas: bool,precision: bool,ticks: int) -> void:
    assert(ticks>=1 and ticks<=240)
    var dt:=float(ticks)/240.0
    var target:=float(left)-float(right)
    # Use the same linear rate through reversals, avoiding instant sign jumps.
    steer=move_toward(steer,target,(STEER_RETURN if target==0.0 else STEER_RISE)*dt)
    var gas_target: float=(PRECISION_THROTTLE if precision else 1.0) if gas else 0.0
    throttle=move_toward(throttle,gas_target,(THROTTLE_RISE if gas_target>throttle else THROTTLE_RETURN)*dt)

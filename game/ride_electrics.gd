# SPDX-License-Identifier: GPL-3.0-only
extends RefCounted
# Presentation sequencing only; native engine has no PKE/ignition API.
# Both intervals are provisional, not measured Zontes timing.
const HALF_PERIOD := .35
const ACK_DURATION := 4.0*HALF_PERIOD
var elapsed := 0.0
var ack := true
var check_requested := false
var direction := 0 # -1 left, 0 off, +1 right
var hazard := false
var high_beam := false
var signal_phase := 0.0

func restart_preview() -> void:
    elapsed=0.0
    ack=true
    check_requested=false
    direction=0
    hazard=false
    high_beam=false
    signal_phase=0.0

func select_direction(value: int) -> void:
    if ack or hazard:
        return
    direction=0 if direction==value else value
    signal_phase=0.0

func toggle_hazard() -> void:
    if ack:
        return
    hazard=not hazard
    signal_phase=0.0

func advance(delta: float,braking: bool,passing: bool) -> Dictionary:
    # Called once per presentation frame; freeze explicitly on focus loss.
    var step:=clampf(delta,0,.1)
    if ack:
        elapsed+=step
        if elapsed>=ACK_DURATION:
            ack=false
            check_requested=true
            signal_phase=0
    else:
        signal_phase=fposmod(signal_phase+step,2*HALF_PERIOD)
    var phase:=int(elapsed/HALF_PERIOD)%2==0 if ack else signal_phase<HALF_PERIOD
    var left:=phase and (ack or hazard or direction==-1)
    var right:=phase and (ack or hazard or direction==1)
    var out:={"acknowledging":ack,"begin_lcd_check":check_requested,"presentation_dt":step,
        "left":left,"right":right,"position":not ack,
        "headlamp":not ack,"high":not ack and (high_beam or passing),
        "brake":not ack and braking}
    check_requested=false
    return out

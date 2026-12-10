# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
# Standalone deterministic logic checks. Run:
# godot --headless --path game --script res://qualify_zontes_warnings.gd
const Logic = preload("res://zontes_warning_logic.gd")
var failures := 0
func check(condition: bool,label: String) -> void:
    if not condition:
        failures+=1
        push_error(label)

func _initialize() -> void:
    var w=Logic.new()
    var off={"engine_running":false,"battery_v":12.0}
    check(w.advance(true,0.0,true,5.0,off)["abs"],"ABS strict 5 km/h threshold")
    check(not w.advance(true,0.0,true,5.01,off)["abs"],"ABS speed release")
    check(not w.advance(true,0.0,true,0.0,off)["abs"],"ABS stays released at stop")
    check(w.advance(true,0.0,true,0.0,{"abs_fault":true})["abs"],"explicit ABS fault")
    check(w.advance(true,0.0,true,0.0,off)["efi"],"EFI ignition before start")
    check(not w.advance(true,0.0,true,0.0,{"engine_running":true})["efi"],"EFI running without fault")
    check(w.advance(true,0.0,true,0.0,{"engine_running":true,"efi_fault":true})["efi"],"EFI fault")
    check(not w.advance(true,0.0,false,0.0,{})["efi"],"unknown lifecycle is not stopped")
    check(not w.advance(true,0.0,false,0.0,{"engine_running":false,"battery_v":11.9})["low_voltage"],"off threshold strict")
    check(w.advance(true,0.0,false,0.0,{"engine_running":false,"battery_v":11.89})["battery"],"off low voltage on")
    check(w.advance(true,0.5,false,0.0,{"engine_running":false,"battery_v":12.1})["low_voltage"],"off hysteresis equality")
    check(not w.advance(true,0.0,false,0.0,{"engine_running":false,"battery_v":12.1})["battery"],"flash dark phase")
    check(not w.advance(true,0.0,false,0.0,{"engine_running":false,"battery_v":12.11})["low_voltage"],"off hysteresis clear")
    check(w.advance(true,0.0,false,0.0,{"engine_running":true,"battery_v":12.59})["low_voltage"],"running low threshold")
    check(w.advance(true,0.0,false,0.0,{"engine_running":true,"battery_v":12.8})["low_voltage"],"running hysteresis equality")
    check(not w.advance(true,0.0,false,0.0,{"engine_running":true,"battery_v":12.81})["low_voltage"],"running hysteresis clear")
    check(not w.advance(true,60.0,false,0.0,{"battery_v":16.0})["overvoltage"],"strict overvoltage threshold")
    check(not w.advance(true,59.9,false,0.0,{"battery_v":16.1})["overvoltage"],"overvoltage dwell")
    check(w.advance(true,0.2,false,0.0,{"battery_v":16.1})["overvoltage"],"overvoltage dwell completed")
    check(not w.advance(true,0.0,false,0.0,{})["battery"],"missing voltage clears displayed warning")
    check(not w.advance(false,0.0,true,9.0,off)["abs"],"power off")
    check(w.advance(true,0.0,false,0.0,{})["abs"],"new ignition re-arms ABS")
    if failures==0:
        print("Zontes warning logic PASS")
    quit(0 if failures==0 else 1)

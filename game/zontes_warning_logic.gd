# SPDX-License-Identifier: GPL-3.0-only
extends RefCounted
# Italian owner manual, registered operating evidence. Display logic only:
# no brake pressure modulation, starter control or electrical circuit solver.
const ABS_RELEASE_KMH := 5.0
const OVERVOLTAGE_V := 16.0
const OVERVOLTAGE_SECONDS := 60.0
var abs_pending := true
var low_voltage := false
var high_voltage_seconds := 0.0
var low_flash_phase := 0.0

func reset() -> void:
    abs_pending=true
    low_voltage=false
    high_voltage_seconds=0.0
    low_flash_phase=0.0

func advance(powered: bool,dt: float,valid_speed: bool,speed_kmh: float,evidence: Dictionary) -> Dictionary:
    if not powered:
        reset()
        return {"abs":false,"efi":false,"battery":false,"voltage_known":false}
    var step:=maxf(0.0,dt) if is_finite(dt) else 0.0
    # Ground speed is a preview proxy for OEM wheel-speed self-test.
    if valid_speed and is_finite(speed_kmh) and speed_kmh>ABS_RELEASE_KMH:
        abs_pending=false
    var efi_fault: bool=evidence.get("efi_fault",false)==true
    var abs_fault: bool=evidence.get("abs_fault",false)==true
    # Do not infer native engine lifecycle from the Jolt RPM clamp.
    var engine_known:=typeof(evidence.get("engine_running"))==TYPE_BOOL
    var engine_running: bool=evidence.get("engine_running",false)==true
    var efi:=efi_fault or (engine_known and not engine_running)
    var raw_voltage: Variant=evidence.get("battery_v")
    var voltage_known:=false
    var voltage:=0.0
    if typeof(raw_voltage)==TYPE_FLOAT or typeof(raw_voltage)==TYPE_INT:
        voltage=float(raw_voltage)
        voltage_known=is_finite(voltage) and voltage>=0.0
    if voltage_known:
        if voltage>OVERVOLTAGE_V:
            high_voltage_seconds=minf(OVERVOLTAGE_SECONDS,high_voltage_seconds+step)
        else:
            high_voltage_seconds=0.0
    else:
        high_voltage_seconds=0.0
    if voltage_known and engine_known:
        var threshold_on:=12.6 if engine_running else 11.9
        var threshold_off:=12.8 if engine_running else 12.1
        if voltage<threshold_on:
            low_voltage=true
        elif voltage>threshold_off:
            low_voltage=false
        if low_voltage:
            low_flash_phase=fposmod(low_flash_phase+step,1.0)
        else:
            low_flash_phase=0.0
    else:
        low_voltage=false
        low_flash_phase=0.0
    var overvoltage:=voltage_known and high_voltage_seconds>=OVERVOLTAGE_SECONDS
    return {"abs":abs_pending or abs_fault,"efi":efi,
        "battery":overvoltage or (low_voltage and low_flash_phase<.5),
        "voltage_known":voltage_known,"low_voltage":low_voltage,
        "overvoltage":overvoltage}

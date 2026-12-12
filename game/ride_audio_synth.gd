# SPDX-License-Identifier: GPL-3.0-only
extends RefCounted
# Original reduced-order audio candidate. No sampled OEM sound or measured SPL.
const ExhaustFilter = preload("res://exhaust_response.gd")
const SampleBank = preload("res://engine_loop_bank.gd")
const HarmonicProfile = preload("res://harmonic_profile.gd")
const ZontesV3 = preload("res://zontes_v3_exhaust.gd")
var zontes_v3: RefCounted = null
var harmonic_profile: RefCounted = null
var sample_bank: RefCounted = null
const RATE := 24000.0
const MAX_FRAMES := 2048
var exhaust_filter=ExhaustFilter.new()
var rpm := 0.0
var firing := 0.0
var demand := 0.0
var starter := 0.0
var speed := 0.0
var road := 0.0
var fan := 0.0
var cockpit := 0.0
var pulse_phase := 0.0
var crank_phase := 0.0
var starter_phase := 0.0
var fan_phase := 0.0
var pulse_count := 0
var seed := 872341
var air_lp := 0.0
var road_lp := 0.0
var dc_in := 0.0
var dc_out := 0.0
var exhaust_stem := PackedVector2Array()
var engine_stem := PackedVector2Array()
var stem_dc_in := Vector2.ZERO
var stem_dc_out := Vector2.ZERO
var helmet_lp := Vector2.ZERO

## Optional short impulse response at RATE Hz. Default is exact bypass.
## Configure only between sessions; no real Zontes response supplied yet.
func configure_exhaust_response(response: PackedFloat32Array) -> bool:
    return exhaust_filter.configure(response)

func enable_zontes_v3() -> void:
    zontes_v3=ZontesV3.new()
    sample_bank=null
    harmonic_profile=null

func noise() -> float:
    # Deterministic local integer generator; independent of game RNG.
    seed=(1664525*seed+1013904223)&0xffffffff
    return float(seed)/2147483648.0-1.0

func render(frames: int,target: Dictionary,spatial: bool=false) -> PackedVector2Array:
    var buffer:=PackedVector2Array()
    if frames<0 or frames>MAX_FRAMES:
        return buffer
    buffer.resize(frames)
    if spatial:
        exhaust_stem.resize(frames)
        engine_stem.resize(frames)
        exhaust_stem.fill(Vector2.ZERO)
        engine_stem.fill(Vector2.ZERO)
    var trpm:=clampf(float(target.get("rpm",0.0)),0.0,13000.0)
    var tfire:=1.0 if target.get("firing",false) else 0.0
    var tdemand:=clampf(float(target.get("demand",0.0)),0.0,1.0)
    var tstarter:=clampf(float(target.get("starter",0.0)),0.0,1.0)
    var tspeed:=clampf(float(target.get("speed",0.0)),0.0,50.0)
    var troad:=clampf(float(target.get("road",0.0)),0.0,1.0)
    var tfan:=1.0 if target.get("fan",false) else 0.0
    var tcockpit:=1.0 if target.get("cockpit",false) else 0.0
    for value in [trpm,tdemand,tstarter,tspeed,troad]:
        if not is_finite(value):
            buffer.fill(Vector2.ZERO)
            return buffer
    for i in range(frames):
        # Continuous sample-rate smoothing avoids stepped pitch and gain.
        rpm+=(trpm-rpm)*.0014
        firing+=(tfire-firing)*.004
        demand+=(tdemand-demand)*.0014
        starter+=(tstarter-starter)*.003
        speed+=(tspeed-speed)*.001
        road+=(troad-road)*.003
        fan+=(tfan-fan)*.001
        cockpit+=(tcockpit-cockpit)*.001
        # A four-stroke single cylinder fires once per 720 crank degrees.
        pulse_phase+=rpm/(120.0*RATE)
        var wrapped:=pulse_phase>=1.0
        if wrapped:
            pulse_phase-=1.0
            pulse_count+=1
        crank_phase=fposmod(crank_phase+rpm/(60.0*RATE),1.0)
        # Band-limited harmonic approximation, with a bright attack and
        # lower-order exhaust resonance. Coefficients are not measured.
        var combustion:=0.0
        if zontes_v3!=null:
            pass
        elif sample_bank==null and harmonic_profile!=null:
            combustion=float(harmonic_profile.sample(rpm,pulse_phase))
        elif sample_bank==null:
            var p:=TAU*pulse_phase
            for harmonic in range(1,9):
                var k:=float(harmonic)
                combustion+=cos(k*p-.22*k)/(k*(1.0+.12*k))
        var n:=noise()
        var rotational:=clampf(rpm/450.0,0.0,1.0)
        var exhaust:=combustion*.12*firing*rotational*(.42+.58*demand)
        if zontes_v3!=null:
            # Preserve approved V3 throttle character. No synthetic gear tone.
            exhaust=float(zontes_v3.sample(rpm,demand,pulse_phase,wrapped))*firing*rotational*(.38+.62*demand)
        elif sample_bank!=null:
            # The recorded proxy already includes exhaust acoustics; avoid double filtering.
            exhaust=float(sample_bank.sample(rpm,demand,RATE))*firing*rotational
        else:
            exhaust=exhaust_filter.process(exhaust)
        var mechanical:=sin(TAU*crank_phase*2.0)*.021*rotational
        mechanical+=n*.009*rotational
        if zontes_v3!=null:
            mechanical=0.0
        # Electrical starter sound is conditional on actual starter current.
        starter_phase=fposmod(starter_phase+(75.0+rpm*.22)/RATE,1.0)
        var crank_motor:=(sin(TAU*starter_phase)+.28*sin(TAU*starter_phase*3.0)+.16*n)*.046*starter
        if zontes_v3!=null:
            crank_motor=.015*sin(TAU*starter_phase)*starter
        # Wind and rolling noise are independent of crank speed.
        air_lp+=(n-air_lp)*.15
        road_lp+=(noise()-road_lp)*.035
        var wind:=(n-air_lp)*.11*pow(speed/50.0,1.5)
        var tyre:=road_lp*.18*road*clampf(speed/25.0,0.0,1.0)
        fan_phase=fposmod(fan_phase+180.0/RATE,1.0)
        var cooling:=(sin(TAU*fan_phase)*.013+air_lp*.012)*fan
        var engine_mix:=(exhaust+mechanical+crank_motor+cooling)*(1.0-.17*cockpit)
        var raw:=engine_mix+wind*(.65+.35*cockpit)+tyre
        if spatial:
            # A single synthesis clock supplies all three streams. Each
            # component is emitted once. The helmet filter is provisional.
            var stems:=Vector2(exhaust,mechanical+crank_motor+cooling)
            helmet_lp+=(stems-helmet_lp)*.28
            stems=stems.lerp(helmet_lp,.75*cockpit)*(1.0-.17*cockpit)*.6
            var filtered:=stems-stem_dc_in+.995*stem_dc_out
            stem_dc_in=stems
            stem_dc_out=filtered
            var e:=filtered.x/(1.0+absf(filtered.x))
            var m:=filtered.y/(1.0+absf(filtered.y))
            exhaust_stem[i]=Vector2(e,e)
            engine_stem[i]=Vector2(m,m)
            raw=(wind*(.65+.35*cockpit)+tyre)*.6
        # DC blocker and conservative soft limiting, no deliberate clipping.
        var ac:=raw-dc_in+.995*dc_out
        dc_in=raw
        dc_out=ac
        var sample:=ac/(1.0+absf(ac))
        buffer[i]=Vector2(sample,sample)
    return buffer

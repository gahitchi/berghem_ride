# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
const Synth=preload("res://ride_audio_synth.gd")
const V3=preload("res://zontes_v3_exhaust.gd")
const Ride=preload("res://ride_audio.gd")

func _initialize() -> void:
    call_deferred("_run")

func require(ok: bool,label: String) -> bool:
    if not ok:
        push_error(label)
        quit(1)
        return false
    return true

func energy(x: PackedVector2Array) -> float:
    var e:=0.0
    for s in x:
        if not s.is_finite() or absf(s.x)>=1.0 or absf(s.y)>=1.0:
            return -1.0
        e+=s.x*s.x
    return e

func _run() -> void:
    V3.prepare()
    if not require(V3.rpm_grid.size()==33 and V3.tables.size()==84480,"lookup shape"):return
    var worst:=0.0
    for rpm in [1000.0,1638.0,2345.0,3987.0,6123.0,6391.0,7269.0,8101.0,8500.0,8789.0,9430.0,10333.0,12567.0,13000.0]:
        for load in [.03,.18,.41,.62,.95]:
            var weights:=V3.coefficients(rpm,load)
            var err:=0.0
            var power:=0.0
            for i in range(128):
                var phase:=(float(i)+.37)/128.0
                var exact:=0.0
                for k in range(V3.ORDERS):
                    exact+=weights[k]*cos((TAU*phase-.22)*float(k+1))
                var actual:=V3.periodic(rpm,load,phase)
                err+=(actual-exact)*(actual-exact)
                power+=exact*exact
            worst=maxf(worst,sqrt(err/power))
    if not require(worst<.025,"periodic table accuracy"):return
    var a=Synth.new()
    var b=Synth.new()
    a.enable_zontes_v3()
    b.enable_zontes_v3()
    var t: Dictionary={"rpm":8500.0,"firing":true,"demand":.18}
    var whole: PackedVector2Array=a.render(2000,t)
    var pieces: PackedVector2Array=b.render(777,t)
    pieces.append_array(b.render(1223,t))
    if not require(whole==pieces and a.pulse_count==b.pulse_count,"block continuity and deterministic noise"):return
    if not require(energy(whole)>0.0,"audible output"):return
    var quiet=Synth.new()
    quiet.enable_zontes_v3()
    if not require(energy(quiet.render(1000,{"rpm":5000.0,"firing":false}))==0.0,"no unfired mechanical whine"):return
    var separated=Synth.new()
    separated.enable_zontes_v3()
    separated.render(2000,t,true)
    if not require(energy(separated.exhaust_stem)>0.0 and energy(separated.engine_stem)==0.0,"exhaust isolated from gear tone"):return
    var baseline=Synth.new()
    baseline.render(2000,t)
    if not require(baseline.pulse_count==a.pulse_count,"unchanged native RPM cadence"):return
    OS.set_environment("BR_AUDIO_ZONTES_V3","1")
    OS.set_environment("BR_AUDIO_LOOP_BANK","/invalid-proxy-ignored")
    var ride=Ride.new()
    root.add_child(ride)
    if not require(ride.use_zontes_v3 and ride.synth.zontes_v3!=null and ride.sample_bank==null and ride.buffer_seconds==.13,"runtime selection"):return
    ride.reset_audio()
    if not require(ride.synth.zontes_v3!=null and ride.audio_stats()["zontes_v3"],"reset preserves candidate"):return
    ride.queue_free()
    print(JSON.stringify({"scope":"c05_zontes_v3_runtime_contract","passed":true,"owner_accepted_offline":true,"runtime_listening_accepted":false,"worst_test_periodic_relative_rms_error":worst,"table_build_ms":float(V3.prepare_us)/1000.0,"table_bytes":V3.tables.size()*4,"device_verified":false}))
    quit(0)

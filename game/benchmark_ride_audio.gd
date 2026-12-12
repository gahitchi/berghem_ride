# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
# Diagnostic only: offline synthesis cost and same-input WAV comparison.
# Spatial previews are mono stem sums, NOT actual Godot listener output.
const Synth=preload("res://ride_audio_synth.gd")
const BLOCK := 400
const BLOCKS := 720
const RATE := 24000
var extended := false
var v3_audition := false
var v3_throttle := false
const V3_EVENTS := [[0,0,0],[.15,0,0],[.7,300,0],[1,1550,.08],[10,1550,.08],[11,4800,.55],[12.5,1550,.05],[14,7800,.85],[15.5,1550,.05],[17,9200,1],[19,1550,.08],[20,2000,.4],[23.5,9200,1],[23.65,6200,.05],[23.9,6200,1],[27,9200,1],[27.15,7000,.05],[27.4,7000,1],[31,9200,1],[31.15,7650,.05],[31.4,7650,1],[35,9000,.92],[37.5,9000,.92],[38,9000,.18],[41,9000,.18],[41.5,9000,.95],[44.5,9000,.95],[45,8800,.7],[45.2,8750,0],[48,6200,0],[48.2,8000,.1],[50.5,5400,0],[50.7,7300,.1],[53,3500,0],[55,1550,.08],[60,1550,.08]]
const V3_THROTTLE := [[0,8500,.95],[3.5,8500,.95],[4,8500,.18],[7.5,8500,.18],[8,8500,.95],[11.5,8500,.95],[12,8500,.95]]
const EXTENDED_BLOCKS := 3600
# time, RPM, throttle, road speed m/s. Scripted inputs, not physics results.
const EVENTS := [
    [0.0,0.0,0.0,0.0],[.15,0.0,0.0,0.0],[.7,300.0,0.0,0.0],[1.0,1550.0,.08,0.0],
    [10.0,1550.0,.08,0.0],[11.0,4800.0,.55,0.0],[12.5,1550.0,.05,0.0],
    [14.0,7800.0,.85,0.0],[15.5,1550.0,.05,0.0],[17.0,9200.0,1.0,0.0],[19.0,1550.0,.08,0.0],
    [20.0,2000.0,.4,0.0],[23.5,9200.0,1.0,10.0],[23.65,6200.0,.05,10.0],[23.9,6200.0,1.0,10.0],
    [27.0,9200.0,1.0,15.0],[27.15,7000.0,.05,15.0],[27.4,7000.0,1.0,15.0],
    [31.0,9200.0,1.0,20.0],[31.15,7650.0,.05,20.0],[31.4,7650.0,1.0,20.0],
    [35.0,9000.0,.85,25.0],[40.0,9000.0,.8,25.0],[45.0,8800.0,.7,24.0],
    [45.2,8750.0,0.0,24.0],[48.0,6200.0,0.0,17.0],[48.2,8000.0,.1,17.0],
    [50.5,5400.0,0.0,11.0],[50.7,7300.0,.1,11.0],[53.0,3500.0,0.0,5.0],
    [55.0,1550.0,.08,0.0],[60.0,1550.0,.08,0.0]
]

func extended_target(t: float) -> Dictionary:
    var i:=1
    while i<EVENTS.size()-1 and t>float(EVENTS[i][0]):
        i+=1
    var a: Array=EVENTS[i-1]
    var b: Array=EVENTS[i]
    var u:=clampf((t-float(a[0]))/(float(b[0])-float(a[0])),0.0,1.0)
    return {"rpm":lerpf(float(a[1]),float(b[1]),u),"demand":lerpf(float(a[2]),float(b[2]),u),"speed":lerpf(float(a[3]),float(b[3]),u),"firing":t>=.7,"starter":1.0 if t>=.15 and t<.85 else 0.0,"road":1.0,"cockpit":false,"fan":false}

func v3_target(t: float) -> Dictionary:
    var events:=V3_THROTTLE if v3_throttle else V3_EVENTS
    var i:=1
    while i<events.size()-1 and t>float(events[i][0]):
        i+=1
    var a: Array=events[i-1]
    var b: Array=events[i]
    var u:=clampf((t-float(a[0]))/(float(b[0])-float(a[0])),0.0,1.0)
    return {"rpm":lerpf(float(a[1]),float(b[1]),u),"demand":lerpf(float(a[2]),float(b[2]),u),"firing":v3_throttle or t>=.7,"starter":1.0 if not v3_throttle and t>=.15 and t<.85 else 0.0,"speed":0.0,"road":0.0,"cockpit":false,"fan":false}

func _initialize() -> void:
    call_deferred("_run")

func target_at(t: float) -> Dictionary:
    var r := 1550.0
    var d := .12
    var speed := 0.0
    if t>=2.0 and t<5.0:
        r=lerpf(1550.0,9500.0,(t-2.0)/3.0)
        d=.8
        speed=lerpf(0.0,23.0,(t-2.0)/3.0)
    elif t>=5.0 and t<8.0:
        r=lerpf(9500.0,3500.0,(t-5.0)/3.0)
        d=.0
        speed=lerpf(23.0,11.0,(t-5.0)/3.0)
    elif t>=8.0 and t<10.0:
        r=lerpf(3500.0,6500.0,(t-8.0)/2.0)
        d=.45
        speed=lerpf(11.0,20.0,(t-8.0)/2.0)
    elif t>=10.0:
        r=lerpf(6500.0,0.0,minf(1.0,(t-10.0)/1.5))
        d=0.0
        speed=lerpf(20.0,0.0,minf(1.0,(t-10.0)/2.0))
    return {"rpm":r,"demand":d,"speed":speed,"road":1.0,"firing":t<10.0,"cockpit":t>=8.0,"fan":false}

func fail(message: String) -> void:
    push_error(message)
    quit(1)

func save_pcm(path: String, data: PackedByteArray) -> bool:
    var wav:=AudioStreamWAV.new()
    wav.format=AudioStreamWAV.FORMAT_16_BITS
    wav.mix_rate=RATE
    wav.stereo=false
    wav.data=data
    return wav.save_to_wav(path)==OK

func run_mode(mode: String, directory: String, bank_path: String) -> Dictionary:
    var synth=Synth.new()
    if mode=="zontes-v3":
        synth.enable_zontes_v3()
    var recorded:=mode.begins_with("recorded")
    var spatial:=mode.ends_with("spatial")
    if recorded:
        var bank=Synth.SampleBank.new()
        if not bank.load_bank(bank_path):
            return {}
        synth.sample_bank=bank
    var pcm:=PackedByteArray()
    var blocks:=EXTENDED_BLOCKS if extended else BLOCKS
    pcm.resize(BLOCK*blocks*2)
    var times: Array[float]=[]
    var peak:=0.0
    var sum_sq:=0.0
    var render_us:=0
    var max_step:=0.0
    var last:=0.0
    for block in range(blocks):
        var t:=float(block)/60.0
        var target:=v3_target(t) if v3_audition else (extended_target(t) if extended else target_at(t))
        var start:=Time.get_ticks_usec()
        var audio: PackedVector2Array=synth.render(BLOCK,target,spatial)
        var elapsed:=Time.get_ticks_usec()-start
        times.append(float(elapsed)/1000.0)
        render_us+=elapsed
        if audio.size()!=BLOCK:
            return {}
        if spatial and (synth.exhaust_stem.size()!=BLOCK or synth.engine_stem.size()!=BLOCK):
            return {}
        for i in range(BLOCK):
            var x:=audio[i].x
            if spatial:
                x+=synth.exhaust_stem[i].x+synth.engine_stem[i].x
            if not is_finite(x) or absf(x)>=1.0:
                return {}
            peak=maxf(peak,absf(x))
            sum_sq+=x*x
            max_step=maxf(max_step,absf(x-last))
            last=x
            pcm.encode_s16((block*BLOCK+i)*2,roundi(x*32767.0))
    if sum_sq<=0.0:
        return {}
    if not save_pcm(directory.path_join(mode+".wav"),pcm):
        return {}
    times.sort()
    var seconds:=float(BLOCK*blocks)/RATE
    var render_seconds:=float(render_us)/1000000.0
    return {"mode":mode,"frames":BLOCK*blocks,"audio_seconds":seconds,"synthesis_seconds":render_seconds,"realtime_factor":render_seconds/seconds,"p95_block_ms":times[ceili(.95*times.size())-1],"max_block_ms":times[-1],"peak":peak,"rms":sqrt(sum_sq/float(BLOCK*blocks)),"max_adjacent_sample_step":max_step,"pulse_count":synth.pulse_count,"spatial_preview_is_stem_sum":spatial}

func _run() -> void:
    var args:=OS.get_cmdline_user_args()
    if args.size()==3 and args[2]=="--extended-procedural":
        extended=true
    elif args.size()==3 and args[2] in ["--v3-audition","--v3-throttle"]:
        v3_audition=true
        v3_throttle=args[2]=="--v3-throttle"
        extended=not v3_throttle
    elif args.size()!=2:
        fail("bank and output directories required; optional --extended-procedural, --v3-audition, --v3-throttle")
        return
    if DirAccess.make_dir_recursive_absolute(args[1])!=OK:
        fail("output directory")
        return
    var results: Array[Dictionary]=[]
    var modes:=["procedural","procedural-spatial"] if extended else ["procedural","recorded","procedural-spatial","recorded-spatial"]
    if v3_audition:
        modes=["zontes-v3"]
    for mode in modes:
        var row:=run_mode(mode,args[1],args[0])
        if row.is_empty():
            fail("offline audio benchmark failed: "+mode)
            return
        results.append(row)
    for row in results:
        if row["pulse_count"]!=results[0]["pulse_count"]:
            fail("different crank clocks")
            return
    var receipt: Dictionary={"scope":"c05_audio_benchmark","passed":true,"sample_rate":RATE,"block_frames":BLOCK,"block_budget_ms":1000.0*BLOCK/RATE,"scenario":"V3 exhaust-only scripted owner audition; not native trace" if v3_audition else ("60-second startup, blips, shifts, sustained RPM, overrun and idle; not native trace" if extended else "synthetic scripted RPM and throttle; not native trace"),"acoustically_calibrated":false,"device_verified":false,"results":results}
    var file:=FileAccess.open(args[1].path_join("benchmark.json"),FileAccess.WRITE)
    if file==null:
        fail("receipt write")
        return
    file.store_string(JSON.stringify(receipt,"  ")+"\n")
    file.close()
    print(JSON.stringify(receipt))
    quit(0)

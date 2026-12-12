# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
# Diagnostic only: offline synthesis cost and same-input WAV comparison.
# Spatial previews are mono stem sums, NOT actual Godot listener output.
const Synth=preload("res://ride_audio_synth.gd")
const BLOCK := 400
const BLOCKS := 720
const RATE := 24000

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
    var recorded:=mode.begins_with("recorded")
    var spatial:=mode.ends_with("spatial")
    if recorded:
        var bank=Synth.SampleBank.new()
        if not bank.load_bank(bank_path):
            return {}
        synth.sample_bank=bank
    var pcm:=PackedByteArray()
    pcm.resize(BLOCK*BLOCKS*2)
    var times: Array[float]=[]
    var peak:=0.0
    var sum_sq:=0.0
    var render_us:=0
    var max_step:=0.0
    var last:=0.0
    for block in range(BLOCKS):
        var target:=target_at(float(block)/60.0)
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
    var seconds:=float(BLOCK*BLOCKS)/RATE
    var render_seconds:=float(render_us)/1000000.0
    return {"mode":mode,"frames":BLOCK*BLOCKS,"audio_seconds":seconds,"synthesis_seconds":render_seconds,"realtime_factor":render_seconds/seconds,"p95_block_ms":times[ceili(.95*times.size())-1],"max_block_ms":times[-1],"peak":peak,"rms":sqrt(sum_sq/float(BLOCK*BLOCKS)),"max_adjacent_sample_step":max_step,"pulse_count":synth.pulse_count,"spatial_preview_is_stem_sum":spatial}

func _run() -> void:
    var args:=OS.get_cmdline_user_args()
    if args.size()!=2:
        fail("bank and output directories required")
        return
    if DirAccess.make_dir_recursive_absolute(args[1])!=OK:
        fail("output directory")
        return
    var results: Array[Dictionary]=[]
    for mode in ["procedural","recorded","procedural-spatial","recorded-spatial"]:
        var row:=run_mode(mode,args[1],args[0])
        if row.is_empty():
            fail("offline audio benchmark failed: "+mode)
            return
        results.append(row)
    for row in results:
        if row["pulse_count"]!=results[0]["pulse_count"]:
            fail("different crank clocks")
            return
    var receipt: Dictionary={"scope":"c05_audio_benchmark","passed":true,"sample_rate":RATE,"block_frames":BLOCK,"block_budget_ms":1000.0*BLOCK/RATE,"scenario":"synthetic scripted RPM and throttle; not native trace","acoustically_calibrated":false,"device_verified":false,"results":results}
    var file:=FileAccess.open(args[1].path_join("benchmark.json"),FileAccess.WRITE)
    if file==null:
        fail("receipt write")
        return
    file.store_string(JSON.stringify(receipt,"  ")+"\n")
    file.close()
    print(JSON.stringify(receipt))
    quit(0)

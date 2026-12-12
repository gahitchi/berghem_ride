# SPDX-License-Identifier: GPL-3.0-only
extends Node
const Synth = preload("res://ride_audio_synth.gd")
const LoadObserver = preload("res://acoustic_load.gd")
const Spatial = preload("res://ride_audio_spatial.gd")
var spatial: Node3D = null
var underrun_total := 0
var load_observer=LoadObserver.new()
var synth=Synth.new()
var sample_bank: RefCounted = null
var harmonic_profile: RefCounted = null
var use_zontes_v3:=false
var player: AudioStreamPlayer
var playback: AudioStreamGeneratorPlayback
var muted:=false
var active:=false
var buffer_failures:=0
var submitted_frames:=0
var buffer_seconds:=.065
var capacity_frames:=0

func _ready() -> void:
    player=AudioStreamPlayer.new()
    var stream:=AudioStreamGenerator.new()
    stream.mix_rate=Synth.RATE
    # Keep the original buffer for ordinary procedural playback. Experimental
    # modes need more headroom for block-based mixers (especially Dummy).
    use_zontes_v3=OS.get_environment("BR_AUDIO_ZONTES_V3")=="1"
    var experimental:=use_zontes_v3 or OS.get_environment("BR_AUDIO_SPATIAL")=="1" or not OS.get_environment("BR_AUDIO_LOOP_BANK").is_empty() or not OS.get_environment("BR_AUDIO_HARMONIC_PROFILE").is_empty()
    buffer_seconds=.13 if experimental else .065
    var requested:=OS.get_environment("BR_AUDIO_BUFFER_SECONDS")
    if requested.is_valid_float():
        var seconds:=requested.to_float()
        if is_finite(seconds) and seconds>=.03 and seconds<=.25:
            buffer_seconds=seconds
    stream.buffer_length=buffer_seconds
    player.stream=stream
    # Conservative default level; this is not calibrated loudness.
    player.volume_db=-8.0
    add_child(player)
    if OS.get_environment("BR_AUDIO_SPATIAL")=="1":
        spatial=Spatial.new()
        add_child(spatial)
        spatial.configure(Synth.RATE,buffer_seconds)
    if use_zontes_v3:
        synth.enable_zontes_v3()
        print("C05 owner-approved provisional Zontes V3 enabled; transmission tone disabled")
        return
    var directory := OS.get_environment("BR_AUDIO_LOOP_BANK")
    if not directory.is_empty():
        var candidate=Synth.SampleBank.new()
        if candidate.load_bank(directory):
            sample_bank=candidate
            synth.sample_bank=sample_bank
            print("C05 experimental recording proxy enabled")
        else:
            push_warning("C05 invalid loop bank; procedural fallback retained")
    var profile_path:=OS.get_environment("BR_AUDIO_HARMONIC_PROFILE")
    if sample_bank==null and not profile_path.is_empty():
        var candidate=Synth.HarmonicProfile.new()
        if candidate.load_profile(profile_path):
            harmonic_profile=candidate
            synth.harmonic_profile=harmonic_profile
            print("C05 experimental independent harmonic profile enabled")
        else:
            push_warning("C05 invalid harmonic profile; procedural fallback retained")

func suspend() -> void:
    load_observer.clear()
    if playback!=null:
        underrun_total+=playback.get_skips()
    if spatial!=null:
        underrun_total+=spatial.underruns()
        spatial.stop()
    if player!=null and player.playing:
        player.stop()
    playback=null
    active=false

func reset_audio() -> void:
    suspend()
    synth=Synth.new()
    if use_zontes_v3:
        synth.enable_zontes_v3()
    synth.harmonic_profile=harmonic_profile
    if sample_bank!=null:
        sample_bank.clear()
        synth.sample_bank=sample_bank
    buffer_failures=0
    underrun_total=0
    submitted_frames=0

func toggle_mute() -> bool:
    muted=not muted
    if muted:
        suspend()
    return muted

func present(state: Dictionary,enabled: bool,cockpit: bool) -> void:
    if not enabled or muted or player==null or not state.get("valid",false):
        suspend()
        return
    var acoustic: Dictionary=state.get("audio_candidate",{})
    var electrical: Dictionary=state.get("electrical_candidate",{})
    if acoustic.is_empty() or electrical.is_empty():
        suspend()
        return
    var velocity: Vector3=state["velocity"]
    var wheels: Array=state.get("wheels",[])
    var contact:=0.0
    for wheel in wheels:
        if wheel.get("contact",false):
            contact+=.5
    var target: Dictionary={
        "rpm":float(state["rpm"]),
        "firing":electrical.get("engine_running",false),
        "demand":float(acoustic.get("throttle_request",0.0)),
        "starter":clampf(float(electrical.get("starter_a",0.0))/60.0,0.0,1.0) if electrical.get("starter_active",false) else 0.0,
        "speed":velocity.length(),
        "road":clampf(contact,0.0,1.0),
        "fan":state.get("thermal_candidate",{}).get("fan",false),
        "cockpit":cockpit
    }
    # Preserve the existing procedural audio path; only the experimental
    # bank uses the read-only work-based load estimate.
    if sample_bank!=null:
        var load: Dictionary=load_observer.observe(state)
        target["demand"]=load["demand"]
    if spatial!=null and not spatial.update_pose(state):
        suspend()
        return
    if not active:
        player.play()
        playback=player.get_stream_playback() as AudioStreamGeneratorPlayback
        if playback==null:
            suspend()
            return
        if spatial!=null and not spatial.start():
            buffer_failures+=1
            suspend()
            return
        capacity_frames=playback.get_frames_available()
        active=true
    var count:=mini(playback.get_frames_available(),Synth.MAX_FRAMES)
    if spatial!=null:
        count=mini(count,int(spatial.available()))
    if count>0:
        var block: PackedVector2Array=synth.render(count,target,spatial!=null)
        if not playback.push_buffer(block):
            buffer_failures+=1
            suspend()
            return
        if spatial!=null and not spatial.push(synth.exhaust_stem,synth.engine_stem):
            buffer_failures+=1
            suspend()
            return
        submitted_frames+=count

func audio_stats() -> Dictionary:
    var skips:=underrun_total
    if playback!=null:
        skips+=playback.get_skips()
    if spatial!=null:
        skips+=spatial.underruns()
    return {"buffer_seconds":buffer_seconds,"capacity_frames":capacity_frames,"submitted_frames":submitted_frames,"buffer_failures":buffer_failures,"underrun_events":skips,"spatial":spatial!=null,"zontes_v3":use_zontes_v3}

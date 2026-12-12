# SPDX-License-Identifier: GPL-3.0-only
extends Node
const Synth = preload("res://ride_audio_synth.gd")
const LoadObserver = preload("res://acoustic_load.gd")
var load_observer=LoadObserver.new()
var synth=Synth.new()
var sample_bank: RefCounted = null
var player: AudioStreamPlayer
var playback: AudioStreamGeneratorPlayback
var muted:=false
var active:=false
var buffer_failures:=0

func _ready() -> void:
    player=AudioStreamPlayer.new()
    var stream:=AudioStreamGenerator.new()
    stream.mix_rate=Synth.RATE
    stream.buffer_length=.065
    player.stream=stream
    # Conservative default level; this is not calibrated loudness.
    player.volume_db=-8.0
    add_child(player)
    var directory := OS.get_environment("BR_AUDIO_LOOP_BANK")
    if not directory.is_empty():
        var candidate=Synth.SampleBank.new()
        if candidate.load_bank(directory):
            sample_bank=candidate
            synth.sample_bank=sample_bank
            print("C05 experimental recording proxy enabled")
        else:
            push_warning("C05 invalid loop bank; procedural fallback retained")

func suspend() -> void:
    load_observer.clear()
    if player!=null and player.playing:
        player.stop()
    playback=null
    active=false

func reset_audio() -> void:
    suspend()
    synth=Synth.new()
    if sample_bank!=null:
        sample_bank.clear()
        synth.sample_bank=sample_bank
    buffer_failures=0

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
    if not active:
        player.play()
        playback=player.get_stream_playback() as AudioStreamGeneratorPlayback
        if playback==null:
            suspend()
            return
        active=true
    var count:=mini(playback.get_frames_available(),Synth.MAX_FRAMES)
    if count>0:
        if not playback.push_buffer(synth.render(count,target)):
            buffer_failures+=1

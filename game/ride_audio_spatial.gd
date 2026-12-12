# SPDX-License-Identifier: GPL-3.0-only
extends Node3D
# Provisional emitter anchors in native chassis axes (+Z forward, +X left).
# These are NOT measured stock exhaust/engine coordinates.
const EXHAUST_LOCAL := Vector3(-.25,-.16,-.50)
const ENGINE_LOCAL := Vector3(0,-.12,.12)
var emitters: Array[AudioStreamPlayer3D]=[]
var streams: Array[AudioStreamGeneratorPlayback]=[]

func configure(rate: float,seconds: float) -> void:
    for label in ["Exhaust","Engine"]:
        var emitter:=AudioStreamPlayer3D.new()
        emitter.name=label
        var stream:=AudioStreamGenerator.new()
        stream.mix_rate=rate
        stream.buffer_length=seconds
        emitter.stream=stream
        emitter.volume_db=-12.0
        emitter.unit_size=2.0
        emitter.max_db=0.0
        emitter.max_distance=50.0
        emitter.doppler_tracking=AudioStreamPlayer3D.DOPPLER_TRACKING_DISABLED
        # The current Camera3D supplies Godot's normal listening viewpoint.
        add_child(emitter)
        emitters.append(emitter)

func update_pose(state: Dictionary) -> bool:
    var chassis: Dictionary=state.get("chassis",{})
    var p: Variant=chassis.get("position")
    var q: Variant=chassis.get("rotation")
    if not p is Vector3 or not q is Quaternion:
        return false
    var pos: Vector3=p
    var rot: Quaternion=q
    if not pos.is_finite() or not rot.is_finite() or absf(rot.length_squared()-1.0)>.01:
        return false
    global_transform=Transform3D(Basis(rot.normalized()),pos)
    emitters[0].position=EXHAUST_LOCAL
    emitters[1].position=ENGINE_LOCAL
    return true

func start() -> bool:
    stop()
    for emitter in emitters:
        emitter.play()
        var stream:=emitter.get_stream_playback() as AudioStreamGeneratorPlayback
        if stream==null:
            stop()
            return false
        streams.append(stream)
    return streams.size()==2

func stop() -> void:
    for emitter in emitters:
        emitter.stop()
    streams.clear()

func available() -> int:
    if streams.size()!=2:
        return 0
    return mini(streams[0].get_frames_available(),streams[1].get_frames_available())

func push(exhaust: PackedVector2Array,mechanical: PackedVector2Array) -> bool:
    if streams.size()!=2 or exhaust.size()!=mechanical.size() or exhaust.size()>available():
        return false
    return streams[0].push_buffer(exhaust) and streams[1].push_buffer(mechanical)

func underruns() -> int:
    var count:=0
    for stream in streams:
        count+=stream.get_skips()
    return count

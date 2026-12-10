# SPDX-License-Identifier: GPL-3.0-only
extends RefCounted
# Bounded wall-clock observations, not GPU timestamps or thermal certification.
const CAPACITY := 240
var frame_ms := PackedFloat64Array()
var step_ms := PackedFloat64Array()
var snapshot_ms := PackedFloat64Array()
var frame_cursor := 0
var batch_cursor := 0
var last_frame_usec := 0
var accepted_ticks := 0
var accepted_batches := 0

func reset() -> void:
    frame_ms.clear()
    step_ms.clear()
    snapshot_ms.clear()
    frame_cursor = 0
    batch_cursor = 0
    last_frame_usec = 0
    accepted_ticks = 0
    accepted_batches = 0

func suspend_frames() -> void:
    last_frame_usec = 0

func frame() -> void:
    var now := Time.get_ticks_usec()
    if last_frame_usec != 0:
        var ms := (now-last_frame_usec)/1000.0
        if frame_ms.size()<CAPACITY:
            frame_ms.append(ms)
        else:
            frame_ms[frame_cursor] = ms
            frame_cursor = (frame_cursor+1)%CAPACITY
    last_frame_usec = now

func batch(step_usec: int, snapshot_usec: int, ticks: int) -> void:
    if step_ms.size()<CAPACITY:
        step_ms.append(step_usec/1000.0)
        snapshot_ms.append(snapshot_usec/1000.0)
    else:
        step_ms[batch_cursor] = step_usec/1000.0
        snapshot_ms[batch_cursor] = snapshot_usec/1000.0
        batch_cursor = (batch_cursor+1)%CAPACITY
    accepted_ticks += ticks
    accepted_batches += 1

func stats(samples: PackedFloat64Array) -> Dictionary:
    if samples.is_empty():
        return {"count":0,"p50_ms":0.0,"p95_ms":0.0,"max_ms":0.0}
    var ordered := samples.duplicate()
    ordered.sort()
    var n := ordered.size()
    return {"count":n,"p50_ms":ordered[ceili(n*0.50)-1],
        "p95_ms":ordered[ceili(n*0.95)-1],"max_ms":ordered[n-1]}

func report(scope: String) -> Dictionary:
    return {"schema":1,"scope":scope,"platform":OS.get_name(),
        "frame":stats(frame_ms),"native_batch":stats(step_ms),"snapshot":stats(snapshot_ms),
        "accepted_ticks":accepted_ticks,"accepted_batches":accepted_batches,
        "godot_static_memory_bytes":int(Performance.get_monitor(Performance.MEMORY_STATIC)),
        "draw_calls":int(Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME)),
        "rendered_primitives":int(Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME)),
        "device_qualified":false}

func save(scope: String, path: String) -> bool:
    var file := FileAccess.open(path,FileAccess.WRITE)
    if file == null:
        return false
    file.store_string(JSON.stringify(report(scope),"  ")+"\n")
    file.close()
    return true

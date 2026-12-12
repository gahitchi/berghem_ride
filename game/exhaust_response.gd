# SPDX-License-Identifier: MIT
# Adapted from Engine Simulator, Copyright 2022 AngeTheGreat (Ange Yaghi).
# Upstream src/convolution_filter.cpp, commit 85f7c3b959a908ed5232ede4f1a4ac7eafe6b630.
# Full MIT notice: third_party/engine-sim/LICENSE (repository root).
extends RefCounted

const MAX_TAPS := 128
var _response := PackedFloat32Array([1.0])
var _history := PackedFloat32Array([0.0])
var _offset := 0

# Bounded short FIR; longer measured responses need an efficient block backend.
# Invalid responses leave the previous filter and history intact.
func configure(response: PackedFloat32Array) -> bool:
    if response.is_empty() or response.size()>MAX_TAPS:
        return false
    var magnitude := 0.0
    for tap in response:
        if not is_finite(tap):
            return false
        magnitude+=absf(tap)
    if magnitude>4.0 or magnitude==0.0:
        return false
    _response=response.duplicate()
    _history.resize(_response.size())
    clear()
    return true

func clear() -> void:
    _history.fill(0.0)
    _offset=0

func process(sample: float) -> float:
    # Preserve the old output exactly for the default bypass response.
    if _response.size()==1:
        return sample*_response[0]
    _history[_offset]=sample
    var result := 0.0
    var count := _response.size()
    for i in range(count-_offset):
        result+=_response[i]*_history[i+_offset]
    for i in range(count-_offset,count):
        result+=_response[i]*_history[i-(count-_offset)]
    _offset=(_offset-1+count)%count
    return result

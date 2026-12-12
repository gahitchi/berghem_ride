# SPDX-License-Identifier: MIT
# RPM blending adapted from OpenMCM2 contributors (2026), sound.rs, blend(),
# commit 2b9cae57bf07f68810819c2a43b0b676dbec7524.
# Full MIT notice: third_party/openmcm2/LICENSE-MIT.
extends RefCounted

const ANCHORS := [1500,2500,3500,4500,6000,7500,9000,10500]
const RATE := 32000
const MAX_BYTES := 160000
var banks: Array[Dictionary] = []
var cycle_clock := 0.0

func clear() -> void:
    cycle_clock=0.0

# Only the canonical mono PCM16 WAV emitted by the offline generator.
func read_loop(path: String, row: Dictionary) -> PackedFloat32Array:
    var empty := PackedFloat32Array()
    var file := FileAccess.open(path,FileAccess.READ)
    if file==null or file.get_length()<44 or file.get_length()>MAX_BYTES:
        return empty
    var raw := file.get_buffer(file.get_length())
    if FileAccess.get_sha256(path)!=str(row.get("sha256","")):
        return empty
    if raw.slice(0,4).get_string_from_ascii()!="RIFF" or raw.slice(8,16).get_string_from_ascii()!="WAVEfmt " or raw.slice(36,40).get_string_from_ascii()!="data":
        return empty
    if raw.decode_u32(4)!=raw.size()-8 or raw.decode_u32(16)!=16 or raw.decode_u16(20)!=1 or raw.decode_u16(22)!=1 or raw.decode_u32(24)!=RATE or raw.decode_u32(28)!=RATE*2 or raw.decode_u16(32)!=2 or raw.decode_u16(34)!=16:
        return empty
    var n := int(row.get("frames",0))
    if n<60000 or n>68000 or raw.size()!=44+2*n or raw.decode_u32(40)!=2*n:
        return empty
    var samples := PackedFloat32Array()
    samples.resize(n)
    for i in range(n):
        samples[i]=float(raw.decode_s16(44+2*i))/32768.0
    return samples

func load_bank(directory: String) -> bool:
    var file := FileAccess.open(directory.path_join("bank.json"),FileAccess.READ)
    if file==null or file.get_length()>65536:
        return false
    var parsed: Variant=JSON.parse_string(file.get_as_text())
    if not parsed is Dictionary:
        return false
    var manifest: Dictionary=parsed
    if manifest.get("scope")!="c05_loop_bank_candidate" or manifest.get("production_admitted")!=false or manifest.get("four_stroke")!=true:
        return false
    var rows: Variant=manifest.get("loops")
    if not rows is Array or rows.size()!=16:
        return false
    var candidate: Array[Dictionary]=[{},{}]
    for item in rows:
        if not item is Dictionary:
            return false
        var row: Dictionary=item
        var rpm := int(row.get("rpm",0))
        var load_name := str(row.get("load",""))
        if not rpm in ANCHORS or not load_name in ["pull_proxy","overrun_proxy"]:
            return false
        var layer := 0 if load_name=="pull_proxy" else 1
        var name := "%s-%d.wav" % [load_name,rpm]
        if candidate[layer].has(rpm) or row.get("file")!=name or row.get("sample_rate")!=RATE:
            return false
        var samples := read_loop(directory.path_join(name),row)
        var cycles := roundi(float(rpm)/60.0)
        if samples.is_empty() or absf(float(cycles*RATE)*120.0/float(samples.size())-float(rpm))>1.0:
            return false
        candidate[layer][rpm]={"samples":samples,"cycles":cycles}
    if candidate[0].size()!=8 or candidate[1].size()!=8:
        return false
    banks=candidate
    clear()
    return true

# Upstream's logarithmic RPM interpolation with a central 40% equal-power
# crossfade. Endpoints select one recording, not an extrapolated gain.
static func weights(rpm: float) -> Vector4:
    if rpm<=float(ANCHORS[0]):
        return Vector4(0,0,1,0)
    for i in range(1,ANCHORS.size()):
        if rpm<=float(ANCHORS[i]):
            var a := float(ANCHORS[i-1])
            var b := float(ANCHORS[i])
            var t := clampf((log(rpm/a)/log(b/a)-.3)/.4,0.0,1.0)
            return Vector4(i-1,i,cos(t*PI*.5),sin(t*PI*.5))
    return Vector4(7,7,1,0)

func voice(layer: int, index: int) -> float:
    var row: Dictionary=banks[layer][ANCHORS[index]]
    var pcm: PackedFloat32Array=row["samples"]
    var phase := fposmod(cycle_clock,float(row["cycles"]))*float(pcm.size())/float(row["cycles"])
    var i := floori(phase)%pcm.size()
    return lerpf(pcm[i],pcm[(i+1)%pcm.size()],phase-floorf(phase))

func sample(rpm: float, demand: float, output_rate: float) -> float:
    if banks.size()!=2 or not is_finite(rpm) or not is_finite(demand) or output_rate<=0.0:
        return 0.0
    var r := clampf(rpm,0.0,13000.0)
    var w := weights(r)
    var lo := int(w.x)
    var hi := int(w.y)
    var gas := clampf(demand,0.0,1.0)
    var on := voice(0,lo)*w.z
    var off := voice(1,lo)*w.z
    if w.w>0.0:
        on+=voice(0,hi)*w.w
        off+=voice(1,hi)*w.w
    cycle_clock+=r/(120.0*output_rate)
    return lerpf(off,on,gas)

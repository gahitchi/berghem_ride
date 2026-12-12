# SPDX-License-Identifier: GPL-3.0-only
extends RefCounted
const SIZE := 256
const MAX_BYTES := 262144
const MAX_PEAK := 2.2
var rpms := PackedFloat32Array()
var tables: Array[PackedFloat32Array]=[]

func load_profile(path: String) -> bool:
    var file:=FileAccess.open(path,FileAccess.READ)
    if file==null or file.get_length()>MAX_BYTES:
        return false
    var raw: Variant=JSON.parse_string(file.get_as_text())
    if not raw is Dictionary:
        return false
    if raw.get("scope")!="c05_independent_harmonic_profile" or raw.get("production_admitted")!=false or raw.get("sample_count")!=SIZE or raw.get("orders")!=16:
        return false
    var rows: Variant=raw.get("anchors")
    if not rows is Array or rows.size()<2 or rows.size()>32:
        return false
    var candidate_rpms:=PackedFloat32Array()
    var candidate_tables: Array[PackedFloat32Array]=[]
    var last:=0.0
    for row in rows:
        if not row is Dictionary:
            return false
        var r: Variant=row.get("rpm")
        if not (r is float or r is int):
            return false
        var rpm:=float(r)
        if not is_finite(rpm) or rpm<900.0 or rpm>12000.0 or rpm<=last:
            return false
        var values: Variant=row.get("table")
        if not values is Array or values.size()!=SIZE:
            return false
        var samples:=PackedFloat32Array()
        var dc:=0.0
        var energy:=0.0
        for v in values:
            if not (v is float or v is int):
                return false
            var x:=float(v)
            if not is_finite(x) or absf(x)>MAX_PEAK:
                return false
            samples.append(x)
            dc+=x
            energy+=x*x
        if absf(dc/SIZE)>.001 or energy<=.0001:
            return false
        candidate_rpms.append(rpm)
        candidate_tables.append(samples)
        last=rpm
    rpms=candidate_rpms
    tables=candidate_tables
    return true

func sample(rpm: float, phase: float) -> float:
    if rpms.size()<2 or not is_finite(rpm) or not is_finite(phase):
        return 0.0
    var at:=fposmod(phase,1.0)*SIZE
    var i:=floori(at)
    var j:=(i+1)%SIZE
    var frac:=at-i
    var hi:=0
    while hi<rpms.size()-1 and rpm>rpms[hi]:
        hi+=1
    var lo:=maxi(0,hi-1)
    var a:=lerpf(tables[lo][i],tables[lo][j],frac)
    var b:=lerpf(tables[hi][i],tables[hi][j],frac)
    var mix:=0.0 if hi==lo else clampf((rpm-rpms[lo])/(rpms[hi]-rpms[lo]),0.0,1.0)
    return lerpf(a,b,mix)

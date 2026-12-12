# SPDX-License-Identifier: GPL-3.0-only
extends RefCounted
# Owner-approved provisional V3 audition, not a measured transfer function.
# Integer relative amplitudes (1e-9) from the offline receipt. No media PCM.
# The canonical compact JSON of ANCHORS has SHA256
# bf6c80c2a7d15e13faf7feda35703d6c2635eab670a1d5619a2ee716eebb064d.
const ANCHORS := [[1638,5,[1136444,20930573,16305421,71889123,137322312,110833523,85478735,112492316,140892618,28458361,67319591,74929161,37455387,37811618,35332968,21411850,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0]],[6391,5,[17102071,172584743,224821891,70242975,45975656,61467116,53874830,28623180,23655428,27762859,20360496,17698372,10193412,8998408,8903196,9947983,8618118,10927250,9853200,11759124,10477424,17090784,17778277,17241221,22912631,15762074,8495782,4506781,3970869,3553569,2812936,3289194,2207266,1651397,2115663,4446210,1990298,388700,1895019,1556097,2444001,3292171,2925248,367043,1126354,201809,1250148,880725]],[7269,11,[25966462,184081876,118086524,85069162,83800381,121078681,57713042,30325665,23760732,19625105,12958115,5953514,9673164,11022903,19272197,24682637,20219268,10417580,12256004,21800101,20767788,10431869,12487226,5598128,6748041,3982807,3110433,2190679,2537873,3332188,3134339,3400096,2526183,1910420,2905957,2780511,2079253,588757,1147861,1411128,1480677,1392144,1398337,1544962,719167,805814,1063732,760519]],[8334,20,[60032919,189414367,139330082,96669347,105215713,93614652,33302763,20136423,9782400,7623125,9065874,16468357,16922108,14298925,15217420,17198570,15252484,20417243,22168901,9017219,8170751,8093643,4964947,5274230,4547239,3419205,4287694,3732130,4003662,3574901,5187083,3476280,2625292,1626618,1881552,4790946,2420207,2823939,2001387,1634599,2132393,2650338,765291,1522714,1169384,845064,542371,687249]],[8789,93,[68930960,190106213,163729991,83301104,170620088,70228077,37812085,11271586,11275205,5231351,7801851,6641817,19911460,11188080,14967245,18740537,21701388,11186547,8599940,5009401,4118589,2034066,2837273,3339986,1930271,3409261,3604132,3334206,3546252,3417494,2307984,2402549,3044096,3063474,2832996,2979025,1445141,2026724,2200808,1279110,1539322,1832159,184687,108997,784132,566167,462769,1113403]],[9430,13,[20366548,216318214,212429320,158937155,114300841,43776103,25762538,13193907,15780601,8491407,8425222,12508671,23237997,12211062,11141135,21027815,6296294,7048399,6200066,2952952,2685230,3582667,4137981,4355267,3195204,4873415,2905447,3752578,1951265,1597916,1667526,2098257,439962,2761947,2508279,2704856,1632663,1667558,1710161,1220760,850661,1742540,252226,1111954,1207141,1600734,1256302,123256]]]
const ORDERS := 48
const SIZE := 512
const LOADS := 5
const RPM_MAX := 13000
const RATE := 24000.0
const SEED := 815
static var rpm_grid := PackedFloat32Array()
static var tables := PackedFloat32Array()
static var prepare_us := 0
var cycles := RandomNumberGenerator.new()
var noise_rng := RandomNumberGenerator.new()
var j0 := 0.0
var j1 := 0.0
var a0 := 1.0
var a1 := 1.0
var z1 := 0.0
var z2 := 0.0
var z3 := 0.0
var z4 := 0.0

func _init() -> void:
    prepare()
    reset()

func reset() -> void:
    cycles.seed=SEED
    noise_rng.seed=SEED+1
    j0=next_jitter()
    j1=next_jitter()
    a0=next_amplitude()
    a1=next_amplitude()
    z1=0.0
    z2=0.0
    z3=0.0
    z4=0.0

func next_jitter() -> float:
    return clampf(cycles.randfn(0.0,.018),-.045,.045)

func next_amplitude() -> float:
    return clampf(1.0+cycles.randfn(0.0,.075),.78,1.22)

static func coefficients(rpm: float,load: float) -> PackedFloat64Array:
    var hi:=1
    while hi<ANCHORS.size()-1 and rpm>float(ANCHORS[hi][0]):
        hi+=1
    var lo:=hi-1
    var u:=clampf((rpm-float(ANCHORS[lo][0]))/(float(ANCHORS[hi][0])-float(ANCHORS[lo][0])),0.0,1.0)
    var high:=clampf((rpm-3000.0)/6000.0,0.0,1.0)
    var out:=PackedFloat64Array()
    out.resize(ORDERS)
    var energy:=0.0
    for i in range(ORDERS):
        var a:=lerpf(float(ANCHORS[lo][2][i]),float(ANCHORS[hi][2][i]),u)*1e-9
        var f:=float(i+1)*rpm/120.0
        var weight:=pow(f/(f+500.0),1.15)
        var db:=high*(6.5*(1.0-load)-2.0*load)*weight+1.8*load*(1.0-weight)
        a*=pow(10.0,db/20.0)
        out[i]=a
        energy+=a*a
    var gain:=.0775/sqrt(maxf(energy,1e-10))
    for i in range(ORDERS):
        out[i]*=gain
    return out

static func prepare() -> void:
    if not tables.is_empty():
        return
    var start:=Time.get_ticks_usec()
    # Include every measured anchor and the corners of the brightness law.
    var grid:Array[float]=[]
    for rpm in range(0,RPM_MAX+1,500):
        grid.append(float(rpm))
    for a in ANCHORS:
        var rpm:=float(a[0])
        if not grid.has(rpm):
            grid.append(rpm)
    grid.sort()
    rpm_grid=PackedFloat32Array(grid)
    var basis:=PackedFloat64Array()
    basis.resize(SIZE*ORDERS)
    for i in range(SIZE):
        var p:=TAU*float(i)/SIZE
        for k in range(ORDERS):
            basis[i*ORDERS+k]=cos((p-.22)*float(k+1))
    tables.resize(grid.size()*LOADS*SIZE)
    for r in range(grid.size()):
        for l in range(LOADS):
            var c:=coefficients(grid[r],float(l)/(LOADS-1))
            var at:=(r*LOADS+l)*SIZE
            for i in range(SIZE):
                var y:=0.0
                for k in range(ORDERS):
                    y+=basis[i*ORDERS+k]*c[k]
                tables[at+i]=y
    prepare_us=Time.get_ticks_usec()-start

static func table_sample(r: int,l: int,i: int,j: int,f: float) -> float:
    var at:=(r*LOADS+l)*SIZE
    return lerpf(tables[at+i],tables[at+j],f)

static func periodic(rpm: float,load: float,phase: float) -> float:
    var r:=clampf(rpm,0.0,float(RPM_MAX))
    var hi:=clampi(rpm_grid.bsearch(r),1,rpm_grid.size()-1)
    var lo:=hi-1
    var u:=(r-rpm_grid[lo])/(rpm_grid[hi]-rpm_grid[lo])
    var gas:=clampf(load,0.0,1.0)*float(LOADS-1)
    var l:=mini(floori(gas),LOADS-2)
    var v:=gas-float(l)
    var p:=fposmod(phase,1.0)*SIZE
    var i:=floori(p)%SIZE
    var j:=(i+1)%SIZE
    var f:=p-floorf(p)
    var a:=lerpf(table_sample(lo,l,i,j,f),table_sample(lo,l+1,i,j,f),v)
    var b:=lerpf(table_sample(hi,l,i,j,f),table_sample(hi,l+1,i,j,f),v)
    return lerpf(a,b,u)

func sample(rpm: float,load: float,phase: float,wrapped: bool) -> float:
    if wrapped:
        j0=j1
        j1=next_jitter()
        a0=a1
        a1=next_amplitude()
    var jitter:=lerpf(j0,j1,phase)
    var gain:=lerpf(a0,a1,phase)
    var y:=periodic(rpm,load,phase+.12*jitter)*gain
    # SciPy Butterworth order-2 bandpass 650–4700 Hz, 24 kHz, SOS
    # transposed direct form II. 0.5906829 is the theoretical white-noise
    # output RMS (impulse-energy calculation), not an audio measurement.
    var x:=noise_rng.randfn(0.0,1.0)
    var b:=.15813087622661345*x+z1
    z1=.3162617524532269*x+.5398871949609537*b+z2
    z2=.15813087622661345*x-.2961817056455042*b
    var n:=b+z3
    z3=-2.0*b+1.7683665118035152*n+z4
    z4=b-.7998410156356651*n
    n/=.5906829159223772
    var high:=clampf((rpm-3000.0)/6000.0,0.0,1.0)
    var pulse:=.5+.5*cos(TAU*(phase-.045))
    pulse*=pulse
    pulse*=pulse
    var texture:=(.009+.044*high*(.25+.75*(1.0-load)))*n*(.22+.78*pulse)
    return y+texture

# SPDX-License-Identifier: GPL-3.0-only
extends Control
## Original vector reconstruction of the 125U LCD family, based on the
## distributor manual drawing (Portuguese manual, PDF page 9). Layout,
## dimensions and exact 2024 revision remain provisional. Only known
## simulation channels are active. Never claim an ABS/EFI/TPMS health state.
const LCD := Color(.80,.84,.79)
const INK := Color(.06,.085,.075)
const GHOST := Color(.70,.74,.69)
const OFF := Color(.12,.14,.14)
const SEGMENTS = ["abcdef","bc","abdeg","abcdg","bcfg","acdfg","acdefg","abc","abcdefg","abcdfg"]
var speed_kmh := 0
var rpm := 0.0
var gear := 0
var trip_total := 0.0
var trip_offset := 0.0
var trip_mode := true
var valid := false

func _ready() -> void:
    mouse_filter=Control.MOUSE_FILTER_IGNORE
    queue_redraw()

func update_state(state: Dictionary,trip_m: float) -> void:
    if not state.get("valid",false):
        valid=false
        queue_redraw()
        return
    var v: Vector3=state["velocity"]
    var s:=clampi(roundi(Vector2(v.x,v.z).length()*3.6),0,999)
    var r:=clampf(float(state["rpm"]),0,12000)
    var g:=clampi(int(state["gear"]),0,6)
    if not valid or s!=speed_kmh or int(r/250)!=int(rpm/250) or g!=gear or int(trip_m/100)!=int(trip_total/100):
        queue_redraw()
    speed_kmh=s
    rpm=r
    gear=g
    trip_total=maxf(0,trip_m)
    valid=true

func mode_button() -> void:
    trip_mode=not trip_mode
    queue_redraw()

func set_button(trip_m: float) -> void:
    if trip_mode:
        trip_offset=maxf(0,trip_m)
        queue_redraw()

func reset_trip() -> void:
    trip_total=0
    trip_offset=0
    queue_redraw()

func _text(at: Vector2,value: String,size_px: int,c: Color=INK) -> void:
    draw_string(ThemeDB.fallback_font,at,value,HORIZONTAL_ALIGNMENT_LEFT,-1,size_px,c)

func _digit(at: Vector2,height: float,digit: String) -> void:
    # Generic seven-segment polygons, not copied bitmap art or fonts.
    var w:=height*.56
    var t:=height*.085
    var points=[Vector2(t,t),Vector2(w-t,t),Vector2(w-t,height*.5),Vector2(w-t,height-t),Vector2(t,height-t),Vector2(t,height*.5)]
    var pairs=[[0,1],[1,2],[2,3],[3,4],[4,5],[5,0],[5,2]]
    var active: String=SEGMENTS[int(digit)] if digit.is_valid_int() else "g" if digit=="-" else ""
    for i in range(7):
        var a: Vector2=points[pairs[i][0]]
        var b: Vector2=points[pairs[i][1]]
        var dir: Vector2=(b-a).normalized()
        var normal:=Vector2(-dir.y,dir.x)*t*.5
        a+=dir*t*.22
        b-=dir*t*.22
        var p:=PackedVector2Array([at+a-dir*t*.35,at+a+normal,at+b+normal,at+b+dir*t*.35,at+b-normal,at+a-normal])
        var on:=active.contains("abcdefg".substr(i,1))
        draw_colored_polygon(p,INK if on else GHOST)

func _number(at: Vector2,h: float,value: String) -> void:
    var cursor:=at
    for c in value:
        if c==".":
            draw_circle(cursor+Vector2(h*.05,h*.92),h*.045,INK)
            cursor.x+=h*.18
        else:
            _digit(cursor,h,c)
            cursor.x+=h*.65

func _draw() -> void:
    # Relative positions reconstructed from the manual's labelled diagram.
    # This is not a measured screen, and uses no third-party image texture.
    draw_rect(Rect2(0,0,640,400),Color(.035,.045,.045))
    draw_rect(Rect2(118,44,404,292),LCD)
    draw_rect(Rect2(118,44,404,292),Color(.28,.32,.28),false,3)
    # Warning lamp rows. Only the neutral lamp is backed by a known state.
    # Other systems have not been simulated; leave lamps dark, not "healthy".
    var left=["←","N","EFI","TEMP","FUEL"]
    var right=["→","HIGH","ABS","TPMS","BAT"]
    for i in range(5):
        _text(Vector2(24,78+i*70),left[i],21,Color(.12,.82,.33) if valid and i==1 and gear==0 else OFF)
        _text(Vector2(539,78+i*70),right[i],19,OFF)
    _number(Vector2(126,54),52,str(gear) if valid and gear>0 else "-" )
    _text(Vector2(130,123),"GEAR",12)
    # Angled low-RPM section and horizontal high-RPM scale from diagram.
    for i in range(48):
        var p: Vector2
        var angle:=0.0
        if i<12:
            p=Vector2(130+i*7.7,172-i*8.6)
            angle=deg_to_rad(42)
        else:
            p=Vector2(228+(i-12)*7.75,66)
        var a:=Vector2(0,-10).rotated(angle)
        var c:=INK if valid and rpm>=(i+1)*250 else GHOST
        draw_line(p-a,p+a,c,5)
    for i in range(13):
        if i<3:
            _text(Vector2(131+i*30,194-i*35),str(i),11)
        else:
            _text(Vector2(226+(i-3)*31,94),str(i),11)
    draw_line(Vector2(421,82),Vector2(508,82),Color(.73,.09,.08),3)
    _text(Vector2(452,108),"x1000 rpm",10)
    _number(Vector2(272,116),105,str(speed_kmh).pad_zeros(3) if valid else "---")
    _text(Vector2(475,229),"km/h",15)
    # Unmodelled gauges use no active segments. Missing data stays explicit
    # in the development notice, rather than fabricated readings.
    for row in range(2):
        for i in range(8):
            var p:=Vector2(130+i*13,256+row*56-i*10)
            var a:=Vector2(0,-9).rotated(deg_to_rad(44))
            draw_line(p-a,p+a,GHOST,7)
        _text(Vector2(130,274+row*55),"C" if row==0 else "E",11)
        _text(Vector2(224,195+row*56),"H" if row==0 else "F",11)
    _text(Vector2(245,266),"TRIP" if trip_mode else "ODO",14)
    var distance_text: String
    if trip_mode and valid:
        distance_text="%05.1f"%fmod(maxf(0,trip_total-trip_offset)/1000.0,1000.0)
    else:
        distance_text="-----"
    _number(Vector2(240,277),40,distance_text)
    _text(Vector2(391,325),"km",12)
    _text(Vector2(451,266),"--:--",20)

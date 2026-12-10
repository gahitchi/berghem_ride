# SPDX-License-Identifier: GPL-3.0-only
extends Control
# Owner photo and Zontes Portugal 125U LCD product image establish the
# rectangular family. Original vector artwork, approximate normalized
# positions, not a measured CAD face or exact segment mask.
const WarningLogic = preload("res://zontes_warning_logic.gd")
const LCD := Color(.70,.77,.71)
const INK := Color(.055,.085,.09)
const OFF := Color(.48,.52,.52)
const SEGMENTS = ["abcdef","bc","abdeg","abcdg","bcfg","acdfg","acdefg","abc","abcdefg","abcdfg"]
const PAGES = ["ODO","AVG","L/100km","RANGE","SERVICE","F kPa","R kPa"]
var speed_kmh := 0.0
var rpm := 0.0
var gear := 0
var trip_total := 0.0
var trip_offset := 0.0
var seconds := 0.0
var seconds_offset := 0.0
var trip_mode := false
var page := 0
var miles := false
var valid := false
var clock_text := "--:--"
var startup_elapsed := -1.0
var powered := false
var left_signal := false
var right_signal := false
var high_beam := false
var thermal: Dictionary={}
var fuel_flash := true
var flash_elapsed := 0.0
var warning_logic = WarningLogic.new()
var warning_state: Dictionary={}
var electrical_evidence: Dictionary={}


func _ready() -> void:
    mouse_filter=Control.MOUSE_FILTER_IGNORE
    queue_redraw()

func set_electrical_state(on: bool,left: bool,right: bool,high: bool) -> void:
    if not on:
        startup_elapsed=-1.0
        warning_logic.reset()
        warning_state={}
    if powered!=on or left_signal!=left or right_signal!=right or high_beam!=high:
        powered=on
        left_signal=left
        right_signal=right
        high_beam=high
        queue_redraw()

func begin_self_check() -> void:
    # Visual development trigger; not a native ignition event. Durations
    # are explicit placeholders pending observed timing.
    if powered:
        startup_elapsed=0
        warning_logic.reset()
        queue_redraw()

func advance_presentation(delta: float) -> void:
    # Called by the focused preview, not by an independent render clock.
    var next_warnings: Dictionary=warning_logic.advance(powered,delta,valid,speed_kmh,electrical_evidence)
    if next_warnings!=warning_state:
        warning_state=next_warnings
        queue_redraw()
    if not thermal.is_empty() and (thermal.get("reserve",false) or thermal.get("fuel_last_flash",false) or thermal.get("overheat",false)):
        flash_elapsed=fposmod(flash_elapsed+delta,1.0)
        var next_flash:=flash_elapsed<.5
        if next_flash!=fuel_flash:
            fuel_flash=next_flash
            queue_redraw()
    else:
        fuel_flash=true
        flash_elapsed=0
    if startup_elapsed>=0:
        startup_elapsed+=delta
        if startup_elapsed>=2.0:
            startup_elapsed=-1
        queue_redraw()

func _process(_delta: float) -> void:
    # Real-time clock remains independent of simulation pause.
    var t:=Time.get_time_dict_from_system()
    var h:=int(t["hour"])%12
    if h==0:
        h=12
    var next:="%d:%02d"%[h,int(t["minute"])]
    if next!=clock_text:
        clock_text=next
        queue_redraw()

func update_state(state: Dictionary,trip_m: float) -> void:
    valid=state.get("valid",false)
    thermal=state.get("thermal_candidate",{}) if valid else {}
    electrical_evidence=state.get("electrical_candidate",{}) if valid else {}
    if not valid:
        queue_redraw()
        return
    var v: Vector3=state["velocity"]
    speed_kmh=clampf(Vector2(v.x,v.z).length()*3.6,0,999)
    rpm=clampf(float(state["rpm"]),0,12000)
    gear=clampi(int(state["gear"]),0,6)
    trip_total=maxf(0,trip_m)
    seconds=float(state["tick"])/240.0
    queue_redraw()

func mode_button() -> void:
    trip_mode=not trip_mode
    if not trip_mode:
        page=0
    queue_redraw()

func short_set() -> void:
    if not trip_mode:
        page=(page+1)%PAGES.size()
    queue_redraw()

func long_mod() -> void:
    if not trip_mode and page==0:
        miles=not miles
    queue_redraw()

func set_button(trip_m: float) -> void:
    if trip_mode:
        trip_offset=maxf(0,trip_m)
        seconds_offset=seconds
    # ODO long SET clock adjustment awaits actual control verification.
    queue_redraw()

func reset_trip() -> void:
    trip_total=0
    trip_offset=0
    seconds=0
    seconds_offset=0
    queue_redraw()

func _text(at: Vector2,value: String,size_px: int,c: Color=INK) -> void:
    draw_string(ThemeDB.fallback_font,at,value,HORIZONTAL_ALIGNMENT_LEFT,-1,size_px,c)

func _digit(at: Vector2,height: float,digit: String) -> void:
    var w:=height*.65
    var t:=height*.10
    var points=[Vector2(t,t),Vector2(w-t,t),Vector2(w-t,height*.5),Vector2(w-t,height-t),Vector2(t,height-t),Vector2(t,height*.5)]
    var pairs=[[0,1],[1,2],[2,3],[3,4],[4,5],[5,0],[5,2]]
    var active: String=SEGMENTS[int(digit)] if digit.is_valid_int() else "g" if digit=="-" else ""
    if digit=="N":
        active="bcef"
        draw_line(at+points[0],at+points[3],INK,t,true)
    for i in range(7):
        if not active.contains("abcdefg".substr(i,1)):
            continue
        var a: Vector2=points[pairs[i][0]]
        var b: Vector2=points[pairs[i][1]]
        var dir: Vector2=(b-a).normalized()
        var normal:=Vector2(-dir.y,dir.x)*t*.5
        a+=dir*t*.22
        b-=dir*t*.22
        draw_colored_polygon(PackedVector2Array([at+a-dir*t*.35,at+a+normal,at+b+normal,at+b+dir*t*.35,at+b-normal,at+a-normal]),INK)

func _advance(h: float,c: String) -> float:
    return h*.20 if c=="." or c==":" else h*.74

func _number(at: Vector2,h: float,value: String,right_align: bool=false) -> void:
    var cursor:=at
    if right_align:
        for c in value:
            cursor.x-=_advance(h,c)
    for c in value:
        if c=="." or c==":":
            draw_circle(cursor+Vector2(h*.075,h*.86),h*.045,INK)
            if c==":":
                draw_circle(cursor+Vector2(h*.075,h*.38),h*.045,INK)
        else:
            _digit(cursor,h,c)
        cursor.x+=_advance(h,c)

func _stroke(p: Vector2,coords: Array,c: Color,closed: bool=false) -> void:
    var line:=PackedVector2Array()
    for q in coords:
        line.append(p+Vector2(q[0],q[1]))
    if closed:
        line.append(line[0])
    draw_polyline(line,c,2.2,true)

func _lamp(index: int,p: Vector2,c: Color) -> void:
    # Recreated line icons rather than text placeholders or copied photo.
    match index:
        0,5:
            var s:=1.0 if index==5 else -1.0
            _stroke(p,[[s*14,0],[s*3,-10],[s*3,-5],[-s*13,-5],[-s*13,5],[s*3,5],[s*3,10]],c,true)
        1:
            _text(p+Vector2(-10,12),"N",30,c)
        2:
            _stroke(p,[[-16,-3],[-11,-3],[-8,-10],[3,-10],[3,-6],[13,-6],[13,7],[7,7],[3,11],[-8,11],[-12,5],[-16,5]],c,true)
            _stroke(p,[[-7,-13],[5,-13]],c)
        3:
            _stroke(p,[[0,-15],[0,2],[4,5],[4,10],[-4,10],[-4,5],[0,2]],c)
            _stroke(p,[[2,-10],[7,-10]],c)
            _stroke(p,[[2,-5],[7,-5]],c)
            _stroke(p,[[-13,14],[-8,11],[-3,14],[2,11],[7,14],[12,11]],c)
        4:
            _stroke(p,[[-11,14],[-11,-12],[3,-12],[3,14]],c,true)
            _stroke(p,[[-8,-8],[0,-8],[0,0],[-8,0]],c,true)
            _stroke(p,[[3,3],[9,3],[9,10],[13,10],[13,-4],[8,-9]],c)
        6:
            draw_arc(p+Vector2(2,0),12,-PI/2,PI/2,20,c,2.2,true)
            _stroke(p,[[2,-12],[2,12]],c)
            for i in range(4):
                _stroke(p,[[-15,-9+i*6],[-3,-9+i*6]],c)
        7:
            draw_arc(p,15,0,TAU,32,c,1.8,true)
            draw_arc(p,19,-.9,.9,12,c,1.8,true)
            draw_arc(p,19,PI-.9,PI+.9,12,c,1.8,true)
            _text(p+Vector2(-11,4),"ABS",10,c)
        8:
            _stroke(p,[[-13,-11],[-16,0],[-11,12],[11,12],[16,0],[13,-11]],c)
            _stroke(p,[[0,-8],[0,4]],c)
            draw_circle(p+Vector2(0,9),1.7,c)
        9:
            draw_rect(Rect2(p-Vector2(15,9),Vector2(30,18)),c,false,2)
            _stroke(p,[[-10,-12],[-4,-12]],c)
            _stroke(p,[[4,-12],[10,-12]],c)
            _stroke(p,[[-10,0],[-4,0]],c)
            _stroke(p,[[4,0],[10,0]],c)
            _stroke(p,[[7,-3],[7,3]],c)

func _rpm_point(k: float) -> Vector2:
    if k<=3.0:
        return Vector2(129,192).lerp(Vector2(232,85),k/3.0)
    return Vector2(232,85).lerp(Vector2(511,85),(k-3.0)/9.0)

func _gauge(origin: Vector2,bars: int) -> void:
    # Eight segment positions are based on the matching diagram. Unknown
    # fuel/coolant data must not be interpreted as a known level.
    for i in range(8):
        if startup_elapsed>=0 or i<bars:
            var p:=origin+Vector2(i*12,-i*11)
            draw_colored_polygon(PackedVector2Array([p,p+Vector2(9,-9),p+Vector2(9,-23),p+Vector2(0,-14)]),INK)
    draw_line(origin+Vector2(-2,3),origin+Vector2(97,-90),INK,1.7,true)

func _draw() -> void:
    var bg:=StyleBoxFlat.new()
    bg.bg_color=Color(.025,.034,.04)
    bg.border_color=Color(.16,.18,.19)
    bg.set_border_width_all(4)
    bg.set_corner_radius_all(18)
    draw_style_box(bg,Rect2(0,0,640,400))
    draw_rect(Rect2(114,52,406,292),LCD if powered else Color(.23,.27,.25))
    if not powered:
        for i in range(10):
            _lamp(i,Vector2(51.0 if i<5 else 582.0,54.0+float(i%5)*69),OFF)
        return
    var check:=startup_elapsed>=0
    var all_segments:=check and startup_elapsed<.30
    var lights=[Color(.13,.85,.25),Color(.13,.85,.25),Color(.95,.50,.08),Color(.91,.16,.12),Color(.95,.50,.08),Color(.13,.85,.25),Color(.20,.55,1),Color(.95,.50,.08),Color(.95,.50,.08),Color(.91,.16,.12)]
    for i in range(10):
        var x:=51.0 if i<5 else 582.0
        var y:=54.0+float(i%5)*69
        var active: bool=all_segments or (i==1 and valid and gear==0 and not check) or (i==0 and left_signal) or (i==5 and right_signal) or (i==6 and high_beam) or (i==2 and (warning_state.get("efi",false)==true)) or (i==7 and (warning_state.get("abs",false)==true)) or (i==9 and (warning_state.get("battery",false)==true)) or (i==3 and (thermal.get("overheat",false)==true) and fuel_flash) or (i==4 and (thermal.get("reserve",false)==true) and fuel_flash)
        _lamp(i,Vector2(x,y),lights[i] if active else OFF)
    _number(Vector2(122,57),48,"8" if all_segments else ("N" if gear==0 else str(gear)) if valid else "-")
    _text(Vector2(124,114),"GEAR",11)
    draw_polyline(PackedVector2Array([_rpm_point(0),_rpm_point(3),_rpm_point(12)]),INK,2,true)
    draw_line(_rpm_point(9.2),_rpm_point(12),Color(.67,.10,.10),3,true)
    var shown:=rpm if valid else 0.0
    if check:
        shown=12000.0 if all_segments else lerpf(12000.0,rpm if valid else 0.0,clampf((startup_elapsed-.30)/1.70,0,1))
    for i in range(48):
        var k:=(float(i)+.5)/4
        var p:=_rpm_point(k)
        if shown>=(i+1)*250:
            if k<=3:
                draw_colored_polygon(PackedVector2Array([p+Vector2(1,-5),p+Vector2(6,-10),p+Vector2(6,-25),p+Vector2(1,-20)]),INK)
            else:
                draw_rect(Rect2(p.x-2,p.y-17,4.5,12),INK)
    for i in range(13):
        var p:=_rpm_point(float(i))
        _text(p+Vector2(-3,17),str(i),13)
    _text(Vector2(455,120),"x1000rpm",10)
    var conversion:=.621371 if miles else 1.0
    _number(Vector2(465,135),100,"188" if all_segments else str(roundi(speed_kmh*conversion)) if valid else "---",true)
    _text(Vector2(470,217),"mph" if miles else "km/h",13)
    var coolant_count:=int(thermal.get("coolant_bars",0))
    var fuel_count:=int(thermal.get("fuel_bars",0))
    if thermal.get("fuel_last_flash",false) and not fuel_flash:
        fuel_count=0
    _gauge(Vector2(126,267),coolant_count)
    _gauge(Vector2(126,315),fuel_count)
    _text(Vector2(122,280),"C",11)
    _text(Vector2(225,193),"H",11)
    _text(Vector2(122,330),"E",11)
    _text(Vector2(225,241),"F",11)
    _lamp(3,Vector2(247,169),INK)
    _lamp(4,Vector2(247,220),INK)
    var name:= "TRIP" if trip_mode else str(PAGES[page])
    if not trip_mode and page==2 and miles:
        name="mpg" # gallon convention unresolved; value unavailable
    var value:="------"
    if all_segments:
        name="AVG ODO TRIP"
        value="88888.8"
    elif valid and trip_mode:
        value="%.1f"%minf(999.9,maxf(0,trip_total-trip_offset)*conversion/1000)
    elif valid and page==1 and seconds>seconds_offset:
        value=str(roundi(maxf(0,trip_total-trip_offset)/(seconds-seconds_offset)*3.6*conversion))
    elif valid and not thermal.is_empty() and page==2 and not miles:
        # Manual: instantaneous while moving, average at standstill.
        # Near-zero speed cutoff is provisional; suppress undefined readings.
        var distance:=float(thermal.get("distance_m",0))
        var consumed:=float(thermal.get("fuel_used_l",0))
        if speed_kmh>=3.6:
            value="%.1f"%minf(999.9,360000.0*float(thermal["fuel_rate_lps"])/speed_kmh)
        elif distance>=10:
            value="%.1f"%minf(999.9,100000.0*consumed/distance)
    elif valid and not thermal.is_empty() and page==3:
        var distance:=float(thermal.get("distance_m",0))
        var consumed:=float(thermal.get("fuel_used_l",0))
        if not thermal.get("reserve",false) and distance>=100 and consumed>0.0001:
            value=str(clampi(roundi(float(thermal["fuel_l"])*distance/consumed*conversion/1000.0),0,9999))
    _text(Vector2(278,287),name,14)
    _number(Vector2(210,294),32,value)
    _number(Vector2(514,284),23,"18:88" if all_segments else clock_text,true)

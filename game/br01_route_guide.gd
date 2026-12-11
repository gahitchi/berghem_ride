# SPDX-License-Identifier: GPL-3.0-only
extends Control
# North-up local metric guide, not road edge geometry or a safety claim.
var points:=PackedVector2Array()
var covered:=PackedByteArray()
var cumulative:=PackedFloat64Array()
var lower:=Vector2.ZERO
var upper:=Vector2.ZERO
var length_m:=0.0
var covered_m:=0.0
var along_m:=0.0
var deviation_m:=0.0
var player:=Vector2.ZERO
var heading:=Vector2.ZERO
var has_position:=false
var guide_title:="VIALE DELLE MURA  |  N ↑"

func configure(raw: Variant,spawn: Vector2) -> bool:
    if not raw is Dictionary:
        return false
    if raw.get("schema_version",0)!=1:
        return false
    var regional: bool=raw.get("guide_kind","")=="regional_diagnostic_path"
    if regional:
        if raw.get("production_admitted",true)!=false or raw.has("street"):
            return false
    elif raw.get("street","")!="Viale delle Mura" or raw.has("guide_kind"):
        return false
    if raw.get("projection_only",false)!=true or raw.get("continuous_ride_verified",true)!=false:
        return false
    var rows: Variant=raw.get("points_xz_m")
    var segments: Variant=raw.get("segments")
    if not rows is Array or not segments is Array:
        return false
    if rows.size()<2 or rows.size()>4096 or segments.size()!=rows.size()-1:
        return false
    var ps:=PackedVector2Array()
    var flags:=PackedByteArray()
    var distances:=PackedFloat64Array([0.0])
    var total:=0.0
    var supported:=0.0
    for row in rows:
        if not row is Array or row.size()!=2:
            return false
        for x in row:
            if not (x is float or x is int) or not is_finite(float(x)) or absf(float(x))>10000.0:
                return false
        ps.append(Vector2(float(row[0]),float(row[1])))
    if ps[0].distance_to(spawn)>.005:
        return false
    for i in range(segments.size()):
        var d:=ps[i].distance_to(ps[i+1])
        var seg: Variant=segments[i]
        if d<=0.0 or not seg is Dictionary or not seg.get("covered",null) is bool:
            return false
        var c: Variant=seg.get("covered_m")
        if not (c is float or c is int) or not is_finite(float(c)) or float(c)<0.0 or float(c)>d+.005:
            return false
        if seg["covered"] and absf(float(c)-d)>.005:
            return false
        total+=d
        supported+=float(c)
        distances.append(total)
        flags.append(1 if seg["covered"] else 0)
    var declared: Variant=raw.get("length_m")
    var declared_covered: Variant=raw.get("xy_covered_m")
    if not (declared is float or declared is int) or not (declared_covered is float or declared_covered is int):
        return false
    if not is_finite(float(declared)) or not is_finite(float(declared_covered)):
        return false
    if total>500.05 or absf(total-float(declared))>.05 or absf(supported-float(declared_covered))>.05:
        return false
    if regional and (total<19.95 or total>100.05 or flags.has(0)):
        return false
    guide_title="REGIONAL TEST PATH  |  N ↑" if regional else "VIALE DELLE MURA  |  N ↑"
    points=ps
    covered=flags
    cumulative=distances
    length_m=total
    covered_m=supported
    lower=points[0]
    upper=points[0]
    for p in points:
        lower=Vector2(minf(lower.x,p.x),minf(lower.y,p.y))
        upper=Vector2(maxf(upper.x,p.x),maxf(upper.y,p.y))
    mouse_filter=Control.MOUSE_FILTER_IGNORE
    queue_redraw()
    return true

func update_pose(p: Vector3,q: Quaternion) -> void:
    if points.size()<2 or not p.is_finite() or not q.is_finite():
        return
    player=Vector2(p.x,p.z)
    var f:=q*Vector3(0,0,1)
    heading=Vector2(f.x,f.z).normalized()
    var nearest:=INF
    var along:=0.0
    for i in range(points.size()-1):
        var a:=points[i]
        var d:=points[i+1]-a
        var t:=clampf((player-a).dot(d)/d.length_squared(),0.0,1.0)
        var distance:=player.distance_squared_to(a+t*d)
        if distance<nearest:
            nearest=distance
            along=cumulative[i]+t*d.length()
    deviation_m=sqrt(nearest)
    along_m=along
    has_position=true
    queue_redraw()

func _map(p: Vector2) -> Vector2:
    var span:=upper-lower
    var k:=minf((size.x-32.0)/maxf(span.x,1.0),(size.y-92.0)/maxf(span.y,1.0))
    return Vector2(size.x*.5,36.0+(size.y-92.0)*.5)+(p-(lower+upper)*.5)*k

func _draw() -> void:
    if points.size()<2 or size.x<100 or size.y<120:
        return
    var bg:=Color(.045,.055,.07,.91)
    var fg:=Color(.92,.94,.97)
    var font:=ThemeDB.fallback_font
    draw_rect(Rect2(Vector2.ZERO,size),bg)
    draw_string(font,Vector2(12,21),guide_title,HORIZONTAL_ALIGNMENT_LEFT,-1,13,fg)
    for i in range(points.size()-1):
        var color:=Color(.35,.76,.62) if covered[i]==1 else Color(.96,.64,.26)
        draw_line(_map(points[i]),_map(points[i+1]),color,3.0,true)
    draw_circle(_map(points[-1]),4.0,fg)
    if has_position:
        var marker:=_map(player)
        if Rect2(Vector2(5,30),Vector2(size.x-10,size.y-84)).has_point(marker):
            draw_circle(marker,5.0,Color(.96,.96,.96))
            draw_line(marker,marker+heading*12.0,Color(.96,.96,.96),2.0,true)
        draw_string(font,Vector2(12,size.y-36),"Along %.0f / %.0f m  |  offset %.1f m"%[along_m,length_m,deviation_m],HORIZONTAL_ALIGNMENT_LEFT,-1,12,fg)
    draw_string(font,Vector2(12,size.y-19),"XY coverage %.0f%% · amber = incomplete"%[100.0*covered_m/length_m],HORIZONTAL_ALIGNMENT_LEFT,-1,12,fg)

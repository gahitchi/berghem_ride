# SPDX-License-Identifier: GPL-3.0-only
extends Control
# Generic game-facing instruments, not a replica of the factory LCD.
# Values come only from the accepted native snapshot.
var instruments: PanelContainer
var speed_label: Label
var gear_label: Label
var rpm_label: Label
var rpm_bar: ProgressBar
var detail: Label
var status: Label
var warning: Label
var help_panel: PanelContainer
var help_visible := true
var keyboard_riding := false
var help_text: Label

func _style(bg: Color) -> StyleBoxFlat:
    var s:=StyleBoxFlat.new()
    s.bg_color=bg
    s.corner_radius_top_left=9
    s.corner_radius_top_right=9
    s.corner_radius_bottom_left=9
    s.corner_radius_bottom_right=9
    s.content_margin_left=14
    s.content_margin_right=14
    s.content_margin_top=10
    s.content_margin_bottom=10
    return s

func _label(parent: Control,size: int,color: Color,text_value: String="") -> Label:
    var l:=Label.new()
    l.add_theme_font_size_override("font_size",size)
    l.add_theme_color_override("font_color",color)
    l.text=text_value
    parent.add_child(l)
    return l

func _ready() -> void:
    mouse_filter=Control.MOUSE_FILTER_IGNORE
    var panel:=PanelContainer.new()
    instruments=panel
    add_child(panel)
    panel.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_LEFT)
    panel.offset_left=18
    panel.offset_right=322
    panel.offset_top=-190
    panel.offset_bottom=-18
    panel.add_theme_stylebox_override("panel",_style(Color(.045,.055,.07,.92)))
    panel.mouse_filter=Control.MOUSE_FILTER_IGNORE
    var stack:=VBoxContainer.new()
    panel.add_child(stack)
    var top:=HBoxContainer.new()
    stack.add_child(top)
    speed_label=_label(top,42,Color(.94,.97,1),"0")
    _label(top,15,Color(.73,.79,.84),"km/h")
    var spacer:=Control.new()
    spacer.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    top.add_child(spacer)
    gear_label=_label(top,36,Color(.98,.65,.24),"N")
    rpm_label=_label(stack,15,Color(.83,.88,.92))
    rpm_bar=ProgressBar.new()
    rpm_bar.custom_minimum_size=Vector2(0,8)
    rpm_bar.show_percentage=false
    rpm_bar.max_value=1050.0*60.0/TAU
    rpm_bar.add_theme_stylebox_override("background",_style(Color(.16,.19,.23)))
    var fill:=StyleBoxFlat.new()
    fill.bg_color=Color(.92,.44,.12)
    rpm_bar.add_theme_stylebox_override("fill",fill)
    stack.add_child(rpm_bar)
    detail=_label(stack,13,Color(.83,.88,.92))
    status=_label(stack,13,Color(.98,.75,.38))
    var top_panel:=PanelContainer.new()
    add_child(top_panel)
    top_panel.set_anchors_and_offsets_preset(Control.PRESET_TOP_LEFT)
    top_panel.offset_left=18
    top_panel.offset_top=18
    top_panel.add_theme_stylebox_override("panel",_style(Color(.045,.055,.07,.88)))
    top_panel.mouse_filter=Control.MOUSE_FILTER_IGNORE
    warning=_label(top_panel,14,Color(.94,.84,.69))
    help_panel=PanelContainer.new()
    add_child(help_panel)
    help_panel.set_anchors_and_offsets_preset(Control.PRESET_TOP_RIGHT)
    help_panel.offset_right=-18
    help_panel.offset_left=-306
    help_panel.offset_top=18
    help_panel.add_theme_stylebox_override("panel",_style(Color(.045,.055,.07,.92)))
    help_panel.mouse_filter=Control.MOUSE_FILTER_IGNORE
    help_text=_label(help_panel,14,Color(.92,.94,.97),"RIDING CONTROLS\nW  Throttle      A/D  Steer\nS  Front brake   X  Rear brake\nQ/E  Shift       C/V  Clutch\nP  Ride/pause    R  Reset\nTab  Camera      H  Help\nM  LCD MOD      K  LCD SET\nI  PKE/LCD preview (paused)\nY  Starter (candidate, P running)\nO  Engine stop   T  Side stand\nF/G  Left/right foot (candidate)\nZ/B  Left/right   J  Hazards\nU  High beam    L  Pass flash\nF4  External telemetry\nF5  Route guide\nF6  Audio mute (candidate)\nF7  Pavement evidence\nF8  Roadside point evidence\nF2  Clutch mode (paused)\nEsc  Session menu")
    show_help(true)

func set_keyboard_riding(enabled: bool) -> void:
    keyboard_riding=enabled
    if enabled:
        help_text.text="W  Throttle  |  Shift+W  Fine throttle\nA/D  Steer  |  S/X  Front/rear brake\nC/V  Disengage/engage clutch; release to hold\nSpace  Hold clutch lever  |  Q/E  Shift\nY  Starter  |  F/G  Feet\nP  Ride/pause  |  R  Reset  |  Tab  Camera\nF4  External telemetry  |  Esc  Session menu"

func show_help(value: bool) -> void:
    help_visible=value
    if help_panel!=null:
        help_panel.visible=value

func toggle_help() -> void:
    show_help(not help_visible)

func update_state(state: Dictionary,running: bool,assist: bool,progressive: bool,trip_m: float,notice: String,terrain: bool,camera_mode: String,c04: bool=false,structures: bool=false,panorama: bool=false) -> void:
    if speed_label==null or not state.get("valid",false):
        return
    var v: Vector3=state["velocity"]
    # Ground-plane speed, not wheel spin or an invented OEM gauge response.
    speed_label.text="%d"%roundi(Vector2(v.x,v.z).length()*3.6)
    var gear:=int(state["gear"])
    gear_label.text="N" if gear==0 else str(gear)
    var rpm:=float(state["rpm"])
    rpm_label.text="%d RPM  |  %.1f° lean"%[roundi(rpm),rad_to_deg(float(state["lean_rad"]))]
    rpm_bar.max_value=12000.0 if state.get("road_dynamics",false) else 1050.0*60.0/TAU
    rpm_bar.value=rpm
    detail.text="Trip %.2f km  |  clutch %.0f%%"%[trip_m/1000,100*float(state["clutch"])]
    status.text=("%s · %s · %s"%["RIDE" if running else "PAUSED","assist" if assist else "raw","keyboard" if keyboard_riding else ("progressive" if progressive else "binary")])
    var powertrain: String="provisional Zontes map" if state.get("powertrain_candidate",false) else "synthetic powertrain"
    var electrical: Dictionary=state.get("electrical_candidate",{})
    if not electrical.is_empty():
        status.text+=" | "+("ENGINE ON" if electrical.get("engine_running",false) else "CRANKING" if electrical.get("starter_active",false) else "ENGINE OFF")
        if electrical.get("starter_interlocked",false):
            status.text+=" · starter blocked"
    var feet: Array=state.get("foot_support_candidate",[])
    if feet.size()==2:
        status.text+=" | feet %.0f/%.0f N"%[float(feet[0].get("normal_n",0.0)),float(feet[1].get("normal_n",0.0))]
    warning.text="BR-01 DEVELOPMENT PREVIEW\n%s | %s\nTemporary bike • %s%s"%[camera_mode,"visual terrain (unverified)" if terrain else "road only",powertrain,"\n"+notice if not notice.is_empty() else ""]
    if c04:
        var collider_status: String="Structure collision enabled" if structures else "Scenery preview"
        var glance_help: String=" | ←/→ look" if panorama else ""
        warning.text="C04 DEVELOPMENT PREVIEW\n%s | unified ground\n%s%s%s"%[camera_mode,collider_status,glance_help,"\n"+notice if not notice.is_empty() else ""]

func set_instruments_visible(value: bool) -> void:
    if instruments!=null:
        instruments.visible=value

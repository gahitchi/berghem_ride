# SPDX-License-Identifier: GPL-3.0-only
extends Control
var keyboard_riding := false
## Free-ride presentation only. The native scene owns all simulation state.
signal resume_requested
signal restart_requested
signal quit_requested
var title_label: Label
var message_label: Label
var resume_button: Button
var restart_button: Button
var quit_button: Button
var controls_label: Label
var controls_button: Button

func _ready() -> void:
    mouse_filter=Control.MOUSE_FILTER_STOP
    var shade:=ColorRect.new()
    shade.color=Color(.025,.035,.045,.79)
    shade.mouse_filter=Control.MOUSE_FILTER_IGNORE
    add_child(shade)
    shade.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    var center:=CenterContainer.new()
    center.mouse_filter=Control.MOUSE_FILTER_IGNORE
    add_child(center)
    center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    var panel:=PanelContainer.new()
    panel.custom_minimum_size=Vector2(350,0)
    var style:=StyleBoxFlat.new()
    style.bg_color=Color(.065,.085,.11,.98)
    style.set_corner_radius_all(10)
    style.content_margin_left=22
    style.content_margin_right=22
    style.content_margin_top=18
    style.content_margin_bottom=18
    panel.add_theme_stylebox_override("panel",style)
    center.add_child(panel)
    var stack:=VBoxContainer.new()
    stack.add_theme_constant_override("separation",8)
    panel.add_child(stack)
    var brand:=Label.new()
    brand.text="BERGAMORIDE  /  FREE RIDE"
    brand.add_theme_font_size_override("font_size",14)
    brand.add_theme_color_override("font_color",Color(.79,.83,.88))
    stack.add_child(brand)
    title_label=Label.new()
    title_label.add_theme_font_size_override("font_size",28)
    stack.add_child(title_label)
    message_label=Label.new()
    message_label.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    message_label.custom_minimum_size=Vector2(306,0)
    stack.add_child(message_label)
    resume_button=_button(stack,"Ride / resume  [P]")
    resume_button.pressed.connect(func():resume_requested.emit())
    restart_button=_button(stack,"Restart at spawn  [R]")
    restart_button.pressed.connect(func():restart_requested.emit())
    controls_button=_button(stack,"Show riding controls")
    controls_button.pressed.connect(_toggle_controls)
    controls_label=Label.new()
    controls_label.text="Y  Hold starter in neutral after startup lights\nE  First gear, clutch disengaged\nV  Engage clutch  |  C  Disengage\nW  Throttle  |  A/D  Steer\nS/X  Front/rear brake  |  F/G  Feet\nTab  Camera  |  Esc  Pause"
    if keyboard_riding:
        controls_label.text="Y  Start in neutral, then E for first\nV/C  Engage/disengage clutch; release to hold\nSpace  Hold clutch lever  |  Q/E  Shift\nW  Throttle  |  Shift+W  Fine throttle\nA/D  Steer  |  S/X  Front/rear brake\nF/G  Feet  |  Tab  Camera  |  Esc  Pause"
    controls_label.add_theme_font_size_override("font_size",13)
    stack.add_child(controls_label)
    controls_label.hide()
    quit_button=_button(stack,"Exit game")
    quit_button.pressed.connect(func():quit_requested.emit())
    show_state("Free ride","Experimental world; not a qualified release.",false,true)

func _button(parent: Control,caption: String) -> Button:
    var button:=Button.new()
    button.text=caption
    button.custom_minimum_size=Vector2(0,34)
    # Do not let focused buttons consume driving keys after resuming.
    button.focus_mode=Control.FOCUS_NONE
    parent.add_child(button)
    return button

func _toggle_controls() -> void:
    controls_label.visible=not controls_label.visible
    controls_button.text="Hide riding controls" if controls_label.visible else "Show riding controls"

func show_state(heading: String,message: String,can_resume: bool,can_restart: bool) -> void:
    title_label.text=heading
    message_label.text=message
    resume_button.disabled=not can_resume
    restart_button.disabled=not can_restart

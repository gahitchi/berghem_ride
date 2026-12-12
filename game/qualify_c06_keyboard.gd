# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree
const Shaper=preload("res://keyboard_ride_input.gd")
var scene
var checks: Array[String]=[]

func _initialize() -> void:
    call_deferred("_run")

func hold(code: Key,on: bool) -> void:
    var e:=InputEventKey.new()
    e.keycode=code
    e.physical_keycode=code
    e.pressed=on
    Input.parse_input_event(e)
    Input.flush_buffered_events()

func tap(code: Key) -> void:
    var e:=InputEventKey.new()
    e.physical_keycode=code
    e.pressed=true
    scene._unhandled_key_input(e)

func check(ok: bool,name: String) -> bool:
    if ok:
        checks.append(name)
        return true
    push_error("C06 keyboard: "+name)
    if is_instance_valid(scene):
        scene.set_physics_process(false)
        scene.running=false
    for k in [KEY_A,KEY_D,KEY_W,KEY_S,KEY_X,KEY_SHIFT]:
        hold(k,false)
    quit(1)
    return false

func near(a: float,b: float) -> bool:
    return absf(a-b)<1e-6

func step() -> bool:
    var tick: int=scene.state["tick"]
    scene._physics_process(1.0/60.0)
    return not scene.failed and int(scene.state["tick"])==tick+4

func accepted(steer: float,gas: float,front: float=0.0,rear: float=0.0) -> bool:
    var c: Dictionary=scene.state.get("accepted_controls",{})
    return near(float(c.get("steer",99)),steer) and near(float(c.get("throttle",99)),gas) and near(float(c.get("front_brake",99)),front) and near(float(c.get("rear_brake",99)),rear)

func _run() -> void:
    var a=Shaper.new()
    var b=Shaper.new()
    for i in range(60):
        a.advance(true,false,true,false,1)
    for i in range(15):
        b.advance(true,false,true,false,4)
    if not check(near(a.steer,b.steer) and near(a.throttle,b.throttle) and near(a.steer,1.0) and near(a.throttle,.5),"fixed_simulation_time_rise"):return
    a.advance(false,true,true,true,60)
    if not check(near(a.steer,0.) and near(a.throttle,.35),"continuous_reversal_precision"):return
    a.advance(false,true,true,true,60)
    if not check(near(a.steer,-1.) and near(a.throttle,.35),"full_reverse_precision"):return
    a.advance(true,true,false,false,60)
    if not check(near(a.steer,0.) and near(a.throttle,0.),"opposed_keys_recenter_release"):return
    var args:=OS.get_cmdline_user_args()
    if not check(args.size()==4 and args[1]=="8" and args[2]=="--lean-assist" and args[3]=="--progressive-keyboard","invocation"):return
    var packed:=load("res://jolt_bike_viewer.tscn") as PackedScene
    if not check(packed!=null,"scene_load"):return
    scene=packed.instantiate()
    root.add_child(scene)
    scene.set_process(false)
    scene.set_physics_process(false)
    scene.notification(Node.NOTIFICATION_APPLICATION_FOCUS_IN)
    if not check(not scene.failed and scene.progressive_keyboard and not scene.running,"opt_in"):return
    scene.request_resume()
    hold(KEY_A,true)
    hold(KEY_W,true)
    if not check(step() and accepted(4./60.,2./60.),"progressive_native_command"):return
    tap(KEY_F9)
    if not check(scene.progressive_keyboard,"mode_locked_while_riding"):return
    hold(KEY_S,true)
    hold(KEY_X,true)
    if not check(step() and accepted(8./60.,4./60.,1.,1.),"brakes_immediate"):return
    hold(KEY_S,false)
    hold(KEY_X,false)
    scene.request_pause()
    var paused_tick: int=scene.state["tick"]
    scene._physics_process(1./60.)
    if not check(int(scene.state["tick"])==paused_tick and near(scene.keyboard_input.steer,0.) and near(scene.keyboard_input.throttle,0.),"pause_clears_input"):return
    hold(KEY_A,false)
    hold(KEY_W,false)
    scene.request_resume()
    if not check(step() and accepted(0.,0.),"resume_no_latched_commands"):return
    hold(KEY_W,true)
    hold(KEY_SHIFT,true)
    for i in range(12):
        if not check(step(),"precision_step_%d"%i):return
    if not check(accepted(0.,.35),"precision_cap_native"):return
    scene.notification(Node.NOTIFICATION_APPLICATION_FOCUS_OUT)
    if not check(not scene.running and near(scene.keyboard_input.throttle,0.),"focus_loss_clears_input"):return
    hold(KEY_W,false)
    hold(KEY_SHIFT,false)
    scene.notification(Node.NOTIFICATION_APPLICATION_FOCUS_IN)
    scene.request_restart()
    if not check(scene.progressive_keyboard and int(scene.state["tick"])==0 and near(scene.keyboard_input.throttle,0.),"reset_preserves_mode"):return
    tap(KEY_F9)
    scene.request_resume()
    hold(KEY_A,true)
    hold(KEY_W,true)
    if not check(not scene.progressive_keyboard and step() and accepted(1.,1.),"binary_rollback"):return
    hold(KEY_A,false)
    hold(KEY_W,false)
    scene.free()
    print(JSON.stringify({"scope":"c06_keyboard_input","passed":true,"checks":checks,"real_keyboard_verified":false,"gameplay_verified":false}))
    quit(0)

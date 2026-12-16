# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree

const Actuators = preload("res://ride_actuators.gd")
const STEP = 1.0/60.0
const NATIVE_TICKS = 4
var failures := PackedStringArray()

func _initialize() -> void:
    call_deferred("_run")

func _require(condition: bool, test_name: String) -> void:
    if not condition:
        failures.append(test_name)
        push_error(test_name)

func _run() -> void:
    var args:=OS.get_cmdline_user_args()
    if args.size()!=2:
        push_error("Supply the flat and slope test BRMESH paths")
        quit(2)
        return
    _rates()
    _maneuver(args[0],2.0,"slow-turn",false,3.8)
    _maneuver(args[0],6.0,"connected-turn",false,3.2)
    _maneuver(args[0],17.0,"direction-change",true,4.0)
    _departure(args[0],false)
    _departure(args[1],true)
    print("C04_RIDE_CONTROLS " + JSON.stringify({"passed":failures.is_empty(),"failures":failures}))
    quit(0 if failures.is_empty() else 1)

func _rates() -> void:
    var input:=Actuators.new()
    input.rates["throttle"]=Vector2(2.0,4.0)
    input.rates["front_brake"]=Vector2(3.0,5.0)
    input.rates["rear_brake"]=Vector2(4.0,7.0)
    input.rates["steering"]=Vector2(2.0,8.0)
    input.advance({"left":true,"throttle":true,"front":true,"rear":true},.1)
    _require(is_equal_approx(input.throttle,.2) and is_equal_approx(input.front,.3)
             and is_equal_approx(input.rear,.4) and is_equal_approx(input.steer,.2),"Independent application rates")
    input.advance({"right":true},.05)
    _require(is_zero_approx(input.throttle) and is_equal_approx(input.front,.05)
             and is_equal_approx(input.rear,.05) and is_equal_approx(input.steer,-.05),"Independent release and neutral crossing")
    input.reset()
    input.advance({"engage":true},.55)
    var bite:=input.clutch
    input.advance({},.3)
    _require(.19<bite and bite<.67 and is_equal_approx(input.clutch,bite),"Released clutch keys retain the bite point")
    input.advance({"lever":true},.3)
    _require(is_zero_approx(input.clutch),"Space disengages the clutch")
    input.advance({},.8)
    _require(is_equal_approx(input.clutch,bite),"Space restores the prior lever setting through the ramp")
    _require(input.set_analogue(Vector4(-.31,.27,.11,.08),.44),"Analogue input accepted")
    input.advance({"left":true,"front":true},STEP)
    _require(Vector4(input.steer,input.throttle,input.front,input.rear).is_equal_approx(Vector4(-.31,.27,.11,.08))
             and is_equal_approx(input.clutch,.44),"Analogue sample reaches actuators directly")
    _require(not input.set_analogue(Vector4(2.0,0.0,0.0,0.0),.5),"Reject out-of-range analogue steering")

func _load(path: String,speed: float) -> BRJoltBike:
    var bytes:=FileAccess.get_file_as_bytes(path)
    var hash:=HashingContext.new()
    hash.start(HashingContext.HASH_SHA256)
    hash.update(bytes)
    var rig:=BRJoltBike.new()
    if not rig.load_road_preview(bytes,hash.finish().hex_encode(),speed,true,0.,0.,0.,1.,true,.010,true,true,true):
        _require(false,"Load physical ride-controls fixture")
        return null
    return rig

func _maneuver(path: String,speed: float,label: String,reverse: bool,duration: float) -> void:
    var rig:=_load(path,speed)
    if rig==null:
        return
    var state:=rig.snapshot()
    var controls:=Actuators.new()
    var peak_left:=0.0
    var peak_right:=0.0
    var reverse_angle:=0.0
    var clearance:=0.0
    var grounded:=0
    var lateral:=0.0
    var ticks:=int(duration/STEP)
    for i in range(ticks):
        var changing:=reverse and i>=110
        var commanded:=i<110 or reverse
        controls.advance({"left":commanded and not changing,"right":changing},STEP)
        if not rig.step_ticks(state["tick"],NATIVE_TICKS,controls.steer,0.0,0.0,0.0,0,0.0):
            _require(false,label+" native integration")
            return
        state=rig.snapshot()
        var lean: float=state["lean_rad"]
        peak_left=maxf(peak_left,lean)
        peak_right=minf(peak_right,lean)
        if i<32:
            reverse_angle=minf(reverse_angle,state["wheels"][0]["steer_rad"])
        grounded+=int(state["wheels"][0]["contact"] and state["wheels"][1]["contact"])
        var position: Vector3=state["chassis"]["position"]
        clearance=maxf(clearance,position.x)
        lateral=maxf(lateral,absf(state["lateral_acceleration_m_s2"]))
    _require(grounded>=ticks-2 and clearance>1.0,label+" supported turning trajectory")
    _require(peak_left>(.065 if speed<3.0 else .19),label+" left bank")
    if reverse:
        _require(peak_right<-.19 and reverse_angle<-.0006,label+" countersteer and opposite bank")
    print("C04_MANEUVRE " + JSON.stringify({"case":label,"input_speed_m_s":speed,
          "left_deg":rad_to_deg(peak_left),"right_deg":rad_to_deg(peak_right),
          "countersteer_deg":rad_to_deg(reverse_angle),"peak_lateral_m_s2":lateral,
          "both_supported_batches":grounded,"batches":ticks,"max_lateral_position_m":clearance}))

func _departure(path: String,uphill: bool) -> void:
    var rig:=_load(path,0.0)
    if rig==null:
        return
    var state:=rig.snapshot()
    var controls:=Actuators.new()
    var name:="16% uphill" if uphill else "flat"
    var max_speed:=0.0
    var min_position:=0.0
    var departure:=0.0
    var pre_brake_speed:=0.0
    var max_brake_delta:=0.0
    var gear:=0
    for i in range(520):
        var t:=i*STEP
        var braking:=t<2.9 or t>=7.0
        var lever:=t>=5.2 and t<5.68 and not uphill
        var launch:=t>=2.45 and t<7.0
        var previous:=controls.front
        controls.advance({"throttle":launch and not lever,"fine":t<4.2 or uphill,
                          "engage":launch and not lever,
                          "lever":lever,"front":braking and (t<2.52 or t>=7.0),
                          "rear":braking,"disengage":t>=7.0},STEP)
        if i==132:
            gear=1
        if lever and controls.clutch==0.0:
            gear=2
        if not rig.step_ticks(state["tick"],NATIVE_TICKS,0.0,controls.throttle,controls.front,
                              controls.rear,gear,controls.clutch,true,true,t<2.0):
            _require(false,name+" native clutch and shift acceptance")
            return
        state=rig.snapshot()
        var p: Vector3=state["chassis"]["position"]
        var v: Vector3=state["velocity"]
        var speed:=Vector2(v.x,v.z).length()
        max_speed=maxf(max_speed,speed)
        min_position=minf(min_position,p.z-.6775)
        if i==419:
            departure=p.z-.6775
            pre_brake_speed=speed
        if t>=7.0:
            max_brake_delta=maxf(max_brake_delta,controls.front-previous)
    var ending: Vector3=state["velocity"]
    _require(departure>3.0 and pre_brake_speed>.85 and min_position>-.6,name+" positively driven departure")
    _require(ending.length()<.23 and max_brake_delta<.04,name+" progressive braking to rest")
    if not uphill:
        _require(gear==2 and int(state["gear"])==2 and state["electrical_candidate"]["engine_running"],name+" accepted gear change")
    print("C04_DEPARTURE " + JSON.stringify({"case":name,"distance_at_brake_m":departure,
          "rollback_m":-min_position,"peak_speed_m_s":max_speed,"before_braking_m_s":pre_brake_speed,
          "final_velocity_m_s":ending.length(),"first_to_final_gear":gear,"maximum_brake_step":max_brake_delta}))

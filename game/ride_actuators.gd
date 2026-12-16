# SPDX-License-Identifier: GPL-3.0-only
extends RefCounted

# Per-second actuator slew rates. The input mapping knows nothing about
# speed, tyres, a selected assist, or the simulation's internal forces.
const DEFAULTS = {
    "steering": Vector2(2.0, 3.8),
    "throttle": Vector2(1.7, 4.0),
    "front_brake": Vector2(2.25, 4.6),
    "rear_brake": Vector2(2.6, 5.2),
    "clutch": Vector2(1.65, 4.8)
}
const SETTINGS = "user://ride-controls.cfg"
const TRIM_THROTTLE = .36

var rates: Dictionary = DEFAULTS.duplicate()
var steer := 0.0
var throttle := 0.0
var front := 0.0
var rear := 0.0
var clutch := 0.0
var clutch_latch := 0.0
var analogue: Variant = null

func load_settings(path: String = SETTINGS) -> Error:
    var config := ConfigFile.new()
    var result := config.load(path)
    if result == ERR_FILE_NOT_FOUND:
        return OK
    if result != OK:
        return result
    var revised := DEFAULTS.duplicate()
    for channel in DEFAULTS:
        var fallback: Vector2 = DEFAULTS[channel]
        var application: Variant=config.get_value(channel,"apply",fallback.x)
        var release: Variant=config.get_value(channel,"release",fallback.y)
        if typeof(application) not in [TYPE_FLOAT,TYPE_INT] or typeof(release) not in [TYPE_FLOAT,TYPE_INT]:
            return ERR_INVALID_DATA
        var both := Vector2(float(application),float(release))
        if not both.is_finite() or minf(both.x,both.y)<.05 or maxf(both.x,both.y)>30.0:
            return ERR_INVALID_DATA
        revised[channel]=both
    rates=revised
    return OK

func set_analogue(values: Vector4,engagement: float) -> bool:
    # Steering is signed. Throttle and brakes are unipolar. An analogue
    # device supplies the actuator position directly after its own deadzone.
    if not values.is_finite() or absf(values.x)>1.0 or not is_finite(engagement):
        return false
    for v in [values.y, values.z, values.w, engagement]:
        if v<0.0 or v>1.0:
            return false
    analogue=[values,engagement]
    return true

func clear_analogue() -> void:
    analogue=null

func clear_transient() -> void:
    steer=0.0
    throttle=0.0
    front=0.0
    rear=0.0
    clear_analogue()

func reset() -> void:
    clear_transient()
    clutch=0.0
    clutch_latch=0.0

func advance(keys: Dictionary,dt: float) -> void:
    if analogue!=null:
        var axes: Vector4=analogue[0]
        steer=axes.x
        throttle=axes.y
        front=axes.z
        rear=axes.w
        clutch=analogue[1]
        clutch_latch=clutch
        return
    var target: float=float(keys.get("left",false))-float(keys.get("right",false))
    var steering_rate: Vector2=rates["steering"]
    if steer*target<0.0:
        var neutral_time:=absf(steer)/steering_rate.y
        steer=move_toward(steer,0.0,steering_rate.y*dt)
        if neutral_time<dt:
            steer=move_toward(0.0,target,steering_rate.x*(dt-neutral_time))
    else:
        steer=move_toward(steer,target,(steering_rate.y if target==0.0 else steering_rate.x)*dt)
    var limit:=TRIM_THROTTLE if keys.get("fine",false) else 1.0
    throttle=_slew(throttle,limit if keys.get("throttle",false) else 0.0,rates["throttle"],dt)
    front=_slew(front,float(keys.get("front",false)),rates["front_brake"],dt)
    rear=_slew(rear,float(keys.get("rear",false)),rates["rear_brake"],dt)
    var pulling: bool=keys.get("lever",false)
    if not pulling:
        if keys.get("disengage",false):
            clutch_latch=_clutch_move(clutch_latch,0.0,dt)
        elif keys.get("engage",false):
            clutch_latch=_clutch_move(clutch_latch,1.0,dt)
    if pulling:
        clutch=_slew(clutch,0.0,rates["clutch"],dt)
    elif absf(clutch-clutch_latch)>1.0e-6:
        clutch=_clutch_move(clutch,clutch_latch,dt)

func _clutch_move(value: float,target: float,dt: float) -> float:
    var speed: Vector2=rates["clutch"]
    var applying:=target>value
    var rate:=speed.x if applying else speed.y
    # Retain short feathering taps in the bite zone. Travel through free play
    # more quickly. Piecewise advancement keeps behaviour time-step independent.
    var boundaries: Array=[.19,.67,target] if applying else [.67,.19,target]
    for boundary in boundaries:
        if (applying and (boundary<=value or boundary>target)) or (not applying and (boundary>=value or boundary<target)):
            continue
        var mid: float=(value+boundary)*.5
        var segment_rate:=rate*.27 if .19<mid and mid<.67 else rate
        var elapsed:=absf(boundary-value)/segment_rate
        value=move_toward(value,boundary,segment_rate*dt)
        dt-=elapsed
        if dt<=0.0:
            return value
    return value

func _slew(value: float,target: float,speed: Vector2,dt: float) -> float:
    return move_toward(value,target,(speed.x if target>value else speed.y)*dt)

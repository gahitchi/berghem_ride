# SPDX-License-Identifier: GPL-3.0-only
extends SceneTree

const Actuators = preload("res://ride_actuators.gd")
const STEP := 1.0 / 60.0
const NATIVE_TICKS := 4

var flat: PackedByteArray
var straight: PackedByteArray
var slope: PackedByteArray
var bumps: PackedByteArray
var response02 := false
var physics03 := false
var advanced := false
var output: FileAccess
var failed := false

func _initialize() -> void:
    call_deferred("_run")

func _run() -> void:
    var args := OS.get_cmdline_user_args()
    if args.size() not in [5, 6] or args[3] not in ["castle", "candidate", "response02", "physics03"]:
        push_error("Supply flat, slope, straight, castle/candidate/response02/physics03, JSONL and optional bump mesh")
        quit(2)
        return
    flat = FileAccess.get_file_as_bytes(args[0])
    slope = FileAccess.get_file_as_bytes(args[1])
    straight = FileAccess.get_file_as_bytes(args[2])
    advanced = args[3] != "castle"
    physics03 = args[3] == "physics03"
    response02 = physics03 or args[3] == "response02"
    if args.size() == 6:
        bumps = FileAccess.get_file_as_bytes(args[5])
        if bumps.is_empty() or not advanced:
            quit(2)
            return
    output = FileAccess.open(args[4], FileAccess.WRITE)
    if output == null:
        quit(2)
        return
    _scenario("neutral", 0.0, 15.0)
    _scenario("stall_restart", 0.0, 9.0)
    _scenario("gears", 0.0, 50.0)
    _scenario("flat_start", 0.0, 9.0)
    _scenario("hill_start", 0.0, 9.0)
    _scenario("tight_turn", 2.4, 5.0)
    _scenario("hold_30", 30.0 / 3.6, 6.0)
    _scenario("hold_50", 50.0 / 3.6, 6.0)
    _scenario("hold_70", 70.0 / 3.6, 6.0)
    _scenario("radius_30", 30.0 / 3.6, 12.0)
    _scenario("radius_50", 50.0 / 3.6, 10.0)
    _scenario("radius_70", 70.0 / 3.6, 9.0)
    _scenario("turn_in", 62.0 / 3.6, 5.0)
    _scenario("slalom", 62.0 / 3.6, 7.0)
    _scenario("corner_brake", 62.0 / 3.6, 6.0)
    if not bumps.is_empty():
        for label in ["stop_front", "stop_rear", "stop_both"]:
            _scenario(label, 50.0 / 3.6, 9.0)
        _scenario("bumps", 40.0 / 3.6, 4.0)
        _scenario("roll_on", 0.0, 12.0)
        _scenario("tap_100", 62.0 / 3.6, 3.0)
        _scenario("pulse_turn", 62.0 / 3.6, 5.0)
        _scenario("pulse_power", 0.0, 11.0)
        if physics03:
            _scenario("rear_lock", 62.0 / 3.6, 5.0)
            _scenario("stop_low_grip", 50.0 / 3.6, 9.0)
            _scenario("soft_front", 40.0 / 3.6, 4.0)
    output.close()
    quit(1 if failed else 0)

func _scenario(label: String, speed: float, duration: float) -> void:
    var bytes := slope if label == "hill_start" else (straight if label == "gears" else flat)
    if label in ["bumps", "soft_front"]:
        bytes = bumps
    var hash := HashingContext.new()
    hash.start(HashingContext.HASH_SHA256)
    hash.update(bytes)
    var params: Array = [bytes, hash.finish().hex_encode(), speed, true, 0.0, 0.0, 0.0, 1.0,
        true, 0.01, true, true, true]
    if label == "rear_lock":
        params[10] = false
    if advanced:
        params.append(true)
    if response02:
        params.append(true)
    if physics03:
        params.append(true)
    var rig := BRJoltBike.new()
    if not rig.callv("load_road_preview", params):
        failed = true
        push_error(label + " load rejected")
        return
    if (label == "stop_low_grip" and not rig.configure_contact(250.,250.,.55)) or (label == "soft_front" and not rig.configure_contact(175.,250.,1.)):
        failed = true
        push_error("Rejected test contact conditions")
        return
    var input := Actuators.new()
    var state := rig.snapshot()
    if state.get("response02", false) != response02 or state.get("physics03", false) != physics03:
        failed = true
        push_error("Wrong native handling profile")
        return
    var gear := 0
    var shift_end := 0.0
    var next_gear := 1
    var curvature := 0.0
    var prior_heading := 0.0
    var circle := label.begins_with("radius_")
    for i in range(roundi(duration / STEP)):
        var t := i * STEP
        var keys := {}
        var starter := false
        if label == "neutral":
            starter = t < 2.0
            keys["throttle"] = (2.5 <= t and t < 3.3) or (6.0 <= t and t < 11.0)
        elif label == "stall_restart":
            starter = t < 2.0 or t >= 6.3
            if t >= 2.2:
                gear = 1
            keys["front"] = true
            keys["rear"] = true
            keys["engage"] = t >= 2.7 and t < 6.0
            keys["lever"] = t >= 6.0
        elif label == "rear_lock":
            keys["rear"] = t >= 1.0 and t < 2.0
        elif label.begins_with("stop_"):
            keys["front"] = t >= 1.0 and label != "stop_rear"
            keys["rear"] = t >= 1.0 and label != "stop_front"
        elif label in ["bumps", "soft_front"]:
            pass # Coast with open clutch.
        elif label == "tap_100":
            keys["left"] = i >= 60 and i < 66
        elif label == "pulse_turn":
            keys["left"] = i >= 60 and i < 180 and i % 12 < 6
        elif label in ["gears", "flat_start", "hill_start", "roll_on", "pulse_power"]:
            starter = t < 2.0
            if t >= 2.2 and gear == 0:
                gear = 1
                next_gear = 2
            keys["rear"] = t < (3.3 if label == "hill_start" else 2.55)
            keys["front"] = t < 2.4
            keys["throttle"] = t >= 2.5
            keys["engage"] = t >= 2.7
            keys["fine"] = t < 4.65 and label != "hill_start"
            if label == "hill_start":
                keys["fine"] = true
            if label == "roll_on":
                keys["fine"] = t < 7.0
                keys["throttle"] = t >= 2.5 and t < 9.0
            if label == "pulse_power" and i >= 360:
                keys["throttle"] = i < 540 and i % 12 < 6
            if label == "gears":
                if next_gear <= 6 and shift_end == 0.0 and float(state["rpm"]) > 8050.0 and input.clutch > 0.98:
                    shift_end = t + 0.39
                if shift_end > 0.0:
                    keys["lever"] = t < shift_end
                    keys["throttle"] = t >= shift_end
                    if gear < next_gear and input.clutch == 0.0:
                        gear = next_gear
                    if t >= shift_end:
                        next_gear += 1
                        shift_end = 0.0
                if t >= 34.0:
                    keys["throttle"] = false
                    keys["lever"] = t >= 39.0
        elif label == "turn_in":
            keys["left"] = t >= 1.0 and t < 1.22
        elif label == "slalom":
            keys["left"] = (t >= 1.0 and t < 2.05) or (t >= 3.3 and t < 4.45)
            keys["right"] = (t >= 2.05 and t < 3.3) or (t >= 4.45 and t < 5.5)
        else:
            keys["left"] = t >= 1.0 and t < 4.25
            if label == "corner_brake":
                keys["front"] = t >= 2.1 and t < 2.42
                keys["rear"] = t >= 2.1 and t < 2.36
        if circle:
            var rotation: Quaternion = state["chassis"]["rotation"]
            var heading := atan2((rotation * Vector3.BACK).x, (rotation * Vector3.BACK).z)
            var velocity: Vector3 = state["velocity"]
            var pace := Vector2(velocity.x, velocity.z).length()
            curvature = lerpf(curvature, angle_difference(prior_heading, heading) / (STEP * maxf(2.0, pace)), 0.08)
            prior_heading = heading
            var request := atan(pace * pace / (43.0 * 9.81)) / 0.70
            var steer := clampf(request + (1.0 / 43.0 - curvature) * 13.0, 0.0, 1.0) if t >= 1.0 else 0.0
            input.set_analogue(Vector4(steer, 0.0, 0.0, 0.0), 0.0)
        input.advance_road(keys, STEP, state)
        if label == "gears" and absf(state["chassis"]["position"].x) > 0.5:
            # Keep the instrumented acceleration pass on a straight line as a
            # rider would. The digital steering cases need no path feedback.
            var rotation: Quaternion = state["chassis"]["rotation"]
            var steer_direction: Vector3 = rotation * Vector3.BACK
            var heading := atan2(steer_direction.x, steer_direction.z)
            input.steer = clampf(-0.65 * heading - 0.022 * state["chassis"]["position"].x, -0.22, 0.22)
        if not rig.step_ticks(state["tick"], NATIVE_TICKS, input.steer, input.throttle, input.front,
                input.rear, gear, input.clutch, true, true, starter):
            failed = true
            push_error(label + " rejected step at " + str(t))
            return
        var prior := state
        state = rig.snapshot()
        _record(label, t + STEP, keys, input, state, prior)
        if label == "gears" and absf(state["chassis"]["position"].z) > 1950.0:
            failed = true
            push_error("Acceleration fixture outside its ground bounds")
            return

func _record(label: String, t: float, keys: Dictionary, input: RefCounted, state: Dictionary, prior: Dictionary) -> void:
    var v: Vector3 = state["velocity"]
    var pose: Dictionary = state["chassis"]
    var q: Quaternion = pose["rotation"]
    var p: Vector3 = pose["position"]
    var old_q: Quaternion = prior["chassis"]["rotation"]
    var heading := atan2((q * Vector3.BACK).x, (q * Vector3.BACK).z)
    var old_heading := atan2((old_q * Vector3.BACK).x, (old_q * Vector3.BACK).z)
    var wheels := []
    for wheel: Dictionary in state["wheels"]:
        wheels.append([
            wheel["contact"], wheel["steer_rad"], wheel["spin_rad_s"], wheel["suspension_m"],
            wheel["normal_lambda_nms"] * 240.0, _force(wheel, "longitudinal_lambda_nms"),
            _force(wheel, "lateral_lambda_nms"), wheel.get("longitudinal_slip"), wheel.get("slip_angle_rad")])
    var row := {
        "case":label, "t":t, "keys":keys, "command":[input.steer, input.throttle, input.front, input.rear, input.clutch], "gear":state["gear"],
        "speed":Vector2(v.x,v.z).length(), "xz":[p.x,p.z], "yaw":heading,
        "roll":state["lean_rad"], "roll_rate": -state["angular_velocity"].dot(q * Vector3.BACK) if advanced else (float(state["lean_rad"]) - float(prior["lean_rad"])) / STEP,
        "yaw_rate": angle_difference(old_heading, heading) / STEP,
        "request":state["requested_lean_rad"], "rpm":state["rpm"], "firing":state["electrical_candidate"]["engine_running"],
        "wheels":wheels, "steering_torque":state.get("steering_torque_nm") if advanced else null,
        "crank":state.get("crank") if advanced else null}
    if not bumps.is_empty():
        row["vy"] = v.y
        row["brakes"] = []
        for axle: Dictionary in state["chassis_candidate"]["axles"]:
            row["brakes"].append([axle["brake_applied"], axle["braking_slip"], axle["abs_intervening"]])
    if physics03:
        row["tyres"] = []
        for wheel: Dictionary in state["wheels"]:
            var tyre: Dictionary = wheel["tyre"].duplicate()
            tyre.erase("point")
            tyre.erase("normal")
            row["tyres"].append(tyre)
    output.store_line(JSON.stringify(row))

func _force(wheel: Dictionary, key: String) -> Variant:
    return float(wheel[key]) * 240.0 if wheel.has(key) else null

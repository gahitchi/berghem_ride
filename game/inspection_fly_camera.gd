# SPDX-License-Identifier: GPL-3.0-only
extends RefCounted
# Editor-style inspection only; no rider control, collision or source edits.
const MIN_SPEED:=2.0
const MAX_SPEED:=160.0
const MOUSE_RAD_PER_PIXEL:=0.003
var speed_m_s:=25.0
var yaw:=0.0
var pitch:=-PI/4.0

func set_angles(y: float,p: float) -> void:
    yaw=wrapf(y,-PI,PI)
    pitch=clampf(p,-deg_to_rad(89.0),deg_to_rad(89.0))

func look(relative: Vector2) -> void:
    set_angles(yaw-relative.x*MOUSE_RAD_PER_PIXEL,pitch-relative.y*MOUSE_RAD_PER_PIXEL)

func scale_speed(steps: float) -> void:
    speed_m_s=clampf(speed_m_s*pow(1.25,steps),MIN_SPEED,MAX_SPEED)

func orientation() -> Basis:
    return Basis.from_euler(Vector3(pitch,yaw,0.0),EULER_ORDER_YXZ)

func displacement(local: Vector3,delta: float,boost: bool=false,precision: bool=false) -> Vector3:
    # WASD follows the camera heading, Q/E remain world vertical.
    # Normalize diagonal input so it never travels faster.
    var intent:=local.limit_length(1.0)
    var horizontal:=orientation()*Vector3(intent.x,0.0,intent.z)
    var v: Vector3=horizontal+Vector3.UP*intent.y
    return v.limit_length(1.0)*speed_m_s*maxf(delta,0.0)*(3.0 if boost else (0.25 if precision else 1.0))

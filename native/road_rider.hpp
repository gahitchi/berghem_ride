// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <Jolt/Physics/Vehicle/MotorcycleController.h>

namespace br {
struct RiderMotion {
    double lean_request{},torso_offset{},lateral_acceleration{},steering_torque{};
};
struct CrankMotion {
    double plate{}, combustion_nm{}, losses_nm{}, clutch_nm{}, capacity_nm{}, ratio{}, clutch_slip_rad_s{};
    bool limiter{};
};

// Workshop-model estimates. The gearset, displacement and documented torque
// ceilings come from the separate Zontes evidence profile.
constexpr float road_crank_inertia = .015f;
constexpr float road_crank_safety_rpm = 12500.f;
constexpr float road_crank_map_end_rpm = 11000.f;
JPH::MotorcycleControllerSettings* make_road_rider_settings(bool dynamics,bool response02=false,bool articulated=false);
double prepare_road_crank(JPH::MotorcycleController& controller, double throttle, bool firing,
                          double electrical_torque, float dt);
CrankMotion road_crank_motion(const JPH::MotorcycleController& controller);
void set_road_rider_turn(JPH::MotorcycleController& controller,float intent,float brake_demand);
RiderMotion road_rider_motion(const JPH::MotorcycleController& controller);
}

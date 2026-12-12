// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "rider_feet.hpp"
namespace br::zontes_candidate {
// Reduced rider-leg support for the single-body road rig. These are
// provisional engineering parameters, not measured leg mechanics.
constexpr double foot_spring_n_m=14000.;
constexpr double foot_damping_ns_m=900.;
constexpr double foot_max_n=850.;
constexpr double foot_friction=.65;
constexpr double foot_tangent_ns_m=600.;
struct FootContact {
    double normal_n{},tangent_n{};
};
inline FootContact foot_contact(double compression_m,double normal_velocity_m_s,
    double tangent_speed_m_s,double deployment){
    if(!std::isfinite(compression_m)||!std::isfinite(normal_velocity_m_s)||
       !std::isfinite(tangent_speed_m_s)||tangent_speed_m_s<0||
       !std::isfinite(deployment)||deployment<0||deployment>1)
        throw std::invalid_argument("invalid foot contact");
    if(compression_m<=0||deployment<=0)return {};
    const double n=std::clamp(foot_spring_n_m*compression_m-foot_damping_ns_m*normal_velocity_m_s,
        0.,foot_max_n*deployment);
    return {n,std::min(foot_friction*n,foot_tangent_ns_m*tangent_speed_m_s)};
}
// Provisional automatic intent only; explicit feet remain subject to the
// existing speed/upright gate. Never use feet as a rolling drag brake.
inline bool automatic_foot_request(double speed,double previous_deployment,bool drive_intent){
    if(!std::isfinite(speed)||speed<0||!std::isfinite(previous_deployment)||
       previous_deployment<0||previous_deployment>1)
        throw std::invalid_argument("invalid automatic foot observation");
    return !drive_intent&&speed<(previous_deployment>0.?.55:.35);
}
struct RoadFootState {
    br::FootGate gate;
    bool surface_hit{};
    double compression_m{},normal_n{},tangent_n{};
    std::array<double,3> sole_local{};
};
}

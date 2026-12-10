// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "rider_posture.hpp"
#include <array>
namespace br {
// Synthetic four-axis leg, signed abduction outwards, pitch forward,
// knee flexion negative, ankle pitch forward. No measured rider anatomy.
struct FootJointSpec {
    double stowed,down,minimum,maximum,stiffness,damping,torque_limit;
};
inline constexpr std::array<FootJointSpec,4> foot_joint_specs{{
    {.12,.23,-.10,.50,160,20,65},
    {.75,.10,-.25,1.10,200,25,90},
    {-1.45,-.20,-1.65,-.04,160,20,75},
    {.70,.10,-.35,.95,70,8,35}
}};
inline constexpr double foot_deploy_speed_m_s=1.5,foot_retract_speed_m_s=2.5;
inline constexpr double foot_deploy_rate_s=3.;
struct FootGate {
    double deployment{};
    bool requested{},speed_blocked{},upright_blocked{};
};
inline FootGate advance_foot(double old,bool requested,double speed,bool upright,double dt){
    if(!std::isfinite(old)||old<0||old>1||!std::isfinite(speed)||speed<0||
       !std::isfinite(dt)||dt<=0||dt>.02)throw std::invalid_argument("invalid foot command");
    // Hysteresis: continue a deployment above the entry threshold only
    // while below the retraction threshold. No automatic ground pinning.
    const double limit=old>0?foot_retract_speed_m_s:foot_deploy_speed_m_s;
    const bool speed_blocked=speed>=limit;
    const double target=requested&&!speed_blocked&&upright?1.:0.;
    const double travel=foot_deploy_rate_s*dt;
    return {std::clamp(old+std::clamp(target-old,-travel,travel),0.,1.),
            requested,speed_blocked,!upright};
}
inline PostureResult evaluate_foot_joint(const FootJointSpec& p,double deployment,double angle,double rate){
    if(!std::isfinite(deployment)||deployment<0||deployment>1||
       !std::isfinite(angle)||std::abs(angle)>6.3||!std::isfinite(rate)||std::abs(rate)>200)
        throw std::invalid_argument("invalid leg joint observation");
    PostureResult o;
    o.command=deployment;o.target_rad=p.stowed+(p.down-p.stowed)*deployment;
    o.angle_rad=angle;o.rate_rad_s=rate;
    const double demand=p.stiffness*(o.target_rad-angle)-p.damping*rate;
    o.torque_nm=std::clamp(demand,-p.torque_limit,p.torque_limit);
    o.limited=o.torque_nm!=demand;o.power_w=o.torque_nm*rate;
    return o;
}
struct FootState {
    FootGate gate;
    bool ground_contact_candidate{};
    std::array<PostureResult,4> joints{};
};
}

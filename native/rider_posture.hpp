// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <algorithm>
#include <cmath>
#include <stdexcept>
namespace br {
// Relative joint posture, not world-space balancing or a Zontes measurement.
struct PostureAxis {
    double target_limit_rad, joint_limit_rad, stiffness_nm_rad, damping_nm_s, torque_limit_nm;
};
inline constexpr PostureAxis rider_roll_axis{.32,.42,180,24,65};
inline constexpr PostureAxis rider_pitch_axis{.40,.50,220,28,90};
struct PostureResult {
    double command{},target_rad{},angle_rad{},rate_rad_s{},torque_nm{},power_w{};
    bool limited{};
};
inline PostureResult evaluate_posture(const PostureAxis& p,double command,double angle,double rate){
    for(double x:{p.target_limit_rad,p.joint_limit_rad,p.stiffness_nm_rad,p.damping_nm_s,p.torque_limit_nm})
        if(!std::isfinite(x)||x<=0)throw std::invalid_argument("invalid posture parameters");
    if(p.target_limit_rad>=p.joint_limit_rad||p.joint_limit_rad>=1.57||
        !std::isfinite(command)||std::abs(command)>1||!std::isfinite(angle)||std::abs(angle)>3.15||
        !std::isfinite(rate)||std::abs(rate)>200)
        throw std::invalid_argument("invalid posture observation");
    PostureResult o;
    o.command=command;o.target_rad=p.target_limit_rad*command;o.angle_rad=angle;o.rate_rad_s=rate;
    const double demand=p.stiffness_nm_rad*(o.target_rad-angle)-p.damping_nm_s*rate;
    o.torque_nm=std::clamp(demand,-p.torque_limit_nm,p.torque_limit_nm);
    o.limited=o.torque_nm!=demand;
    o.power_w=o.torque_nm*rate;
    return o;
}
struct RiderPosture {
    PostureResult roll,pitch;
};
}

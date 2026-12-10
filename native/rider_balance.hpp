// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <algorithm>
#include <cmath>
#include <stdexcept>
namespace br {
// Synthetic steering-only rider candidate, not an identified Zontes controller.
// Signs: +turn, +lean, +steer all LEFT. Speed is signed forward m/s.
struct BalanceParameters {
    double wheelbase_m{1.4},gravity_m_s2{9.81},steering_axis_vertical{.90630778703665};
    double max_lean_rad{.48},max_target_steer_rad{.52},low_speed_steer_rad{.35};
    double blend_begin_m_s{1},blend_end_m_s{4},max_valid_lean_rad{.95};
    double lean_gain{1.8},roll_rate_gain_s{.22},steering_gain_nm_rad{32},steering_damping_nm_s{2.8};
    double max_torque_nm{12};
    void validate() const {
        for(double x:{wheelbase_m,gravity_m_s2,steering_axis_vertical,max_lean_rad,max_target_steer_rad,
            low_speed_steer_rad,blend_begin_m_s,blend_end_m_s,max_valid_lean_rad,lean_gain,
            roll_rate_gain_s,steering_gain_nm_rad,steering_damping_nm_s,max_torque_nm})
            if(!std::isfinite(x)||x<=0)throw std::invalid_argument("invalid balance parameters");
        if(steering_axis_vertical>1||blend_begin_m_s>=blend_end_m_s||max_lean_rad>=max_valid_lean_rad||
           max_valid_lean_rad>=1.57||max_target_steer_rad>=1.57||low_speed_steer_rad>max_target_steer_rad)
            throw std::invalid_argument("invalid balance envelope");
    }
};
struct BalanceInput {
    double turn{},speed_m_s{},lean_rad{},roll_rate_rad_s{},steer_rad{},steer_rate_rad_s{};
    bool both_loaded{},upright_frame{};
};
enum class BalanceGate {disabled,unsupported,reverse,fallen,low_speed,rolling};
inline const char* balance_gate_name(BalanceGate g){
    switch(g){
        case BalanceGate::disabled:return "disabled";
        case BalanceGate::unsupported:return "unsupported";
        case BalanceGate::reverse:return "reverse";
        case BalanceGate::fallen:return "fallen";
        case BalanceGate::low_speed:return "low_speed";
        case BalanceGate::rolling:return "rolling";
    }
    return "invalid";
}
struct BalanceResult {
    BalanceInput input;
    BalanceGate gate{BalanceGate::disabled};
    double blend{},target_lean_rad{},feedforward_steer_rad{},target_steer_rad{},torque_nm{};
    double unsaturated_torque_nm{},instantaneous_work_w{};
    bool torque_limited{};
};
// At speed, steer toward excessive lean to move support beneath the COM.
// To initiate a left lean from upright, negative (right) steering correction
// can exceed the positive feedforward. Countersteer emerges from the command,
// not a scripted orientation change. Low-speed blend is an angle request only.
inline BalanceResult evaluate_balance(const BalanceParameters& p,const BalanceInput& i){
    p.validate();
    for(double x:{i.turn,i.speed_m_s,i.lean_rad,i.roll_rate_rad_s,i.steer_rad,i.steer_rate_rad_s})
        if(!std::isfinite(x))throw std::invalid_argument("nonfinite balance input");
    if(std::abs(i.turn)>1||std::abs(i.speed_m_s)>100||std::abs(i.lean_rad)>3.15||
       std::abs(i.roll_rate_rad_s)>200||std::abs(i.steer_rad)>3.15||std::abs(i.steer_rate_rad_s)>200)
        throw std::invalid_argument("balance input outside diagnostic budget");
    BalanceResult o;o.input=i;
    if(!i.upright_frame||std::abs(i.lean_rad)>p.max_valid_lean_rad){o.gate=BalanceGate::fallen;return o;}
    if(!i.both_loaded){o.gate=BalanceGate::unsupported;return o;}
    if(i.speed_m_s<-.1){o.gate=BalanceGate::reverse;return o;}
    const double v=std::max(0.,i.speed_m_s);
    const double t=std::clamp((v-p.blend_begin_m_s)/(p.blend_end_m_s-p.blend_begin_m_s),0.,1.);
    o.blend=t*t*(3-2*t);
    o.gate=o.blend>0?BalanceGate::rolling:BalanceGate::low_speed;
    // Low speed: direct angle target; no claim of static balance.
    const double slow=i.turn*p.low_speed_steer_rad;
    const double desired_lean=i.turn*p.max_lean_rad;
    o.target_lean_rad=o.blend*desired_lean;
    const double vv=std::max(v*v,p.blend_begin_m_s*p.blend_begin_m_s);
    const double fast=std::atan(p.wheelbase_m*p.gravity_m_s2*std::tan(desired_lean)/vv)/p.steering_axis_vertical;
    o.feedforward_steer_rad=(1-o.blend)*slow+o.blend*fast;
    const double correction=o.blend*(p.lean_gain*(i.lean_rad-desired_lean)+p.roll_rate_gain_s*i.roll_rate_rad_s);
    o.target_steer_rad=std::clamp(o.feedforward_steer_rad+correction,-p.max_target_steer_rad,p.max_target_steer_rad);
    o.unsaturated_torque_nm=p.steering_gain_nm_rad*(o.target_steer_rad-i.steer_rad)-p.steering_damping_nm_s*i.steer_rate_rad_s;
    o.torque_nm=std::clamp(o.unsaturated_torque_nm,-p.max_torque_nm,p.max_torque_nm);
    o.torque_limited=o.torque_nm!=o.unsaturated_torque_nm;
    o.instantaneous_work_w=o.torque_nm*i.steer_rate_rad_s;
    return o;
}
}

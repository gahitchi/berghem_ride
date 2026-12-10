// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "drivetrain.hpp"
namespace br::zontes_candidate {
// Manual: 12 V, 10 Ah and lamp nameplate powers. All equivalent circuit
// and motor/generator coefficients below are uncalibrated candidates.
inline constexpr double battery_capacity_c=10.*3600.;
inline constexpr double nominal_v=12.;
inline constexpr double regulator_v=14.2;
inline constexpr double battery_r=.035;
inline constexpr double regulator_r=.08;
inline constexpr double starter_r=.20;
inline constexpr double generator_efficiency=.65;
inline constexpr unsigned lamp_high=1, lamp_left=2, lamp_right=4;
inline constexpr unsigned lamp_mask=lamp_high|lamp_left|lamp_right;
struct ElectricalInput {
    bool powered{},starter{},braking{},fan{};
    unsigned lamps{};
    double crank_rad_s{};
};
struct ElectricalState {
    double soc{.90},bus_v{12.52},ocv_v{12.52};
    double battery_a{},generator_a{},starter_a{},accessory_a{};
    double starter_nm{},generator_nm{},accessory_w{},starter_w{},generator_w{};
    double bus_residual_a{};
    bool brownout{};
};
inline double accessory_rating_w(const ElectricalInput& in){
    // Position, plate, tail and low/high lamp ratings from Italian manual.
    // 18 W ECU/pump/cluster and 30 W fan, 0.05 W standby are placeholders.
    double w=.05;
    if(in.powered)w+=18.+1.+.4+(in.braking?3.8:.4)+(in.lamps&lamp_high?28.:14.4)+(in.fan?30.:0.);
    // Two indicators per side, also active during the PKE acknowledgement.
    if(in.lamps&lamp_left)w+=2.*.48;
    if(in.lamps&lamp_right)w+=2.*.48;
    return w;
}
inline ElectricalState electrical_step(const ElectricalState& prev,const ElectricalInput& in,
    const DriveParameters& p,double dt){
    if(!std::isfinite(prev.soc)||prev.soc<0||prev.soc>1||
       !std::isfinite(dt)||dt<=0||dt>.02||
       !std::isfinite(in.crank_rad_s)||in.crank_rad_s<0||
       (in.lamps&~lamp_mask)||!std::isfinite(p.starter_cutoff_rad_s)||p.starter_cutoff_rad_s<=0||
       !std::isfinite(p.starter_torque_nm)||p.starter_torque_nm<0)
        throw std::invalid_argument("invalid electrical input");
    ElectricalState o=prev;
    const double ocv=11.6+1.1*prev.soc;
    // Starter back-EMF rises with actual Jolt crank speed. Enforce SI
    // motor energy consistency: torque constant <= EMF constant.
    const double ke=nominal_v/p.starter_cutoff_rad_s;
    const double kt=std::min(ke,p.starter_torque_nm/(nominal_v/starter_r));
    const double gen_limit=10.*std::clamp((in.crank_rad_s-100.)/350.,0.,1.);
    const double conductance=accessory_rating_w(in)/(nominal_v*nominal_v);
    const double discharge_limit=prev.soc*battery_capacity_c/dt;
    const double charge_limit=std::min(2.,(1.-prev.soc)*battery_capacity_c/dt);
    auto batt=[&](double v){return std::clamp((ocv-v)/battery_r,-charge_limit,discharge_limit);};
    auto gen=[&](double v){return std::clamp((regulator_v-v)/regulator_r,0.,gen_limit);};
    auto starter=[&](double v){return in.powered&&in.starter?std::max(0.,(v-ke*in.crank_rad_s)/starter_r):0.;};
    auto residual=[&](double v){return batt(v)+gen(v)-starter(v)-conductance*v;};
    // Monotone scalar Kirchhoff current equation. No second mechanical
    // solver. Solve bounded bus voltage and then integrate charge once.
    double lo=0.,hi=regulator_v;
    for(int i=0;i<48;++i){
        const double mid=(lo+hi)*.5;
        if(residual(mid)>0.)lo=mid;else hi=mid;
    }
    o.bus_v=(lo+hi)*.5;
    o.ocv_v=ocv;
    o.battery_a=batt(o.bus_v);o.generator_a=gen(o.bus_v);
    o.starter_a=starter(o.bus_v);o.accessory_a=conductance*o.bus_v;
    o.soc=std::clamp(prev.soc-o.battery_a*dt/battery_capacity_c,0.,1.);
    o.starter_nm=kt*o.starter_a;
    o.accessory_w=o.bus_v*o.accessory_a;
    o.starter_w=o.bus_v*o.starter_a;
    o.generator_w=o.bus_v*o.generator_a;
    o.generator_nm=in.crank_rad_s>100.?o.generator_w/(generator_efficiency*in.crank_rad_s):0.;
    o.bus_residual_a=o.battery_a+o.generator_a-o.starter_a-o.accessory_a;
    o.brownout=in.powered&&o.bus_v<8.; // assumed ECU threshold
    return o;
}
}

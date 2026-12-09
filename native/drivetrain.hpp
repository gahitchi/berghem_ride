// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <stdexcept>
namespace br {
// Synthetic SI engineering parameters, NOT Zontes evidence.
struct DriveParameters {
    double inertia_kg_m2{.055}, peak_torque_nm{10}, viscous_drag_nm_s{.004};
    double idle_rad_s{160}, redline_rad_s{1050}, idle_gain_nm_s{.12}, idle_limit_nm{3};
    double clutch_capacity_nm{13}, clutch_damping_nm_s{.5};
    double final_ratio{3.0};
    std::array<double,6> gear_ratios{3.0,2.1,1.55,1.25,1.05,.90};
    void validate() const {
        auto positive=[](double x){return std::isfinite(x)&&x>0;};
        for(double x:{inertia_kg_m2,peak_torque_nm,viscous_drag_nm_s,idle_rad_s,
            redline_rad_s,idle_gain_nm_s,idle_limit_nm,clutch_capacity_nm,clutch_damping_nm_s,final_ratio})
            if(!positive(x))throw std::invalid_argument("invalid drivetrain parameter");
        if(redline_rad_s<=idle_rad_s)throw std::invalid_argument("invalid engine speed range");
        for(double x:gear_ratios)if(!positive(x)||!positive(x*final_ratio))
            throw std::invalid_argument("invalid gear ratio");
    }
};
struct DriveState {double engine_rad_s{160}; unsigned gear{0};};
struct DriveInput {
    double throttle{},clutch_engagement{},wheel_forward_rad_s{};
    unsigned gear{};
};
struct DriveResult {
    DriveState next;
    double ratio{},combustion_nm{},drag_nm{},clutch_nm{},wheel_nm{};
    double throttle{},clutch_engagement{},wheel_forward_rad_s{};
    double clutch_loss_j{},drag_loss_j{},combustion_work_j{},wheel_work_j{},engine_energy_change_j{};
};
// Implicit midpoint crank step with prescribed wheel speed for this tick.
// Clutch is a bounded dissipative coupling, not an instantaneous speed lock.
// Gear zero is neutral. Only disengaged shifts are admitted; no automatic gear changes.
inline DriveResult evaluate_drive(const DriveParameters& p,const DriveState& s,const DriveInput& in,double dt){
    p.validate();
    const auto unit=[](double x){return std::isfinite(x)&&x>=0&&x<=1;};
    if(!std::isfinite(dt)||dt<=0||dt>.02||!std::isfinite(s.engine_rad_s)||s.engine_rad_s<0||
       s.engine_rad_s>2*p.redline_rad_s||s.gear>p.gear_ratios.size()||in.gear>p.gear_ratios.size()||
       !unit(in.throttle)||!unit(in.clutch_engagement)||!std::isfinite(in.wheel_forward_rad_s)||
       std::abs(in.wheel_forward_rad_s)>2000)
        throw std::invalid_argument("invalid drivetrain step");
    if(in.gear!=s.gear&&in.clutch_engagement!=0)throw std::domain_error("disengage clutch before shift");
    DriveResult o;
    o.next.gear=in.gear;
    o.throttle=in.throttle;o.clutch_engagement=in.clutch_engagement;o.wheel_forward_rad_s=in.wheel_forward_rad_s;
    o.ratio=in.gear?p.final_ratio*p.gear_ratios[in.gear-1]:0;
    const double w=s.engine_rad_s;
    // Explicit throttle curve and idle regulator; no measured engine map.
    const double shape=std::max(0.,1.-std::pow((w/p.redline_rad_s-.55)/.65,2));
    const double cutoff=std::clamp((p.redline_rad_s-w)/(.08*p.redline_rad_s),0.,1.);
    o.combustion_nm=cutoff*(in.throttle*p.peak_torque_nm*shape+
        std::clamp((p.idle_rad_s-w)*p.idle_gain_nm_s,0.,p.idle_limit_nm));
    const double h=dt/(2*p.inertia_kg_m2);
    const double d=1+h*p.viscous_drag_nm_s;
    const double free_mid=(w+h*o.combustion_nm)/d;
    const double shaft=o.ratio*in.wheel_forward_rad_s;
    const double c=o.ratio?in.clutch_engagement*p.clutch_damping_nm_s:0;
    const double cap=o.ratio?in.clutch_engagement*p.clutch_capacity_nm:0;
    o.clutch_nm=std::clamp(c*(free_mid-shaft)/(1+c*h/d),-cap,cap);
    // A non-reversing crank may not give more positive impulse than available.
    // Reject instead of silently injecting energy through a crank speed clamp.
    const double mid=free_mid-h*o.clutch_nm/d;
    const double next=2*mid-w;
    if(next<0||next>2*p.redline_rad_s)throw std::domain_error("crank speed outside synthetic envelope");
    o.next.engine_rad_s=next;
    o.drag_nm=p.viscous_drag_nm_s*mid;
    o.wheel_nm=o.ratio*o.clutch_nm;
    o.clutch_loss_j=dt*o.clutch_nm*(mid-shaft);
    o.drag_loss_j=dt*o.drag_nm*mid;
    o.combustion_work_j=dt*o.combustion_nm*mid;
    o.wheel_work_j=dt*o.wheel_nm*in.wheel_forward_rad_s;
    o.engine_energy_change_j=.5*p.inertia_kg_m2*(next*next-w*w);
    for(double x:{o.ratio,o.combustion_nm,o.drag_nm,o.clutch_nm,o.wheel_nm,o.clutch_loss_j,
        o.drag_loss_j,o.combustion_work_j,o.wheel_work_j,o.engine_energy_change_j})
        if(!std::isfinite(x))throw std::runtime_error("nonfinite drivetrain result");
    if(o.clutch_loss_j< -1e-9)throw std::runtime_error("active clutch coupling");
    return o;
}
}

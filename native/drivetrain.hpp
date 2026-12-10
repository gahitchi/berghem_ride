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
    double stall_rad_s{40}, restart_rad_s{65}, starter_cutoff_rad_s{120}, starter_torque_nm{5};
    // Separate crank-to-gearbox primary reduction from the final chain drive.
    // Unity preserves the existing synthetic rig. The real Zontes primary
    // reduction is unknown and must not be inferred from this default.
    double primary_ratio{1.0}, final_ratio{3.0};
    std::array<double,6> gear_ratios{3.0,2.1,1.55,1.25,1.05,.90};
    void validate() const {
        auto positive=[](double x){return std::isfinite(x)&&x>0;};
        for(double x:{inertia_kg_m2,peak_torque_nm,viscous_drag_nm_s,idle_rad_s,
            redline_rad_s,idle_gain_nm_s,idle_limit_nm,clutch_capacity_nm,clutch_damping_nm_s,
            stall_rad_s,restart_rad_s,starter_cutoff_rad_s,starter_torque_nm,primary_ratio,final_ratio})
            if(!positive(x))throw std::invalid_argument("invalid drivetrain parameter");
        if(!(stall_rad_s<restart_rad_s&&restart_rad_s<starter_cutoff_rad_s&&starter_cutoff_rad_s<idle_rad_s&&idle_rad_s<redline_rad_s))throw std::invalid_argument("invalid engine speed range");
        for(double x:gear_ratios)if(!positive(x)||!positive(primary_ratio*x)||!positive(primary_ratio*x*final_ratio))
            throw std::invalid_argument("invalid gear ratio");
    }
    double crank_to_gearbox_output(unsigned gear) const {
        if(gear>gear_ratios.size())throw std::invalid_argument("invalid gear");
        return gear?primary_ratio*gear_ratios[gear-1]:0.;
    }
    double crank_to_wheel(unsigned gear) const {
        return crank_to_gearbox_output(gear)*final_ratio;
    }
};
struct DriveState {double engine_rad_s{160}; unsigned gear{0}; bool firing{true},ignition{true};};
struct DriveInput {
    double throttle{},clutch_engagement{},wheel_forward_rad_s{};
    unsigned gear{};
    bool ignition{true},starter{};
};
struct DriveResult {
    DriveState next;
    double ratio{},combustion_nm{},drag_nm{},clutch_nm{},wheel_nm{};
    double throttle{},clutch_engagement{},wheel_forward_rad_s{};
    double clutch_loss_j{},drag_loss_j{},combustion_work_j{},wheel_work_j{},engine_energy_change_j{};
    double starter_nm{},starter_work_j{},stop_reaction_nm{},energy_residual_j{};
    bool starter_requested{},starter_active{},starter_interlocked{},stalled_this_tick{},started_this_tick{},zero_stop{};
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
    o.next.gear=in.gear;o.next.ignition=in.ignition;
    o.starter_requested=in.starter;
    o.throttle=in.throttle;o.clutch_engagement=in.clutch_engagement;o.wheel_forward_rad_s=in.wheel_forward_rad_s;
    o.ratio=p.crank_to_wheel(in.gear);
    const double w=s.engine_rad_s;
    const bool firing=in.ignition&&s.firing&&w>=p.stall_rad_s;
    const double shape=std::max(0.,1.-std::pow((w/p.redline_rad_s-.55)/.65,2));
    const double cutoff=std::clamp((p.redline_rad_s-w)/(.08*p.redline_rad_s),0.,1.);
    o.combustion_nm=firing?cutoff*(in.throttle*p.peak_torque_nm*shape+
        std::clamp((p.idle_rad_s-w)*p.idle_gain_nm_s,0.,p.idle_limit_nm)):0;
    o.starter_interlocked=in.starter&&in.gear!=0&&in.clutch_engagement!=0;
    o.starter_active=in.starter&&in.ignition&&!firing&&!o.starter_interlocked&&w<p.starter_cutoff_rad_s;
    o.starter_nm=o.starter_active?p.starter_torque_nm*std::clamp(1-w/p.starter_cutoff_rad_s,0.,1.):0;
    const double applied=o.combustion_nm+o.starter_nm;
    const double shaft=o.ratio*in.wheel_forward_rad_s;
    const double c=o.ratio?in.clutch_engagement*p.clutch_damping_nm_s:0;
    const double cap=o.ratio?in.clutch_engagement*p.clutch_capacity_nm:0;
    struct Segment {double mid,clutch,next;};
    const auto solve=[&](double duration){
        const double h=duration/(2*p.inertia_kg_m2);
        const double d=1+h*p.viscous_drag_nm_s;
        const double free_mid=(w+h*applied)/d;
        const double clutch=std::clamp(c*(free_mid-shaft)/(1+c*h/d),-cap,cap);
        const double mid=free_mid-h*clutch/d;
        return Segment{mid,clutch,2*mid-w};
    };
    double duration=dt;
    auto q=solve(dt);
    double hold_clutch=0,hold_reaction=0;
    if(q.next<0){
        // Locate the first zero-speed crossing for the constant-input
        // midpoint segment. For the remaining time a unilateral stop
        // supplies a reaction at zero speed, hence performs no work.
        double lo=0,hi=dt;
        for(int i=0;i<56;++i){
            const double mid=(lo+hi)*.5;
            if(solve(mid).next>0)lo=mid;else hi=mid;
        }
        duration=(lo+hi)*.5;
        q=solve(duration);
        if(std::abs(q.next)>1e-8*std::max(1.,w))throw std::runtime_error("crank stop event not resolved");
        q.next=0;
        hold_clutch=std::clamp(-c*shaft,-cap,cap);
        hold_reaction=hold_clutch-applied;
        if(hold_reaction< -1e-8)throw std::runtime_error("invalid crank stop reaction");
        hold_reaction=std::max(0.,hold_reaction);
        o.zero_stop=true;
    }
    const double remaining=dt-duration;
    const double next=q.next;
    if(!std::isfinite(next)||next<0||next>2*p.redline_rad_s)throw std::domain_error("crank overspeed or invalid state");
    o.next.engine_rad_s=next;
    // The starter or a forward back-driven shaft may light the engine.
    // Ignition alone cannot magically spin a stationary crank.
    const bool bump=in.gear!=0&&in.clutch_engagement>0&&shaft>0&&q.clutch<0;
    // A rotating non-firing crank can also relight after ignition is
    // restored (e.g. a brief kill-switch interruption at road speed).
    const bool relight=!s.ignition&&w>=p.restart_rad_s;
    o.next.firing=in.ignition&&(firing?next>=p.stall_rad_s:
        next>=p.restart_rad_s&&(o.starter_active||bump||relight));
    o.stalled_this_tick=s.firing&&in.ignition&&!o.next.firing;
    o.started_this_tick=!s.firing&&o.next.firing;
    const double crank_angle=duration*q.mid;
    const double clutch_impulse=duration*q.clutch+remaining*hold_clutch;
    o.clutch_nm=clutch_impulse/dt;
    o.drag_nm=p.viscous_drag_nm_s*crank_angle/dt;
    o.stop_reaction_nm=remaining*hold_reaction/dt;
    o.wheel_nm=o.ratio*o.clutch_nm;
    o.clutch_loss_j=duration*q.clutch*(q.mid-shaft)+remaining*hold_clutch*(-shaft);
    o.drag_loss_j=duration*p.viscous_drag_nm_s*q.mid*q.mid;
    o.combustion_work_j=o.combustion_nm*crank_angle;
    o.starter_work_j=o.starter_nm*crank_angle;
    o.wheel_work_j=o.ratio*clutch_impulse*in.wheel_forward_rad_s;
    o.engine_energy_change_j=.5*p.inertia_kg_m2*(next*next-w*w);
    o.energy_residual_j=o.engine_energy_change_j-o.combustion_work_j-o.starter_work_j+
        o.drag_loss_j+o.clutch_loss_j+o.wheel_work_j;
    for(double x:{o.ratio,o.combustion_nm,o.drag_nm,o.clutch_nm,o.wheel_nm,o.clutch_loss_j,
        o.drag_loss_j,o.combustion_work_j,o.wheel_work_j,o.engine_energy_change_j,
        o.starter_nm,o.starter_work_j,o.stop_reaction_nm,o.energy_residual_j})
        if(!std::isfinite(x))throw std::runtime_error("nonfinite drivetrain result");
    if(o.clutch_loss_j< -1e-9)throw std::runtime_error("active clutch coupling");
    return o;
}
}

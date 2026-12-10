// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "drivetrain.hpp"
namespace br::zontes_candidate {
// Manual interlocks with provisional thresholds from the synthetic crank
// model. No battery/starter current, OEM ECU, or fall sensor simulation.
struct IgnitionInput {
    bool powered{},kill_enabled{true},starter{},stand_down{};
    unsigned gear{};
    double clutch{},throttle{},fuel_l{};
};
struct IgnitionState {
    bool firing{},powered{},stand_down{},kill_enabled{true};
    bool starter_active{},starter_interlocked{},cutoff{};
};
struct IgnitionAction {
    double starter_nm{},acceleration{};
    bool enabled{};
};
inline IgnitionAction ignition_before(IgnitionState& s,const IgnitionInput& in,
    const DriveParameters& p,double omega,double available_nm){
    // Native callers supply validated controls and finite engine state.
    if(!std::isfinite(omega)||omega<0||!std::isfinite(available_nm)||available_nm<0||
       !std::isfinite(in.fuel_l)||in.fuel_l<0||in.gear>6||
       !std::isfinite(in.clutch)||in.clutch<0||in.clutch>1||
       !std::isfinite(in.throttle)||in.throttle<0||in.throttle>1)
        throw std::invalid_argument("invalid ignition input");
    s.powered=in.powered;s.stand_down=in.stand_down;s.kill_enabled=in.kill_enabled;
    const bool enabled=in.powered&&in.kill_enabled&&in.fuel_l>0&&!(in.stand_down&&in.gear!=0);
    if(!enabled||omega<p.stall_rad_s)s.firing=false;
    s.cutoff=!enabled;
    const bool permitted=in.gear==0||(!in.stand_down&&in.clutch==0.);
    s.starter_interlocked=in.starter&&(!enabled||!permitted);
    s.starter_active=in.starter&&enabled&&permitted&&!s.firing&&omega<p.starter_cutoff_rad_s;
    IgnitionAction a;a.enabled=enabled;
    if(s.starter_active)a.starter_nm=p.starter_torque_nm*std::clamp(1.-omega/p.starter_cutoff_rad_s,0.,1.);
    // Request idle governor torque through the same Jolt engine map.
    // No second crank, clutch solver, or separately injected wheel force.
    if(s.firing&&available_nm>0){
        const double idle_nm=std::clamp((p.idle_rad_s-omega)*p.idle_gain_nm_s,0.,p.idle_limit_nm);
        // Include estimated viscous loss at idle; cap by the existing map.
        const double governor=idle_nm+p.viscous_drag_nm_s*p.idle_rad_s;
        a.acceleration=std::clamp(in.throttle+governor/available_nm,0.,1.);
    }
    return a;
}
inline void ignition_after(IgnitionState& s,const IgnitionInput& in,const IgnitionAction& a,
    const DriveParameters& p,double omega,bool forward_backdrive){
    if(!std::isfinite(omega)||omega<0)throw std::invalid_argument("invalid crank speed");
    const bool bump=in.gear!=0&&in.clutch>0&&forward_backdrive;
    s.firing=a.enabled&&(s.firing?omega>=p.stall_rad_s:
        omega>=p.restart_rad_s&&(s.starter_active||bump));
}
}

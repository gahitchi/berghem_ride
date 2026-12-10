// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <stdexcept>
namespace br::zontes_candidate {
// Engineering assumptions, not measured stock components. Equivalent
// wheel-rate model, not the physical shock coil rate.
constexpr double chassis_gravity=9.81;
struct Suspension {
    double min_m{},max_m{},preload_m{},rate_n_m{},damping_ns_m{};
};
struct ChassisSetup {
    Suspension front,rear;
    double front_brake_nm{},rear_brake_nm{};
};
inline ChassisSetup chassis_setup(double mass,double front_radius,double rear_radius,double rear_preload_m){
    if(!std::isfinite(mass)||mass<=0||!std::isfinite(front_radius)||front_radius<=0||
       !std::isfinite(rear_radius)||rear_radius<=0||!std::isfinite(rear_preload_m)||
       rear_preload_m<0||rear_preload_m>.030)
        throw std::invalid_argument("invalid candidate chassis setup");
    const double axle_mass=mass*.5; // unmeasured reference distribution
    const auto spring=[&](double travel,double sag,double base_preload,double preload,double ratio){
        const double max_length=.40+sag;
        const double rate=axle_mass*chassis_gravity/(sag+base_preload);
        return Suspension{max_length-travel,max_length,preload,rate,2.*ratio*std::sqrt(rate*axle_mass)};
    };
    return {spring(.120,.040,.005,.005,.55),spring(.110,.035,.010,rear_preload_m,.65),
        .80*mass*chassis_gravity*front_radius,.45*mass*chassis_gravity*rear_radius};
}
constexpr double abs_min_mps=5./3.6;
struct AbsChannel {
    double scale{1.},slip{},applied{};
    bool evaluated{},intervening{};
};
struct AbsController {
    bool armed{};
    std::array<AbsChannel,2> channel{};
    void arm(bool powered,bool enabled,double speed_mps){
        if(!powered||!enabled){armed=false;return;}
        if(std::isfinite(speed_mps)&&speed_mps>abs_min_mps)armed=true;
    }
    double modulate(unsigned axle,bool contact,double speed,double circumferential,double demand,double dt){
        if(axle>=channel.size()||!std::isfinite(speed)||!std::isfinite(circumferential)||
           !std::isfinite(demand)||demand<0||demand>1||!std::isfinite(dt)||dt<=0||dt>.02)
            throw std::invalid_argument("invalid ABS observation");
        auto& c=channel[axle];
        c.evaluated=armed&&contact&&speed>abs_min_mps&&demand>0.;
        c.slip=c.evaluated?std::clamp((speed-circumferential)/speed,0.,1.):0.;
        if(!c.evaluated)c.scale=1.;
        else if(c.slip>.15)c.scale=std::max(0.,c.scale-12.*dt);
        else if(c.slip<.08)c.scale=std::min(1.,c.scale+4.*dt);
        c.applied=demand*c.scale;
        c.intervening=c.evaluated&&c.scale<1.;
        return c.applied;
    }
};
}

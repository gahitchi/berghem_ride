// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "zontes_road_load_candidate.hpp"
#include <algorithm>
#include <cmath>

namespace br::response {
// Provisional rider and contact model. Blend out completely at walking pace.
inline double road_weight(double speed) {
    const double t=std::clamp((speed-2.7)/3.7,0.,1.);
    return t*t*(3.-2.*t);
}

// Use Jolt's predicted rolling constraint demand, including this iteration's
// accumulated impulse. Slip ratios alone are zero just before a brake or
// drive impulse. Reserve cornering authority while the tyre is still rolling.
inline zontes_candidate::GripBudget allocate(zontes_candidate::GripBudget budget,
        double normal,double mux,double muy,double sx,double rolling_demand,double bank,double weight) {
    if(weight<=0. || budget.load_factor<=0. || mux<=0. || muy<=0.)return budget;
    const double load=normal*budget.load_factor;
    const double reserve=std::min(.89,.73*std::abs(std::tan(std::clamp(bank,-.8,.8)))/muy)
        *std::clamp(1.25-2.*sx,0.,1.);
    const double fraction=std::min(std::abs(rolling_demand)/(load*mux),std::sqrt(1.-reserve*reserve));
    budget.longitudinal=std::lerp(budget.longitudinal,load*mux*fraction,weight);
    budget.lateral=std::lerp(budget.lateral,load*muy*std::sqrt(1.-fraction*fraction),weight);
    return budget;
}

// Static adhesion on dry asphalt. The default geometric mean with
// surface friction .65 gives ~.97 at reference load. Fade continuously
// to the original Jolt curve between its peak and sliding knots.
inline float adhesion(float friction,float slip,float peak,float sliding,double weight) {
    const float fade=std::clamp((sliding-slip)/(sliding-peak),0.f,1.f);
    return std::lerp(friction,1.45f,static_cast<float>(weight)*fade);
}

// Keep pressure modulation through the last part of a hard stop, even
// after the steering and tyre model return to their walking-speed settings.
inline double braking_weight(double speed) {
    const double t=std::clamp((speed-.10)/1.20,0.,1.);
    return t*t*(3.-2.*t);
}

// Quasi-static rear lift threshold for the simulated mid-wheelbase COM.
// Leave a load margin for pitch and fork compression. Scale both channels
// together so neither brake can be applied without its own rider command.
inline double lift_scale(double force,double mass,double base,double height) {
    const double limit=.70*mass*9.81*(.5*base)/height;
    return force>limit?limit/force:1.;
}

struct Damper {
    double length{};
    bool supported{};
    // Lower high-speed compression damping over sharp edges. Retain more
    // rebound control, progressively reducing it too as the wheel extends.
    double update(double base,double current,bool contact,double step,double weight) {
        const double velocity=contact&&supported?(current-length)/step:0.;
        length=current;
        supported=contact;
        const double knee=velocity<0.?.17:.32;
        const double floor=velocity<0.?.33:.47;
        const double ratio=floor+(1.-floor)/(1.+std::abs(velocity)/knee);
        return base*std::lerp(1.,ratio,weight);
    }
};

struct BrakeLine {
    double pressure{};
    // Predict the brake torque supported by the last contact load. The
    // existing independent wheel-slip controller remains the final limiter.
    double update(double demand,double load,double radius,double capacity,double bank,
                  double weight,bool abs_active,double step) {
        double target=demand;
        if(abs_active && weight>0.) {
            const double lateral=std::tan(std::clamp(bank,-.8,.8));
            const double mu=std::sqrt(std::max(.16,.84*.84-.48*lateral*lateral));
            target=std::min(target,load*mu*radius/capacity);
        }
        // Release a rider command progressively, but dump pressure
        // promptly when wheel load falls away.
        const double tau=target<pressure && target<demand?.011:.038;
        pressure+=(1.-std::exp(-step/tau))*(target-pressure);
        return std::lerp(demand,pressure,weight);
    }
};
}

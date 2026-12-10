// SPDX-License-Identifier: BSD-3-Clause
// Copyright (c) 2023 projectchrono.org
// Authors of upstream tire routines: Rainer Gericke.
// Adapted for BergamoRide from Project Chrono at 795dff3cc702996b03ac7bac1fa8042d1eb2c81f:
// src/chrono_vehicle/wheeled_vehicle/tire/ChTMeasyTire.cpp
// CombinedCoulombForces, tmxy_combined, and horizontal force calculation.
// Original license: third_party/chrono/LICENSE. No Chrono runtime required.
// Changes: standalone SI scalar API, explicit state and timestep, validation,
// common comparison slip frame, reference-only synthetic coefficients.
#pragma once
#include <algorithm>
#include <cmath>
#include <numbers>
#include <stdexcept>
namespace br::chrono_reference {
struct Pair {double x{},y{};};
inline bool finite(Pair p){return std::isfinite(p.x)&&std::isfinite(p.y);}
inline bool positive(double v){return std::isfinite(v)&&v>0;}
enum class Integrator {backward_euler,trapezoidal};
struct DahlResult {
    Pair force,next,rate;
    double raw_force_n{},limit_n{},energy_change_j{},work_j{},energy_plus_work_j{};
    bool limited{};
};
// Upstream evaluates force at OLD bristle state; it clips the force
// but not the updated state. Preserve these distinctions, not a new
// passive discretization. fc is an explicit Coulomb limit in N.
inline DahlResult dahl(Pair z,Pair slip,double sigma0,double sigma1,double fc,double dt,Integrator method){
    if(!finite(z)||!finite(slip)||!positive(sigma0)||!std::isfinite(sigma1)||sigma1<0||
       !positive(fc)||!positive(dt)||dt>.02||
       (method!=Integrator::backward_euler&&method!=Integrator::trapezoidal))
        throw std::invalid_argument("invalid Dahl input");
    DahlResult o;o.limit_n=fc;
    const auto axis=[&](double old,double v,double& rate,double& next,double& force){
        rate=v-sigma0*old*std::abs(v)/fc;
        force=-(sigma0*old+sigma1*rate);
        const double a=dt*sigma0*std::abs(v)/fc;
        next=method==Integrator::backward_euler?(old+dt*v)/(1+a):
            ((2-a)*old+2*dt*v)/(2+a);
    };
    axis(z.x,slip.x,o.rate.x,o.next.x,o.force.x);
    axis(z.y,slip.y,o.rate.y,o.next.y,o.force.y);
    o.raw_force_n=std::hypot(o.force.x,o.force.y);
    if(!std::isfinite(o.raw_force_n))throw std::runtime_error("nonfinite Dahl force");
    if(o.raw_force_n>fc){
        const double factor=fc/o.raw_force_n;
        o.force.x*=factor;o.force.y*=factor;o.limited=true;
    }
    o.energy_change_j=.5*sigma0*(o.next.x*o.next.x+o.next.y*o.next.y-z.x*z.x-z.y*z.y);
    o.work_j=dt*(o.force.x*slip.x+o.force.y*slip.y);
    o.energy_plus_work_j=o.energy_change_j+o.work_j;
    if(!finite(o.next)||!finite(o.rate)||!finite(o.force)||!std::isfinite(o.energy_plus_work_j))
        throw std::runtime_error("nonfinite Dahl result");
    return o;
}
struct Curve {double slope,peak_slip,peak_n,slide_slip,slide_n;};
inline void validate(Curve c){
    if(!positive(c.slope)||!positive(c.peak_slip)||!positive(c.peak_n)||
       !positive(c.slide_slip)||!positive(c.slide_n)||c.slide_slip<=c.peak_slip||c.slide_n>c.peak_n)
        throw std::invalid_argument("invalid TMeasy curve");
}
// Adaptation of upstream tmxy_combined. Guard the degenerate equal-peak
// case explicitly, avoiding a possible 0/0 at its connecting point.
inline double characteristic(double s,Curve c){
    validate(c);
    if(!std::isfinite(s)||s<0)throw std::invalid_argument("invalid slip magnitude");
    if(s==0)return 0;
    const double df=std::max(2*c.peak_n/c.peak_slip,c.slope);
    if(s>=c.slide_slip)return c.slide_n;
    if(s<c.peak_slip){
        const double n=s/c.peak_slip,p=df*c.peak_slip/c.peak_n-2;
        return df*s/(1+(n+p)*n);
    }
    if(c.peak_n==c.slide_n)return c.peak_n;
    const double a=std::pow(c.peak_n/c.peak_slip,2)/(df*c.peak_slip);
    const double star=c.peak_slip+(c.peak_n-c.slide_n)/(a*(c.slide_slip-c.peak_slip));
    if(star<c.slide_slip){
        if(s<=star)return c.peak_n-a*std::pow(s-c.peak_slip,2);
        const double b=a*(star-c.peak_slip)/(c.slide_slip-star);
        return c.slide_n+b*std::pow(c.slide_slip-s,2);
    }
    if(star==c.slide_slip)return c.peak_n-a*std::pow(s-c.peak_slip,2);
    const double n=(s-c.peak_slip)/(c.slide_slip-c.peak_slip);
    return c.peak_n-(c.peak_n-c.slide_n)*n*n*(3-2*n);
}
// Signed driving-slip vector, upstream directional resultant construction.
// muscale scales peak/slide force AND slip, not initial slope.
inline Pair combined(Pair slip,Curve x,Curve y,double muscale){
    validate(x);validate(y);
    if(!finite(slip)||!positive(muscale))throw std::invalid_argument("invalid combined slip");
    const double s=std::hypot(slip.x,slip.y);
    if(s==0)return {};
    const double a=slip.x/s,b=slip.y/s;
    const auto mix=[&](double u,double v){return std::hypot(u*a,v*b);};
    const Curve c{mix(x.slope,y.slope),muscale*mix(x.peak_slip,y.peak_slip),
        muscale*mix(x.peak_n,y.peak_n),muscale*mix(x.slide_slip,y.slide_slip),
        muscale*mix(x.slide_n,y.slide_n)};
    const double f=characteristic(s,c);
    if(!std::isfinite(f)||f<0)throw std::runtime_error("invalid combined force");
    return {f*a,f*b};
}
// BergamoRide comparison blend: smooth cosine weight over absolute
// forward speed. Not a claim of exact Chrono ChFunctionSineStep parity.
inline double rolling_weight(double speed){
    if(!std::isfinite(speed))throw std::invalid_argument("invalid speed");
    const double t=std::clamp((std::abs(speed)-1)/2,0.,1.);
    return .5*(1-std::cos(std::numbers::pi*t));
}
}

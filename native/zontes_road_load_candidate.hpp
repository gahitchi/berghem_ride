// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <algorithm>
#include <cmath>
namespace br::zontes_candidate {
// Candidate engineering values, not identified Zontes tyre or wind tunnel data.
constexpr double reference_load_n=225.*9.81/2.;
constexpr double load_sensitivity=.08;
constexpr double rolling_coefficient=.015;
constexpr double air_density_kg_m3=1.225;
constexpr double drag_area_m2=.60;
struct GripBudget {double longitudinal{},lateral{},load_factor{};};
// Conservative inscribed rectangle in an ellipse: allocate the two axis
// ceilings based on normalized slip demand. At zero combined demand use
// equal shares. Since hypot(weights)==1, simultaneously reaching both
// limits cannot exceed the selected ellipse at this callback invocation.
// Jolt still selects actual impulses and may update limits in solver iterations.
inline GripBudget grip_budget(double normal_impulse,double mu_x,double mu_y,
    double longitudinal_slip,double lateral_slip_rad,double dt){
    if(!std::isfinite(normal_impulse)||!std::isfinite(mu_x)||!std::isfinite(mu_y)||
       !std::isfinite(longitudinal_slip)||!std::isfinite(lateral_slip_rad)||
       !std::isfinite(dt)||dt<=0||normal_impulse<=0||mu_x<0||mu_y<0)return {};
    const double factor=std::pow(std::clamp(normal_impulse/dt/reference_load_n,.1,5.),-load_sensitivity);
    const double x=std::abs(longitudinal_slip)/.12,y=std::abs(lateral_slip_rad)/.10;
    const double demand=std::hypot(x,y);
    const double wx=demand>1.e-6?x/demand:std::sqrt(.5);
    const double wy=demand>1.e-6?y/demand:std::sqrt(.5);
    return {normal_impulse*mu_x*factor*wx,normal_impulse*mu_y*factor*wy,factor};
}
// Signed force opposite the relative air velocity; power is nonpositive
// in still air. CdA includes a provisional upright rider.
inline double drag_force(double speed){
    return std::isfinite(speed)&&speed>=0?.5*air_density_kg_m3*drag_area_m2*speed*speed:0.;
}
// Chrono TMeasy uses load * radius * coefficient and a smooth angular
// speed sign. Here the rolling resistance moment is adapted to wheel
// torque and limited to avoid numerically reversing spin in a single step.
inline double rolling_torque(double omega,double load,double radius,double inertia,double dt){
    if(!std::isfinite(omega)||!std::isfinite(load)||!std::isfinite(radius)||
       !std::isfinite(inertia)||!std::isfinite(dt)||load<=0||radius<=0||inertia<=0||dt<=0)return 0.;
    const double limit=std::abs(omega)*inertia/dt;
    return -std::copysign(std::min(rolling_coefficient*load*radius*std::tanh(std::abs(omega)),limit),omega);
}
}

// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <algorithm>
#include <cmath>
#include <stdexcept>
namespace br::zontes_candidate {
// Engineering surrogate, NOT an identified Bosch calibration. All heat
// coefficients, efficiency, sender interpolation and fan setpoints are
// provisional. Only active in explicit candidate powertrain mode.
struct ThermalState {
    double fuel_l{12.5}, fuel_used_l{}, fuel_rate_lps{}, distance_m{};
    double engine_c{20.}, coolant_c{20.};
    double chemical_j{}, shaft_j{}, exhaust_j{}, ambient_loss_j{}, thermal_residual_j{};
    bool fan{};
};
inline constexpr double tank_l=12.5,ambient_c=20.,fuel_energy_j_l=32.e6;
inline constexpr double efficiency=.27,idle_lps=.18/3600.;
inline constexpr double engine_capacity=12000.,coolant_capacity=4500.;
inline ThermalState thermal_step(ThermalState s,double shaft_w,double speed_mps,double dt,bool firing=true){
    if(!std::isfinite(shaft_w)||shaft_w<0||shaft_w>11000||
       !std::isfinite(speed_mps)||speed_mps<0||!std::isfinite(dt)||dt<=0||dt>.02||
       !std::isfinite(s.fuel_l)||s.fuel_l<0||s.fuel_l>tank_l||
       !std::isfinite(s.engine_c)||!std::isfinite(s.coolant_c))
        throw std::invalid_argument("invalid thermal step");
    // Idle consumption remains a placeholder. No combustion when stopped;
    // mechanical starter energy is not billed as fuel. Cooling continues.
    if(!firing&&shaft_w!=0.)throw std::invalid_argument("nonfiring combustion work");
    const double requested=firing?(idle_lps+shaft_w/(efficiency*fuel_energy_j_l))*dt:0.;
    const double used=std::min(s.fuel_l,requested);
    const double chemical=used*fuel_energy_j_l;
    const double work=std::min(shaft_w*dt,chemical);
    const double heat=.45*(chemical-work);
    const double exhaust=chemical-work-heat;
    const double valve=std::clamp((s.coolant_c-82.)/13.,0.,1.);
    if(s.coolant_c>=100.)s.fan=true;
    else if(s.coolant_c<=95.)s.fan=false;
    const double k_ec=100.;
    const double k_ea=8.+.5*std::min(speed_mps,40.);
    const double k_ca=2.+valve*(12.+5.*std::min(speed_mps,40.)+(s.fan?55.:0.));
    // Backward Euler two-node thermal network; symmetric internal coupling.
    // Positive conductances preserve stability even at standstill.
    const double a=engine_capacity/dt+k_ec+k_ea;
    const double b=coolant_capacity/dt+k_ec+k_ca;
    const double r=engine_capacity/dt*s.engine_c+heat/dt+k_ea*ambient_c;
    const double q=coolant_capacity/dt*s.coolant_c+k_ca*ambient_c;
    const double det=a*b-k_ec*k_ec;
    const double te=(b*r+k_ec*q)/det,tc=(a*q+k_ec*r)/det;
    const double loss=dt*(k_ea*(te-ambient_c)+k_ca*(tc-ambient_c));
    const double stored=engine_capacity*(te-s.engine_c)+coolant_capacity*(tc-s.coolant_c);
    s.thermal_residual_j+=chemical-work-exhaust-loss-stored;
    s.fuel_l-=used;s.fuel_used_l+=used;s.fuel_rate_lps=used/dt;
    s.engine_c=te;s.coolant_c=tc;s.distance_m+=speed_mps*dt;
    s.chemical_j+=chemical;s.shaft_j+=work;s.exhaust_j+=exhaust;s.ambient_loss_j+=loss;
    if(!std::isfinite(s.engine_c)||!std::isfinite(s.coolant_c)||!std::isfinite(s.thermal_residual_j))
        throw std::runtime_error("nonfinite thermal state");
    return s;
}
inline int coolant_bars(double c){
    // Spanish MSE8.0 manual resolves Portuguese eighth-segment typo.
    return c<=60.?1:std::clamp(1+static_cast<int>(std::ceil((c-60.)/10.)),1,8);
}
// Owner confirmed Portuguese fuel thresholds apply to Italian target.
// Separate warning lamp and last-segment flashing; not a single threshold.
inline constexpr double fuel_one_bar_l=3.4,fuel_warning_l=3.1,fuel_last_flash_l=2.2;
inline bool fuel_warning(double l){return l<fuel_warning_l;}
inline bool fuel_last_flash(double l){return l>0.&&l<fuel_last_flash_l;}
inline int fuel_bars(double l){
    // Intermediate thresholds remain interpolation, NOT measured sender map.
    if(l<=0.)return 0;
    if(l<=fuel_one_bar_l)return 1;
    return std::clamp(1+static_cast<int>(std::ceil(7.*(l-fuel_one_bar_l)/(tank_l-fuel_one_bar_l))),1,8);
}
}

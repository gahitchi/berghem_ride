// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "drivetrain.hpp"
#include <array>
#include <algorithm>
#include <cmath>
namespace br::zontes_candidate {
// Explicitly unqualified approximation. See engine evidence JSON for each
// source and assumption. No measured crank map or ECU limiter is asserted.
constexpr double pi=3.14159265358979323846;
constexpr double max_crank_torque_nm=13.;
constexpr double max_crank_power_w=10800.;
constexpr double idle_rpm=1550.; // intersection of conflicting manual ranges
struct Sample {double rpm,torque_nm;};
inline constexpr std::array<Sample,13> stock_dyno{{
    {3500.,8.55},
    {4000.,8.70},
    {4500.,9.15},
    {5000.,9.10},
    {5500.,9.38},
    {6000.,9.37},
    {6500.,9.43},
    {7000.,9.59},
    {7500.,9.62},
    {8000.,9.40},
    {8500.,9.15},
    {9000.,8.70},
    {9500.,8.02},
}};
inline DriveParameters parameters(){
    DriveParameters p;
    p.peak_torque_nm=max_crank_torque_nm;
    p.idle_rad_s=idle_rpm*2*pi/60.;
    // Owner-supplied Italian U manual p44 confirms nominal primary 3.333.
    // Tooth counts and physical target drivetrain are not measured.
    p.primary_ratio=3.333;
    p.final_ratio=43./14.;
    p.gear_ratios={2.917,1.938,1.474,1.238,1.043,.920};
    p.validate();
    return p;
}
inline double sample_dyno(double rpm){
    if(!std::isfinite(rpm)||rpm<0)throw std::invalid_argument("invalid RPM");
    if(rpm<=stock_dyno.front().rpm)return stock_dyno.front().torque_nm;
    if(rpm>=stock_dyno.back().rpm)return stock_dyno.back().torque_nm;
    for(std::size_t i=1;i<stock_dyno.size();++i){
        const auto a=stock_dyno[i-1],b=stock_dyno[i];
        if(rpm<=b.rpm)return a.torque_nm+(b.torque_nm-a.torque_nm)*(rpm-a.rpm)/(b.rpm-a.rpm);
    }
    throw std::logic_error("unreachable torque interpolation");
}
inline double candidate_torque_nm(double rpm,double limit_rpm){
    if(!std::isfinite(rpm)||rpm<0||!std::isfinite(limit_rpm)||limit_rpm<=stock_dyno.back().rpm)
        throw std::invalid_argument("invalid candidate RPM range");
    // Preserve measured shape only; normalization is not a drivetrain-loss
    // estimate. Use manufacturer peak ceilings, not a purported measured map.
    double peak=0.;
    for(auto s:stock_dyno)peak=std::max(peak,s.torque_nm);
    double torque=max_crank_torque_nm*sample_dyno(rpm)/peak;
    if(rpm<stock_dyno.front().rpm){
        // No measured low-speed curve. Hold first sample, explicitly provisional.
    }
    if(rpm>stock_dyno.back().rpm)
        torque*=std::clamp((limit_rpm-rpm)/(limit_rpm-stock_dyno.back().rpm),0.,1.);
    const double omega=rpm*2*pi/60.;
    if(omega>0)torque=std::min(torque,max_crank_power_w/omega);
    return std::clamp(torque,0.,max_crank_torque_nm);
}
}

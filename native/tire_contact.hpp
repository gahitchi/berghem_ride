// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "core.hpp"
#include <optional>
namespace br {
// All parameters are explicit SI values. No fallback from incomplete bike data.
// This is an uncalibrated engineering model, not an admitted Zontes tire.
struct TireParameters{
    double outer_radius_m{},crown_radius_m{};
    double normal_stiffness_n_m{},normal_damping_ns_m{},max_deflection_m{};
    double reference_load_n{},max_load_n{};
    double mu_longitudinal{},mu_lateral{},load_sensitivity{};
    double longitudinal_stiffness_n{},cornering_stiffness_n_rad{},camber_stiffness_n_rad{};
    double tangential_stiffness_n_m{},regularization_speed_m_s{};
    void validate() const;
};
struct TirePlane{
    Vec3 point,normal,velocity; // local SI, unit outward normal; velocity at plane point
    double grip_scale{}; // explicit synthetic/qualified surface parameter
    std::uint32_t source_key{},material{};
};
struct TireKinematics{
    Vec3 center,axle,linear_velocity,angular_velocity;
    // Unit axle points to rider right. For an upright wheel going +X, axle +Z
    // and angular velocity -Z. World-space velocities, not hinge-relative spin.
};
struct TireProjection{
    Vec3 undeformed_arm,point;
    double compression_m{},radial_factor{};
};
TireProjection project_tread(const TireParameters&,const TireKinematics&,Vec3 plane_point,Vec3 plane_normal);
struct TireMemory{
    bool attached{};
    Vec3 bristle_world; // elastic tangential displacement (m), stored in world coordinates
};
struct TireResult{
    bool contact{};
    Vec3 point,normal,forward,right,force,torque_about_center;
    double deflection_m{},deflection_rate_m_s{},normal_load_n{};
    double camber_rad{},longitudinal_speed_m_s{},lateral_speed_m_s{},rolling_speed_m_s{};
    double slip_ratio{},slip_angle_rad{},relaxed_longitudinal{},relaxed_lateral{};
    double longitudinal_force_n{},lateral_force_n{},mu_x{},mu_y{},friction_utilization{};
    double normal_elastic_energy_j{},tangential_power_w{};
    Vec3 bristle_world;
    double tangential_elastic_energy_j{},tangential_energy_change_j{},tangential_work_j{};
    double tangential_dissipation_j{},camber_input_work_j{},tangential_energy_residual_j{};
    bool sliding{}; // friction-envelope return mapping active, not exact rigid stiction
    std::uint32_t source_key{},material{};
    TireMemory next;
};
// Evaluate one candidate support plane. Caller resolves mesh support and
// chooses a single physical contact; never sum this model over ray samples.
// Pure function: commit next memory only after accepting the simulation step.
TireResult evaluate_tire(const TireParameters&,const TireKinematics&,
                         const std::optional<TirePlane>&,const TireMemory&,double dt);
TireParameters synthetic_tire_parameters();
}

// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "world_mesh.hpp"
#include "tire_contact.hpp"
#include "drivetrain.hpp"
#include "rider_balance.hpp"
#include <memory>
#include <string_view>
namespace br {
enum class RigPart:std::size_t {chassis,steering_head,fork_lower,swingarm,front_wheel,rear_wheel,count};
inline constexpr std::size_t rig_body_count=static_cast<std::size_t>(RigPart::count);
inline constexpr std::array<std::string_view,rig_body_count> rig_part_names{
    "chassis","steering_head","fork_lower","swingarm","front_wheel","rear_wheel"};
// Geometry constants describe the synthetic collision primitives, in body-local axes.
inline constexpr std::array<Vec3,4> rig_box_half_extents{{
    {.38,.19,.15},{.065,.21,.09},{.06,.19,.08},{.23,.045,.09}}};
inline constexpr double rig_wheel_radius=.30,rig_wheel_half_width=.055;
inline constexpr double rig_max_steer_torque_nm=12,rig_max_drive_torque_nm=60;
inline constexpr double rig_max_front_brake_nm=100,rig_max_rear_brake_nm=60;
struct RigControl{
    std::uint64_t tick{};
    double steer{},drive{},front_brake{},rear_brake{};
    unsigned gear{};
    double clutch_engagement{};
    bool ignition{true},starter{};
    void validate() const{
        const auto unit=[](double x){return std::isfinite(x)&&x>=0&&x<=1;};
        if(!std::isfinite(steer)||steer<-1||steer>1||!unit(drive)||!unit(front_brake)||!unit(rear_brake)||gear>6||!unit(clutch_engagement))
            throw std::invalid_argument("invalid synthetic rig control");
    }
};
struct RigActuation{
    double steer_torque_nm{},drive_torque_nm{},front_brake_limit_nm{},rear_brake_limit_nm{};
    double front_brake_impulse_nms{},rear_brake_impulse_nms{};
};
struct RigBodyState{
    Vec3 position,linear_velocity,angular_velocity;
    std::array<double,4> rotation_xyzw{};
    double mass_kg{};
};
struct RigSpringState{
    double length_m{},rate_m_s{},force_n{},elastic_energy_j{};
};
enum class RigContactMode {primitive,rounded_tread};
struct RigTireTelemetry{
    bool evaluated{};
    std::uint64_t input_tick{};
    std::uint32_t triangle_index{};
    TireResult result;
    std::uint32_t candidate_count{},penetrating_candidates{},source_zone{},material{};
    Vec3 support_normal;
    double support_compression_m{},grip_scale{};
};
struct RigSnapshot{
    std::uint64_t tick{};
    std::array<RigBodyState,rig_body_count> bodies{};
    RigSpringState front,rear;
    double steering_rad{},fork_displacement_m{},swingarm_rad{};
    double front_spin_rad_s{},rear_spin_rad_s{};
    Vec3 center_of_mass;
    RigActuation actuation;
    bool balance_enabled{},balance_evaluated{};
    BalanceResult balance;
    bool drivetrain_enabled{};
    bool drivetrain_evaluated{};
    DriveState drivetrain_state;
    DriveResult drivetrain_last;
    RigContactMode contact_mode{RigContactMode::primitive};
    std::uint32_t station{1};
    std::array<RigTireTelemetry,2> tires{}; // front, rear
    double total_mass_kg{},translational_kinetic_j{},gravitational_potential_j{};
};
struct RigInit{
    // Flat station retains explicit rear ground reference. Other stations use
    // fixed documented diagnostic spawn poses; no geographic spawn.
    Vec3 ground_reference{10,0,0};
    double initial_speed_m_s{};
    RigContactMode contact_mode{RigContactMode::primitive};
    std::uint32_t station{1};
    bool drivetrain_enabled{};
    bool cold_start{};
    bool rider_balance{};
};
// Synthetic mechanical rig, NOT the Zontes or production bike. Fixed
// parameters have no conversion path from the incomplete Zontes profile.
class SyntheticBikeRig {
    struct Impl;
    std::unique_ptr<Impl> p_;
public:
    explicit SyntheticBikeRig(WorldMesh engineering_ground,RigInit init={});
    ~SyntheticBikeRig();
    SyntheticBikeRig(const SyntheticBikeRig&)=delete;
    SyntheticBikeRig& operator=(const SyntheticBikeRig&)=delete;
    void step();
    void step(const RigControl& control);
    RigSnapshot snapshot() const;
    const WorldMesh& ground() const;
};
}

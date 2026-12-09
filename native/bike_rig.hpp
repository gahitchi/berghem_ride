// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "world_mesh.hpp"
#include <memory>
#include <string_view>
namespace br {
enum class RigPart:std::size_t {chassis,steering_head,fork_lower,swingarm,front_wheel,rear_wheel,count};
inline constexpr std::size_t rig_body_count=static_cast<std::size_t>(RigPart::count);
inline constexpr std::array<std::string_view,rig_body_count> rig_part_names{
    "chassis","steering_head","fork_lower","swingarm","front_wheel","rear_wheel"};
struct RigBodyState{
    Vec3 position,linear_velocity,angular_velocity;
    std::array<double,4> rotation_xyzw{};
    double mass_kg{};
};
struct RigSpringState{
    double length_m{},rate_m_s{},force_n{},elastic_energy_j{};
};
struct RigSnapshot{
    std::uint64_t tick{};
    std::array<RigBodyState,rig_body_count> bodies{};
    RigSpringState front,rear;
    double steering_rad{},fork_displacement_m{},swingarm_rad{};
    double front_spin_rad_s{},rear_spin_rad_s{};
    Vec3 center_of_mass;
    double total_mass_kg{},translational_kinetic_j{},gravitational_potential_j{};
};
struct RigInit{
    // Ground reference under rear axle, +X forward. Flat straight only.
    Vec3 ground_reference{10,0,0};
    double initial_speed_m_s{};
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
    RigSnapshot snapshot() const;
    const WorldMesh& ground() const;
};
}

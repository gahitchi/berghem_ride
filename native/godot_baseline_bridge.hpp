// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "godot_mesh_bridge.hpp"
#include "jolt_bike_baseline.hpp"
namespace br {
class BRJoltBike : public godot::RefCounted {
    GDCLASS(BRJoltBike,godot::RefCounted)
    std::unique_ptr<br_baseline::Baseline> world_;
    WorldMesh mesh_;
    bool faulted_{};
protected:
    static void _bind_methods();
public:
    bool load_ground(const godot::PackedByteArray& data,const godot::String& sha,double speed,bool assist);
    bool load_road_preview(const godot::PackedByteArray& data,const godot::String& sha,double speed,bool assist,double rear_x,double rear_z,double forward_x,double forward_z,bool powertrain_candidate=false,double rear_preload_m=.010,bool use_abs=true,bool require_all_triangles=false,bool rider_steering=false,bool road_dynamics=false,bool response02=false,bool physics03=false,int damage=0);
    bool configure_contact(double front_kpa,double rear_kpa,double grip);
    bool load_facade_collision(const godot::PackedByteArray& data,const godot::String& sha);
    bool load_pedestrian_support(const godot::PackedByteArray& data,const godot::String& sha);
    bool load_terrain_support(const godot::PackedByteArray& data,const godot::String& sha,bool corridor_part=false);
    int support_below(godot::Vector3 point,double distance) const;
    bool step_ticks(int64_t expected_tick,int count,double steer,double throttle,double front,double rear,int gear,double clutch,bool powered=true,bool kill_enabled=true,bool starter=false,bool stand_down=false,int lamps=0,int feet=0);
    godot::Dictionary snapshot() const;
    godot::Ref<godot::ArrayMesh> render_ground() const;
    godot::Ref<godot::ArrayMesh> render_road_overlay(const godot::PackedByteArray& data,const godot::String& sha) const;
};
}

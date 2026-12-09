// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "bike_rig.hpp"
#include <godot_cpp/variant/array.hpp>
#include "godot_mesh_bridge.hpp"
namespace br {
class BRSyntheticRig : public godot::RefCounted{
    GDCLASS(BRSyntheticRig,godot::RefCounted)
    std::unique_ptr<SyntheticBikeRig> rig_;
    bool faulted_{};
protected:
    static void _bind_methods();
public:
    bool load_station(const godot::PackedByteArray& data,const godot::String& sha,double speed,bool rounded,int station);
    bool load_ground_mode(const godot::PackedByteArray& data,const godot::String& sha,double speed,bool rounded);
    bool load_ground(const godot::PackedByteArray& data,const godot::String& sha,double speed);
    bool step_ticks(int64_t expected_tick,int count,double steer,double drive,double front_brake,double rear_brake);
    godot::Dictionary snapshot() const;
    godot::Array geometry() const;
    godot::Ref<godot::ArrayMesh> render_ground() const;
};
}

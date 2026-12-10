// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "bike_rig.hpp"
#include <godot_cpp/variant/array.hpp>
#include "godot_mesh_bridge.hpp"
namespace br {
class BRSyntheticRig : public godot::RefCounted{
    GDCLASS(BRSyntheticRig,godot::RefCounted)
    std::unique_ptr<SyntheticBikeRig> rig_;
    bool faulted_{},rider_body_{},rider_feet_{};
    bool step_control(int64_t expected_tick,int count,double steer,double drive,double front_brake,double rear_brake,int gear,double clutch,bool drivetrain,bool ignition,bool starter,double rider_left=0,double rider_forward=0,int foot_mask=0);
protected:
    static void _bind_methods();
public:
    bool load_station_feet(const godot::PackedByteArray& data,const godot::String& sha,double speed,bool rounded,int station,bool drivetrain,bool balance,bool rider_body,bool rider_feet);
    bool load_station_full(const godot::PackedByteArray& data,const godot::String& sha,double speed,bool rounded,int station,bool drivetrain,bool balance,bool rider_body);
    bool load_station_rider(const godot::PackedByteArray& data,const godot::String& sha,double speed,bool rounded,int station,bool drivetrain,bool balance);
    bool load_station_mode(const godot::PackedByteArray& data,const godot::String& sha,double speed,bool rounded,int station,bool drivetrain);
    bool load_station(const godot::PackedByteArray& data,const godot::String& sha,double speed,bool rounded,int station);
    bool load_ground_mode(const godot::PackedByteArray& data,const godot::String& sha,double speed,bool rounded);
    bool load_ground(const godot::PackedByteArray& data,const godot::String& sha,double speed);
    bool step_ticks(int64_t expected_tick,int count,double steer,double drive,double front_brake,double rear_brake);
    bool step_drive_ticks(int64_t expected_tick,int count,double steer,double throttle,double front_brake,double rear_brake,int gear,double clutch);
    bool step_power_ticks(int64_t expected_tick,int count,double steer,double throttle,double front_brake,double rear_brake,int gear,double clutch,bool ignition,bool starter);
    bool step_rider_ticks(int64_t expected_tick,int count,double steer,double drive,double front_brake,double rear_brake,int gear,double clutch,bool drivetrain,bool ignition,bool starter,double rider_left,double rider_forward);
    bool step_feet_ticks(int64_t expected_tick,int count,double steer,double drive,double front_brake,double rear_brake,int gear,double clutch,bool drivetrain,bool ignition,bool starter,double rider_left,double rider_forward,int foot_mask);
    godot::Dictionary snapshot() const;
    godot::Array geometry() const;
    godot::Ref<godot::ArrayMesh> render_ground() const;
};
}

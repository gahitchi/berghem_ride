// SPDX-License-Identifier: GPL-3.0-only
#include "godot_rig_bridge.hpp"
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/variant/array.hpp>
#include <godot_cpp/variant/quaternion.hpp>
#include <godot_cpp/variant/utility_functions.hpp>
using namespace godot;
namespace {
Vector3 v3(br::Vec3 v){return Vector3(v.x,v.y,v.z);}
Dictionary spring(const br::RigSpringState& s){
    Dictionary d;d["length_m"]=s.length_m;d["rate_m_s"]=s.rate_m_s;
    d["force_n"]=s.force_n;d["elastic_energy_j"]=s.elastic_energy_j;return d;
}
}
namespace br {
void BRSyntheticRig::_bind_methods(){
    ClassDB::bind_method(D_METHOD("load_ground","data","sha","speed"),&BRSyntheticRig::load_ground);
    ClassDB::bind_method(D_METHOD("load_station_feet","data","sha","speed","rounded","station","drivetrain","balance","rider_body","rider_feet"),&BRSyntheticRig::load_station_feet);
    ClassDB::bind_method(D_METHOD("load_station_full","data","sha","speed","rounded","station","drivetrain","balance","rider_body"),&BRSyntheticRig::load_station_full);
    ClassDB::bind_method(D_METHOD("load_station_rider","data","sha","speed","rounded","station","drivetrain","balance"),&BRSyntheticRig::load_station_rider);
    ClassDB::bind_method(D_METHOD("load_station_mode","data","sha","speed","rounded","station","drivetrain"),&BRSyntheticRig::load_station_mode);
    ClassDB::bind_method(D_METHOD("load_station","data","sha","speed","rounded","station"),&BRSyntheticRig::load_station);
    ClassDB::bind_method(D_METHOD("load_ground_mode","data","sha","speed","rounded"),&BRSyntheticRig::load_ground_mode);
    ClassDB::bind_method(D_METHOD("step_ticks","expected_tick","count","steer","drive","front_brake","rear_brake"),&BRSyntheticRig::step_ticks);
    ClassDB::bind_method(D_METHOD("step_drive_ticks","expected_tick","count","steer","throttle","front_brake","rear_brake","gear","clutch"),&BRSyntheticRig::step_drive_ticks);
    ClassDB::bind_method(D_METHOD("step_power_ticks","expected_tick","count","steer","throttle","front_brake","rear_brake","gear","clutch","ignition","starter"),&BRSyntheticRig::step_power_ticks);
    ClassDB::bind_method(D_METHOD("step_rider_ticks","expected_tick","count","steer","drive","front_brake","rear_brake","gear","clutch","drivetrain","ignition","starter","rider_left","rider_forward"),&BRSyntheticRig::step_rider_ticks);
    ClassDB::bind_method(D_METHOD("step_feet_ticks","expected_tick","count","steer","drive","front_brake","rear_brake","gear","clutch","drivetrain","ignition","starter","rider_left","rider_forward","foot_mask"),&BRSyntheticRig::step_feet_ticks);
    ClassDB::bind_method(D_METHOD("snapshot"),&BRSyntheticRig::snapshot);
    ClassDB::bind_method(D_METHOD("geometry"),&BRSyntheticRig::geometry);
    ClassDB::bind_method(D_METHOD("render_ground"),&BRSyntheticRig::render_ground);
}
bool BRSyntheticRig::load_ground(const PackedByteArray& data,const String& sha,double speed){
    return load_ground_mode(data,sha,speed,false);
}
bool BRSyntheticRig::load_ground_mode(const PackedByteArray& data,const String& sha,double speed,bool rounded){
    return load_station(data,sha,speed,rounded,1);
}
bool BRSyntheticRig::load_station(const PackedByteArray& data,const String& sha,double speed,bool rounded,int station){
    return load_station_mode(data,sha,speed,rounded,station,false);
}
bool BRSyntheticRig::load_station_mode(const PackedByteArray& data,const String& sha,double speed,bool rounded,int station,bool drivetrain){
    return load_station_rider(data,sha,speed,rounded,station,drivetrain,false);
}
bool BRSyntheticRig::load_station_rider(const PackedByteArray& data,const String& sha,double speed,bool rounded,int station,bool drivetrain,bool balance){
    return load_station_full(data,sha,speed,rounded,station,drivetrain,balance,false);
}
bool BRSyntheticRig::load_station_full(const PackedByteArray& data,const String& sha,double speed,bool rounded,int station,bool drivetrain,bool balance,bool rider_body){
    return load_station_feet(data,sha,speed,rounded,station,drivetrain,balance,rider_body,false);
}
bool BRSyntheticRig::load_station_feet(const PackedByteArray& data,const String& sha,double speed,bool rounded,int station,bool drivetrain,bool balance,bool rider_body,bool rider_feet){
    rig_.reset();faulted_=false;rider_body_=false;rider_feet_=false;
    try{
        if(station<1||station>10)throw std::invalid_argument("invalid station");
        rig_=std::make_unique<SyntheticBikeRig>(decode_checked_payload(data,sha),RigInit{.initial_speed_m_s=speed,.contact_mode=rounded?RigContactMode::rounded_tread:RigContactMode::primitive,.station=static_cast<std::uint32_t>(station),.drivetrain_enabled=drivetrain,.rider_balance=balance,.rider_body=rider_body,.rider_feet=rider_feet});
        rider_feet_=rider_feet;
        rider_body_=rider_body;
        return true;
    }catch(const std::exception& e){
        faulted_=true;UtilityFunctions::push_error(String("Synthetic rig rejected: ")+String(e.what()));return false;
    }
}
bool BRSyntheticRig::step_ticks(int64_t expected_tick,int count,double steer,double drive,double front_brake,double rear_brake){
    return step_control(expected_tick,count,steer,drive,front_brake,rear_brake,0,0,false,true,false);
}
bool BRSyntheticRig::step_drive_ticks(int64_t expected_tick,int count,double steer,double throttle,double front_brake,double rear_brake,int gear,double clutch){
    return step_control(expected_tick,count,steer,throttle,front_brake,rear_brake,gear,clutch,true,true,false);
}
bool BRSyntheticRig::step_power_ticks(int64_t expected_tick,int count,double steer,double throttle,double front_brake,double rear_brake,int gear,double clutch,bool ignition,bool starter){
    return step_control(expected_tick,count,steer,throttle,front_brake,rear_brake,gear,clutch,true,ignition,starter);
}
bool BRSyntheticRig::step_rider_ticks(int64_t expected_tick,int count,double steer,double drive,double front_brake,double rear_brake,int gear,double clutch,bool drivetrain,bool ignition,bool starter,double rider_left,double rider_forward){
    return step_control(expected_tick,count,steer,drive,front_brake,rear_brake,gear,clutch,drivetrain,ignition,starter,rider_left,rider_forward);
}
bool BRSyntheticRig::step_feet_ticks(int64_t expected_tick,int count,double steer,double drive,double front_brake,double rear_brake,int gear,double clutch,bool drivetrain,bool ignition,bool starter,double rider_left,double rider_forward,int foot_mask){
    return step_control(expected_tick,count,steer,drive,front_brake,rear_brake,gear,clutch,drivetrain,ignition,starter,rider_left,rider_forward,foot_mask);
}
bool BRSyntheticRig::step_control(int64_t expected_tick,int count,double steer,double drive,double front_brake,double rear_brake,int gear,double clutch,bool drivetrain,bool ignition,bool starter,double rider_left,double rider_forward,int foot_mask){
    if(!rig_||faulted_||expected_tick<0||count<1||count>240||gear<0||gear>6||foot_mask<0||foot_mask>3||(!rider_feet_&&foot_mask!=0))return false;
    RigControl c{static_cast<std::uint64_t>(expected_tick),steer,drive,front_brake,rear_brake,static_cast<unsigned>(gear),clutch,ignition,starter,rider_left,rider_forward,static_cast<unsigned>(foot_mask)};
    if(!rider_body_&&(rider_left!=0||rider_forward!=0))return false;
    if(!drivetrain&&(gear!=0||clutch!=0||!ignition||starter))return false;
    // Reject invalid input without advancing or invalidating an otherwise healthy rig.
    try{c.validate();}catch(const std::invalid_argument&){return false;}
    try{
        const auto before=rig_->snapshot();
        if(c.tick!=before.tick||drivetrain!=before.drivetrain_enabled)return false;
        if(drivetrain&&c.gear!=before.drivetrain_state.gear&&c.clutch_engagement!=0)return false;
        for(int i=0;i<count;++i){rig_->step(c);++c.tick;}
        return true;
    }catch(const std::exception& e){
        faulted_=true;UtilityFunctions::push_error(String("Synthetic rig step failed: ")+String(e.what()));return false;
    }
}
Array BRSyntheticRig::geometry() const{
    Array result;
    for(std::size_t i=0;i<(rider_feet_?rig_max_body_count:(rider_body_?rig_rider_body_count:rig_body_count));++i){
        Dictionary d;d["name"]=String(rig_part_names[i].data());
        if(i<rig_box_half_extents.size()){
            const auto p=rig_box_half_extents[i];
            d["kind"]="box";d["size"]=Vector3(p.x*2,p.y*2,p.z*2);
        }else if(i>=rig_body_count){
            const auto p=i<rig_rider_body_count?rider_box_half_extents[i-rig_body_count]:leg_box_half_extents[(i-rig_rider_body_count)%4];
            d["kind"]="box";d["size"]=Vector3(p.x*2,p.y*2,p.z*2);
        }else{
            d["kind"]="cylinder";d["radius"]=rig_wheel_radius;d["height"]=rig_wheel_half_width*2;
        }
        result.append(d);
    }
    return result;
}
Ref<ArrayMesh> BRSyntheticRig::render_ground() const{
    return rig_?build_render_mesh(rig_->ground()):Ref<ArrayMesh>();
}
Dictionary BRSyntheticRig::snapshot() const{
    Dictionary d;d["valid"]=false;d["faulted"]=faulted_;d["gameplay_verified"]=false;d["zontes_admitted"]=false;
    if(!rig_||faulted_)return d;
    try{
        const auto s=rig_->snapshot();Array bodies;
        for(std::size_t i=0;i<s.bodies.size();++i){
            const auto& b=s.bodies[i];const auto& q=b.rotation_xyzw;
            Dictionary row;row["name"]=String(rig_part_names[i].data());row["position"]=v3(b.position);
            row["rotation"]=Quaternion(q[0],q[1],q[2],q[3]);
            row["velocity"]=v3(b.linear_velocity);row["angular_velocity"]=v3(b.angular_velocity);row["mass_kg"]=b.mass_kg;
            bodies.append(row);
        }
        Dictionary a;
        a["steer_torque_nm"]=s.actuation.steer_torque_nm;a["drive_torque_nm"]=s.actuation.drive_torque_nm;
        a["front_brake_limit_nm"]=s.actuation.front_brake_limit_nm;a["rear_brake_limit_nm"]=s.actuation.rear_brake_limit_nm;
        a["front_brake_impulse_nms"]=s.actuation.front_brake_impulse_nms;a["rear_brake_impulse_nms"]=s.actuation.rear_brake_impulse_nms;
        Dictionary rider;
        rider["enabled"]=s.rider_body_enabled;rider["evaluated"]=s.posture_evaluated;
        rider["mass_kg"]=s.rider_mass_kg;rider["center_of_mass"]=v3(s.rider_center_of_mass);
        rider["combined_com_chassis_local"]=v3(s.combined_com_chassis_local);
        const auto axis=[](const PostureResult& p){
            Dictionary a;
            a["command"]=p.command;
            a["target_rad"]=p.target_rad;
            a["angle_rad"]=p.angle_rad;
            a["rate_rad_s"]=p.rate_rad_s;
            a["torque_nm"]=p.torque_nm;
            a["power_w"]=p.power_w;
            a["limited"]=p.limited;
            return a;
        };
        rider["roll"]=axis(s.posture.roll);rider["pitch"]=axis(s.posture.pitch);
        rider["feet_enabled"]=s.rider_feet_enabled;rider["feet_evaluated"]=s.feet_evaluated;
        Array feet;
        for(const auto& foot:s.feet){
            Dictionary a;
            a["deployment"]=foot.gate.deployment;a["requested"]=foot.gate.requested;
            a["speed_blocked"]=foot.gate.speed_blocked;a["upright_blocked"]=foot.gate.upright_blocked;
            a["ground_contact_candidate"]=foot.ground_contact_candidate;
            Array joints;
            for(const auto& joint:foot.joints)joints.append(axis(joint));
            a["joints"]=joints;feet.append(a);
        }
        rider["feet"]=feet;
        d["rider"]=rider;
        Dictionary balance;
        const auto& z=s.balance;
        balance["enabled"]=s.balance_enabled;balance["evaluated"]=s.balance_evaluated;
        balance["gate"]=String(balance_gate_name(z.gate));
        balance["blend"]=z.blend;
        balance["target_lean_rad"]=z.target_lean_rad;
        balance["feedforward_steer_rad"]=z.feedforward_steer_rad;
        balance["target_steer_rad"]=z.target_steer_rad;
        balance["torque_nm"]=z.torque_nm;
        balance["unsaturated_torque_nm"]=z.unsaturated_torque_nm;
        balance["instantaneous_work_w"]=z.instantaneous_work_w;
        balance["torque_limited"]=z.torque_limited;
        balance["turn"]=z.input.turn;
        balance["speed_m_s"]=z.input.speed_m_s;
        balance["lean_rad"]=z.input.lean_rad;
        balance["roll_rate_rad_s"]=z.input.roll_rate_rad_s;
        balance["steer_rad"]=z.input.steer_rad;
        balance["steer_rate_rad_s"]=z.input.steer_rate_rad_s;
        balance["both_loaded"]=z.input.both_loaded;
        balance["upright_frame"]=z.input.upright_frame;
        d["balance"]=balance;
        d["drivetrain_enabled"]=s.drivetrain_enabled;
        Dictionary drive;
        const auto& q=s.drivetrain_last;
        drive["evaluated"]=s.drivetrain_evaluated;
        drive["engine_rad_s"]=s.drivetrain_state.engine_rad_s;
        drive["gear"]=static_cast<int64_t>(s.drivetrain_state.gear);
        drive["ratio"]=q.ratio;drive["throttle"]=q.throttle;drive["clutch_engagement"]=q.clutch_engagement;
        drive["wheel_forward_rad_s"]=q.wheel_forward_rad_s;
        drive["combustion_nm"]=q.combustion_nm;drive["drag_nm"]=q.drag_nm;
        drive["clutch_nm"]=q.clutch_nm;drive["wheel_nm"]=q.wheel_nm;
        drive["clutch_loss_j"]=q.clutch_loss_j;drive["drag_loss_j"]=q.drag_loss_j;
        drive["combustion_work_j"]=q.combustion_work_j;drive["wheel_work_j"]=q.wheel_work_j;
        drive["engine_energy_change_j"]=q.engine_energy_change_j;
        drive["energy_residual_j"]=q.energy_residual_j;
        drive["firing"]=s.drivetrain_state.firing;drive["ignition"]=s.drivetrain_state.ignition;
        drive["starter_nm"]=q.starter_nm;
        drive["starter_work_j"]=q.starter_work_j;
        drive["stop_reaction_nm"]=q.stop_reaction_nm;
        drive["starter_requested"]=q.starter_requested;
        drive["starter_active"]=q.starter_active;
        drive["starter_interlocked"]=q.starter_interlocked;
        drive["stalled_this_tick"]=q.stalled_this_tick;
        drive["started_this_tick"]=q.started_this_tick;
        drive["zero_stop"]=q.zero_stop;
        d["drivetrain"]=drive;
        d["tick"]=static_cast<int64_t>(s.tick);d["bodies"]=bodies;d["center_of_mass"]=v3(s.center_of_mass);
        d["mass_kg"]=s.total_mass_kg;d["steering_rad"]=s.steering_rad;d["fork_displacement_m"]=s.fork_displacement_m;
        d["swingarm_rad"]=s.swingarm_rad;d["front_spin_rad_s"]=s.front_spin_rad_s;d["rear_spin_rad_s"]=s.rear_spin_rad_s;
        d["front"]=spring(s.front);d["rear"]=spring(s.rear);d["actuation"]=a;
        d["translational_kinetic_j"]=s.translational_kinetic_j;d["gravitational_potential_j"]=s.gravitational_potential_j;
        Array tires;
        for(const auto& t:s.tires){
            const auto& r=t.result;Dictionary row;
            row["evaluated"]=t.evaluated;row["input_tick"]=static_cast<int64_t>(t.input_tick);
            row["triangle_index"]=static_cast<int64_t>(t.triangle_index);
            row["contact"]=r.contact;row["point"]=v3(r.point);row["force"]=v3(r.force);
            row["load_n"]=r.normal_load_n;row["slip_ratio"]=r.slip_ratio;row["slip_angle_rad"]=r.slip_angle_rad;
            row["camber_rad"]=r.camber_rad;row["deflection_m"]=r.deflection_m;
            row["friction_utilization"]=r.friction_utilization;row["tangential_power_w"]=r.tangential_power_w;
            row["sliding"]=r.sliding;row["bristle_world"]=v3(r.bristle_world);
            row["tangential_elastic_energy_j"]=r.tangential_elastic_energy_j;
            row["tangential_energy_change_j"]=r.tangential_energy_change_j;
            row["tangential_work_j"]=r.tangential_work_j;
            row["tangential_dissipation_j"]=r.tangential_dissipation_j;
            row["camber_input_work_j"]=r.camber_input_work_j;
            row["tangential_energy_residual_j"]=r.tangential_energy_residual_j;
            row["candidate_count"]=static_cast<int64_t>(t.candidate_count);row["penetrating_candidates"]=static_cast<int64_t>(t.penetrating_candidates);
            row["source_zone"]=static_cast<int64_t>(t.source_zone);row["material"]=static_cast<int64_t>(t.material);
            row["support_normal"]=v3(t.support_normal);row["support_compression_m"]=t.support_compression_m;row["grip_scale"]=t.grip_scale;
            tires.append(row);
        }
        d["contact_mode"]=s.contact_mode==RigContactMode::rounded_tread?"rounded_tread":"primitive";
        d["station"]=static_cast<int64_t>(s.station);
        d["tires"]=tires;
        d["valid"]=true;
    }catch(const std::exception& e){UtilityFunctions::push_error(String("Synthetic rig snapshot rejected: ")+String(e.what()));}
    return d;
}
}

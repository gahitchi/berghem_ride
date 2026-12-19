// SPDX-License-Identifier: GPL-3.0-only
#include "godot_baseline_bridge.hpp"
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/variant/array.hpp>
#include <godot_cpp/variant/quaternion.hpp>
#include <godot_cpp/variant/utility_functions.hpp>
using namespace godot;
namespace {
Vector3 v3(br::Vec3 v){return Vector3(v.x,v.y,v.z);}
Dictionary pose(const br_baseline::Pose& p){
    Dictionary d;d["position"]=v3(p.position);
    d["rotation"]=Quaternion(p.rotation[0],p.rotation[1],p.rotation[2],p.rotation[3]);return d;
}
}
namespace br {
void BRJoltBike::_bind_methods(){
    ClassDB::bind_method(D_METHOD("load_ground","data","sha","speed","assist"),&BRJoltBike::load_ground);
    ClassDB::bind_method(D_METHOD("load_road_preview","data","sha","speed","assist","rear_x","rear_z","forward_x","forward_z","powertrain_candidate","rear_preload_m","use_abs","require_all_triangles","rider_steering","road_dynamics","response02","physics03","damage"),&BRJoltBike::load_road_preview,DEFVAL(false),DEFVAL(.010),DEFVAL(true),DEFVAL(false),DEFVAL(false),DEFVAL(false),DEFVAL(false),DEFVAL(false),DEFVAL(0));
    ClassDB::bind_method(D_METHOD("configure_contact","front_kpa","rear_kpa","grip"),&BRJoltBike::configure_contact);
    ClassDB::bind_method(D_METHOD("step_ticks","expected_tick","count","steer","throttle","front","rear","gear","clutch","powered","kill_enabled","starter","stand_down","lamps","feet"),&BRJoltBike::step_ticks,DEFVAL(true),DEFVAL(true),DEFVAL(false),DEFVAL(false),DEFVAL(0),DEFVAL(0));
    ClassDB::bind_method(D_METHOD("load_facade_collision","data","sha"),&BRJoltBike::load_facade_collision);
    ClassDB::bind_method(D_METHOD("load_pedestrian_support","data","sha"),&BRJoltBike::load_pedestrian_support);
    ClassDB::bind_method(D_METHOD("load_terrain_support","data","sha","corridor_part"),&BRJoltBike::load_terrain_support,DEFVAL(false));
    ClassDB::bind_method(D_METHOD("support_below","point","distance"),&BRJoltBike::support_below);
    ClassDB::bind_method(D_METHOD("snapshot"),&BRJoltBike::snapshot);
    ClassDB::bind_method(D_METHOD("render_ground"),&BRJoltBike::render_ground);
    ClassDB::bind_method(D_METHOD("render_road_overlay","data","sha"),&BRJoltBike::render_road_overlay);
}
bool BRJoltBike::load_ground(const PackedByteArray& data,const String& sha,double speed,bool assist){
    world_.reset();faulted_=false;
    try{
        mesh_=decode_checked_payload(data,sha);
        ensure_jolt_runtime();
        world_=std::make_unique<br_baseline::Baseline>(mesh_,speed,assist);
        return true;
    }catch(const std::exception& e){faulted_=true;UtilityFunctions::push_error(String("Baseline load rejected: ")+String(e.what()));return false;}
}
bool BRJoltBike::load_road_preview(const PackedByteArray& data,const String& sha,double speed,bool assist,double rear_x,double rear_z,double forward_x,double forward_z,bool powertrain_candidate,double rear_preload_m,bool use_abs,bool require_all_triangles,bool rider_steering,bool road_dynamics,bool response02,bool physics03,int damage){
    world_.reset();faulted_=false;
    try{
        mesh_=decode_checked_payload(data,sha);
        const br_baseline::RoadSpawn spawn{rear_x,rear_z,forward_x,forward_z};
        ensure_jolt_runtime();
        world_=std::make_unique<br_baseline::Baseline>(mesh_,speed,assist,&spawn,powertrain_candidate,rear_preload_m,use_abs,require_all_triangles,rider_steering,road_dynamics,response02,physics03,damage);
        return true;
    }catch(const std::exception& e){faulted_=true;UtilityFunctions::push_error(String("Road preview load rejected: ")+String(e.what()));return false;}
}
bool BRJoltBike::configure_contact(double front_kpa,double rear_kpa,double grip){
    return world_&&!faulted_&&world_->configure_contact(front_kpa,rear_kpa,grip);
}
bool BRJoltBike::load_facade_collision(const PackedByteArray& data,const String& sha){
    if(!world_||faulted_||!world_->uses_candidate_powertrain())return false;
    try{
        const auto q=decode_checked_payload(data,sha);
        if(q.origin.east!=mesh_.origin.east||q.origin.north!=mesh_.origin.north||q.origin.height!=mesh_.origin.height)
            throw std::invalid_argument("facade frame mismatch");
        world_->add_facade_collision(q);
        return true;
    }catch(const std::exception& e){faulted_=true;UtilityFunctions::push_error(String("Facade collision rejected: ")+String(e.what()));return false;}
}
bool BRJoltBike::load_pedestrian_support(const PackedByteArray& data,const String& sha){
    if(!world_||faulted_||mesh_.version!=1)return false;
    try{
        const auto q=decode_checked_payload(data,sha);
        if(q.origin.east!=mesh_.origin.east||q.origin.north!=mesh_.origin.north||q.origin.height!=mesh_.origin.height)
            throw std::invalid_argument("support frame mismatch");
        world_->add_pedestrian_support(q);
        return true;
    }catch(const std::exception& e){faulted_=true;UtilityFunctions::push_error(String("Support rejected: ")+String(e.what()));return false;}
}
bool BRJoltBike::load_terrain_support(const PackedByteArray& data,const String& sha,bool corridor_part){
    if(!world_||faulted_||mesh_.version!=(corridor_part?2u:1u))return false;
    try{
        const auto q=decode_checked_payload(data,sha);
        if(q.origin.east!=mesh_.origin.east||q.origin.north!=mesh_.origin.north||q.origin.height!=mesh_.origin.height)
            throw std::invalid_argument("terrain support frame mismatch");
        world_->add_terrain_support(q,corridor_part);
        return true;
    }catch(const std::exception& e){faulted_=true;UtilityFunctions::push_error(String("Terrain support rejected: ")+String(e.what()));return false;}
}
int BRJoltBike::support_below(Vector3 point,double distance) const{
    if(!world_||faulted_)return 0;
    return static_cast<int>(world_->support_below({point.x,point.y,point.z},distance));
}
bool BRJoltBike::step_ticks(int64_t expected_tick,int count,double steer,double throttle,double front,double rear,int gear,double clutch,bool powered,bool kill_enabled,bool starter,bool stand_down,int lamps,int feet){
    if(!world_||faulted_||expected_tick<0||count<1||count>240||gear<0||gear>6||lamps<0||lamps>7||feet<0||feet>3||
       expected_tick>std::numeric_limits<int64_t>::max()-count)return false;
    const br_baseline::Control input{steer,throttle,front,rear,clutch,static_cast<unsigned>(gear),powered,kill_enabled,starter,stand_down,static_cast<unsigned>(lamps),static_cast<unsigned>(feet)};
    try{input.validate();}catch(const std::invalid_argument&){return false;}
    if(world_->current_tick()!=static_cast<std::uint64_t>(expected_tick))return false;
    try{
        if(gear!=world_->snapshot().gear&&clutch!=0)return false;
        for(int i=0;i<count;++i)world_->step(input);
        return true;
    }catch(const std::exception& e){faulted_=true;UtilityFunctions::push_error(String("Baseline step failed: ")+String(e.what()));return false;}
}
Dictionary BRJoltBike::snapshot() const{
    Dictionary d;d["valid"]=false;d["faulted"]=faulted_;d["gameplay_verified"]=false;d["zontes_admitted"]=false;
    if(!world_||faulted_)return d;
    try{
        const auto s=world_->snapshot();
        if(auto a=world_->assembly()){
            Dictionary members;
            for(int i=0;i<structure01::N;i++){
                auto& x=a->state[i];
                auto part=pose({br_baseline::vector(x.p),br_baseline::rotation(x.q)});
                part["rest"]=v3(br_baseline::vector(structure01::parts[i].p));
                part["island"]=a->island(i);
                part["connected"]=a->connected(i);
                if(i==structure01::Front||i==structure01::Rear)part["phase"]=a->phase(i==structure01::Rear);
                members[structure01::parts[i].name]=part;
            }
            d["release_error"]=a->release_error;
            d["plastic"]=a->plastic;d["cuts"]=a->cuts;d["islands"]=a->islands;
            Dictionary audit;
            audit["seconds"]=a->log.seconds;
            audit["linear"]=a->log.linear;
            audit["angular"]=a->log.angular;
            audit["rotors"]=a->log.rotors;
            audit["gravity"]=a->log.gravity;
            audit["elastic"]=a->log.elastic;
            audit["initial"]=a->log.initial;
            audit["plastic"]=a->log.plastic;
            audit["fracture"]=a->log.fracture;
            audit["loss"]=a->log.loss;
            audit["rigid"]=a->log.rigid;
            audit["road"]=a->log.road;
            audit["suspension"]=a->log.suspension;
            audit["damper"]=a->log.damper;
            audit["steering"]=a->log.steering;
            audit["hip"]=a->log.hip;
            audit["balance"]=a->log.balance;
            audit["feet"]=a->log.feet;
            audit["aero"]=a->log.aero;
            audit["engine"]=a->log.engine;
            audit["clutch"]=a->log.clutch;
            audit["brake"]=a->log.brake;
            audit["rolling"]=a->log.rolling;
            audit["drive"]=a->log.drive;
            audit["positive"]=a->log.positive;
            audit["peak"]=a->log.peak;
            audit["residual"]=a->log.residual;
            audit["linear_jump"]=a->log.linear_jump;
            audit["angular_jump"]=a->log.angular_jump;
            audit["handoff"]=a->log.handoff;
            audit["wall"]=a->log.wall;
            audit["wall_loss"]=a->log.wall_loss;
            audit["wall_store"]=a->log.wall_store;
            audit["wall_peak"]=a->log.wall_peak;
            audit["peak_load"]=a->log.peak_load;
            audit["peak_yield"]=a->log.peak_yield;
            audit["projection"]=a->log.projection;
            audit["transport"]=a->log.transport;
            audit["hinge_loss"]=a->log.hinge_loss;
            audit["constraint_work"]=a->log.constraint_work;
            audit["solver_work"]=a->log.solver_work;
            d["audit"]=audit;
            Array paths;
            for(auto &b:a->links()){
                Dictionary row;
                row["travel"]=b.travel;
                row["set"]=b.set.Length();
                row["bend"]=b.bend.Length();
                row["yield"]=b.yield_time;
                row["break"]=b.break_time;
                row["plastic"]=b.plastic_work;
                row["fracture"]=b.rupture_energy;
                row["a"]=structure01::parts[b.a].name;
                row["b"]=structure01::parts[b.b].name;
                paths.append(row);
            }
            d["paths"]=paths;
            d["grip_bias"]=a->grip_angle();
            d["support_path"]=a->assists();
            d["chain"]=a->drive();
            Array breaks;
            for(auto& b:a->links())if(b.broken)breaks.append(String(structure01::parts[b.a].name)+"-"+structure01::parts[b.b].name);
            d["breaks"]=breaks;
            d["structure"]=members;d["substeps"]=a->steps;d["gap"]=a->max_gap;d["angle"]=a->max_angle;
        }
        d["facade_collision_candidate"]=world_->has_facade_collision();
        d["pedestrian_support_candidate"]=world_->has_pedestrian_support();
        d["terrain_support_parts"]=static_cast<int>(world_->terrain_support_count());
        d["tick"]=static_cast<int64_t>(s.tick);d["lean_assist"]=s.assist;
        d["chassis"]=pose(s.chassis);d["velocity"]=v3(s.velocity);d["lean_rad"]=s.lean;d["rpm"]=s.rpm;
        d["requested_lean_rad"]=s.requested_lean;d["rider_offset_m"]=s.rider_offset;
        d["lateral_acceleration_m_s2"]=s.lateral_acceleration;
        d["angular_velocity"]=v3(s.angular_velocity);
        d["steering_torque_nm"]=s.steering_torque;
        Dictionary crank;
        crank["plate"]=s.crank.plate;
        crank["combustion_nm"]=s.crank.combustion_nm;crank["losses_nm"]=s.crank.losses_nm;
        crank["clutch_nm"]=s.crank.clutch_nm;crank["capacity_nm"]=s.crank.capacity_nm;
        crank["ratio"]=s.crank.ratio;crank["clutch_slip_rad_s"]=s.crank.clutch_slip_rad_s;
        crank["limiter"]=s.crank.limiter;
        d["crank"]=crank;
        d["road_dynamics"]=world_->uses_road_dynamics();
        d["response02"]=world_->uses_response02();
        d["physics03"]=world_->uses_physics03();
        d["gear"]=s.gear;d["clutch"]=s.clutch;d["powertrain_candidate"]=world_->uses_candidate_powertrain();
        if(world_->uses_candidate_powertrain()){
            Dictionary geometry;
            geometry["running_bike_mass_kg"]=br_baseline::zontes_running_mass;
            geometry["assumed_rider_mass_kg"]=br_baseline::zontes_rider_mass;
            geometry[world_->assembly()?"system_mass_kg":"lumped_mass_kg"]=br_baseline::zontes_running_mass+br_baseline::zontes_rider_mass;
            geometry["wheelbase_m"]=br_baseline::zontes_wheelbase;
            geometry["front_radius_m"]=br_baseline::zontes_front_radius;
            geometry["rear_radius_m"]=br_baseline::zontes_rear_radius;
            geometry["front_width_m"]=br_baseline::zontes_front_width;
            geometry["rear_width_m"]=br_baseline::zontes_rear_width;
            geometry["loaded_radius_measured"]=false;
            geometry["production_admitted"]=false;
            d["geometry_candidate"]=geometry;
            const auto& setup=world_->suspension_setup();
            const auto& abs=world_->abs_state();
            Dictionary chassis_candidate;
            chassis_candidate["abs_enabled"]=world_->candidate_abs_enabled();
            chassis_candidate["abs_armed"]=abs.armed;
            chassis_candidate["calibrated"]=false;
            chassis_candidate["aero_drag_n"]=world_->candidate_aero_force();
            Array axles;
            for(unsigned axle=0;axle<2;++axle){
                const auto& spring=axle==0?setup.front:setup.rear;
                const auto& channel=abs.channel[axle];
                Dictionary a;
                a["min_m"]=spring.min_m;a["max_m"]=spring.max_m;
                a["preload_m"]=spring.preload_m;a["rate_n_m"]=spring.rate_n_m;
                a["damping_ns_m"]=world_->uses_response02()?world_->damping(axle):spring.damping_ns_m;
                a["compression_from_droop_m"]=spring.max_m-s.wheels[axle].suspension;
                a["brake_capacity_nm"]=axle==0?setup.front_brake_nm:setup.rear_brake_nm;
                a["brake_demand"]=axle==0?s.command.front:s.command.rear;
                a["brake_applied"]=channel.applied;a["abs_evaluated"]=channel.evaluated;
                a["braking_slip"]=channel.slip;a["abs_intervening"]=channel.intervening;
                const auto& grip=world_->candidate_grip_limits()[axle];
                a["grip_longitudinal_limit_nms"]=grip.longitudinal;
                a["grip_lateral_limit_nms"]=grip.lateral;
                a["grip_load_factor"]=grip.load_factor;
                a["rolling_resistance_nm"]=world_->candidate_rolling_torque()[axle];
                axles.append(a);
            }
            chassis_candidate["axles"]=axles;
            d["chassis_candidate"]=chassis_candidate;
            Array feet;
            for(const auto& f:world_->foot_support_state()){
                Dictionary row;
                row["deployment"]=f.gate.deployment;
                row["requested"]=f.gate.requested;
                row["surface_hit"]=f.surface_hit;
                row["compression_m"]=f.compression_m;
                row["normal_n"]=f.normal_n;
                row["tangent_n"]=f.tangent_n;
                row["sole_local"]=Vector3(f.sole_local[0],f.sole_local[1],f.sole_local[2]);
                feet.append(row);
            }
            d["foot_support_candidate"]=feet;
            const auto& i=world_->ignition_state();
            Dictionary electrical;
            electrical["engine_running"]=i.firing;electrical["powered"]=i.powered;
            electrical["kill_enabled"]=i.kill_enabled;electrical["stand_down"]=i.stand_down;
            electrical["starter_active"]=i.starter_active;electrical["starter_interlocked"]=i.starter_interlocked;
            electrical["combustion_cutoff"]=i.cutoff;
            const auto& e=world_->electrical_state();
            electrical["battery_modelled"]=true;electrical["calibrated"]=false;
            electrical["battery_v"]=e.bus_v;electrical["battery_ocv_v"]=e.ocv_v;
            electrical["battery_soc"]=e.soc;electrical["battery_a"]=e.battery_a;
            electrical["starter_a"]=e.starter_a;electrical["generator_a"]=e.generator_a;
            electrical["accessory_a"]=e.accessory_a;electrical["starter_nm"]=e.starter_nm;
            electrical["generator_nm"]=e.generator_nm;electrical["starter_w"]=e.starter_w;
            electrical["generator_w"]=e.generator_w;electrical["accessory_w"]=e.accessory_w;
            electrical["brownout"]=e.brownout;electrical["bus_residual_a"]=e.bus_residual_a;
            electrical["production_admitted"]=false;
            d["electrical_candidate"]=electrical;
            Dictionary audio;
            audio["throttle_request"]=s.command.throttle;
            if(world_->uses_road_dynamics()){
                audio["engine_load"]=std::clamp(s.crank.combustion_nm/13.,0.,1.);
                audio["combustion_interrupted"]=s.crank.limiter;
            }
            audio["calibrated"]=false;
            d["audio_candidate"]=audio;
            const auto& t=world_->thermal_state();
            Dictionary therm;
            therm["fuel_l"]=t.fuel_l;therm["fuel_used_l"]=t.fuel_used_l;therm["fuel_rate_lps"]=t.fuel_rate_lps;
            therm["distance_m"]=t.distance_m;therm["engine_c"]=t.engine_c;therm["coolant_c"]=t.coolant_c;
            therm["fan"]=t.fan;therm["coolant_bars"]=zontes_candidate::coolant_bars(t.coolant_c);
            therm["fuel_bars"]=zontes_candidate::fuel_bars(t.fuel_l);
            therm["reserve"]=zontes_candidate::fuel_warning(t.fuel_l);
            therm["fuel_last_flash"]=zontes_candidate::fuel_last_flash(t.fuel_l);
            therm["overheat"]=t.coolant_c>=110.;
            therm["chemical_j"]=t.chemical_j;therm["shaft_j"]=t.shaft_j;therm["exhaust_j"]=t.exhaust_j;
            therm["ambient_loss_j"]=t.ambient_loss_j;therm["thermal_residual_j"]=t.thermal_residual_j;
            therm["calibrated"]=false;
            d["thermal_candidate"]=therm;
        }
        Array wheels;
        for(const auto& w:s.wheels){
            auto a=pose(w.pose);
            a["contact_surface"]=w.contact_surface;
            a["contact"]=w.contact;a["evaluated"]=w.evaluated;a["spin_rad_s"]=w.spin;a["steer_rad"]=w.steer;
            a["suspension_m"]=w.suspension;a["normal_lambda_nms"]=w.normal_lambda;
            a["longitudinal_lambda_nms"]=w.longitudinal_lambda;a["lateral_lambda_nms"]=w.lateral_lambda;
            a["longitudinal_slip"]=w.longitudinal_slip;a["slip_angle_rad"]=w.slip_angle;
            if(world_->uses_physics03()){
                const auto& t=world_->tyre(wheels.size());
                Dictionary contact;
                contact["deflection_m"]=t.deflection;
                contact["rolling_radius_m"]=t.rolling_radius;
                contact["camber_rad"]=t.camber;
                contact["load_n"]=t.load;
                contact["length_m"]=t.patch_length;
                contact["width_m"]=t.patch_width;
                contact["pressure_kpa"]=t.pressure_kpa;
                contact["temperature_c"]=t.temperature;
                contact["disc_c"]=t.disc_c;
                contact["grip_scale"]=t.grip;
                contact["surface_scale"]=world_->surface_scale();
                contact["utilization"]=t.utilization;
                contact["slip_x"]=t.slip_x;
                contact["slip_y"]=t.slip_y;
                contact["slip_heat_w"]=t.slip_heat_w;
                contact["normal"]=v3(w.normal);
                contact["point"]=v3(w.point);
                a["tyre"]=contact;
            }
            wheels.append(a);
        }
        d["wheels"]=wheels;d["valid"]=true;
    }catch(const std::exception& e){UtilityFunctions::push_error(String("Baseline snapshot rejected: ")+String(e.what()));}
    return d;
}
Ref<ArrayMesh> BRJoltBike::render_ground() const{
    return world_&&!faulted_?build_render_mesh(mesh_):Ref<ArrayMesh>();
}
Ref<ArrayMesh> BRJoltBike::render_road_overlay(const PackedByteArray& data,const String& sha) const{
    if(!world_||faulted_||mesh_.version!=1)return {};
    try{
        const auto overlay=decode_checked_payload(data,sha);
        if(overlay.version!=2||overlay.origin.east!=mesh_.origin.east||overlay.origin.north!=mesh_.origin.north||
           overlay.origin.height!=mesh_.origin.height||overlay.triangles.empty())
            throw std::invalid_argument("road overlay frame or topology mismatch");
        for(double x:overlay.bounds)if(std::abs(x)>10000.)throw std::invalid_argument("overlay extent budget");
        return build_render_mesh(overlay);
    }catch(const std::exception& e){UtilityFunctions::push_error(String("Overlay rejected: ")+String(e.what()));return {};}
}
}

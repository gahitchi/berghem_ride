// SPDX-License-Identifier: GPL-3.0-only
#include "bike_rig.hpp"
#include <fstream>
#include <iomanip>
#include <iostream>
#include <locale>
#include <string>
namespace {
void vec(br::Vec3 v){std::cout<<'['<<v.x<<','<<v.y<<','<<v.z<<']';}
void spring(const br::RigSpringState& s){
    std::cout<<"{\"length_m\":"<<s.length_m<<",\"rate_m_s\":"<<s.rate_m_s<<",\"force_n\":"<<s.force_n<<",\"elastic_energy_j\":"<<s.elastic_energy_j<<'}';
}
void tire(const br::RigTireTelemetry& t){
    const auto& r=t.result;
    std::cout<<"{\"evaluated\":"<<(t.evaluated?"true":"false")<<",\"input_tick\":"<<t.input_tick
        <<",\"triangle_index\":"<<t.triangle_index<<",\"contact\":"<<(r.contact?"true":"false")
        <<",\"load_n\":"<<r.normal_load_n<<",\"slip_ratio\":"<<r.slip_ratio<<",\"slip_angle_rad\":"<<r.slip_angle_rad
        <<",\"camber_rad\":"<<r.camber_rad<<",\"deflection_m\":"<<r.deflection_m
        <<",\"friction_utilization\":"<<r.friction_utilization<<",\"tangential_power_w\":"<<r.tangential_power_w
        <<",\"sliding\":"<<(r.sliding?"true":"false")
        <<",\"tangential_elastic_energy_j\":"<<r.tangential_elastic_energy_j
        <<",\"tangential_energy_change_j\":"<<r.tangential_energy_change_j
        <<",\"tangential_work_j\":"<<r.tangential_work_j
        <<",\"tangential_dissipation_j\":"<<r.tangential_dissipation_j
        <<",\"camber_input_work_j\":"<<r.camber_input_work_j
        <<",\"tangential_energy_residual_j\":"<<r.tangential_energy_residual_j
        <<",\"candidate_count\":"<<t.candidate_count<<",\"penetrating_candidates\":"<<t.penetrating_candidates
        <<",\"source_zone\":"<<t.source_zone<<",\"material\":"<<t.material<<",\"support_compression_m\":"<<t.support_compression_m<<",\"grip_scale\":"<<t.grip_scale
        <<",\"support_normal\":";vec(t.support_normal);
    std::cout<<",\"force\":";vec(r.force);std::cout<<",\"point\":";vec(r.point);
    std::cout<<",\"bristle_world\":";vec(r.bristle_world);std::cout<<'}';
}
void posture_axis(const br::PostureResult& p){
    std::cout<<"{\"command\":"<<p.command
        <<",\"target_rad\":"<<p.target_rad
        <<",\"angle_rad\":"<<p.angle_rad
        <<",\"rate_rad_s\":"<<p.rate_rad_s
        <<",\"torque_nm\":"<<p.torque_nm
        <<",\"power_w\":"<<p.power_w
        <<",\"limited\":"<<(p.limited?"true":"false")<<'}';
}
void emit(const br::RigSnapshot& s){
    std::cout<<"{\"scope\":\"synthetic_mechanical_rig\",\"gameplay_verified\":false,\"zontes_admitted\":false,\"tick\":"<<s.tick
        <<",\"mass_kg\":"<<s.total_mass_kg<<",\"center_of_mass\":";vec(s.center_of_mass);
    std::cout<<",\"steering_rad\":"<<s.steering_rad<<",\"fork_displacement_m\":"<<s.fork_displacement_m
        <<",\"swingarm_rad\":"<<s.swingarm_rad<<",\"front_spin_rad_s\":"<<s.front_spin_rad_s
        <<",\"rear_spin_rad_s\":"<<s.rear_spin_rad_s<<",\"translational_kinetic_j\":"<<s.translational_kinetic_j
        <<",\"gravitational_potential_j\":"<<s.gravitational_potential_j<<",\"front_spring\":";
    spring(s.front);std::cout<<",\"rear_spring\":";spring(s.rear);
    const auto& a=s.actuation;
    std::cout<<",\"actuation\":{\"steer_torque_nm\":"<<a.steer_torque_nm<<",\"drive_torque_nm\":"<<a.drive_torque_nm
        <<",\"front_brake_limit_nm\":"<<a.front_brake_limit_nm<<",\"rear_brake_limit_nm\":"<<a.rear_brake_limit_nm
        <<",\"front_brake_impulse_nms\":"<<a.front_brake_impulse_nms<<",\"rear_brake_impulse_nms\":"<<a.rear_brake_impulse_nms<<'}';
    std::cout<<",\"rider\":{\"enabled\":"<<(s.rider_body_enabled?"true":"false")
        <<",\"evaluated\":"<<(s.posture_evaluated?"true":"false")<<",\"mass_kg\":"<<s.rider_mass_kg
        <<",\"center_of_mass\":";vec(s.rider_center_of_mass);
    std::cout<<",\"combined_com_chassis_local\":";vec(s.combined_com_chassis_local);
    std::cout<<",\"roll\":";posture_axis(s.posture.roll);
    std::cout<<",\"pitch\":";posture_axis(s.posture.pitch);
    std::cout<<",\"feet_enabled\":"<<(s.rider_feet_enabled?"true":"false")<<",\"feet_evaluated\":"<<(s.feet_evaluated?"true":"false")<<",\"feet\":[";
    for(std::size_t i=0;i<s.feet.size();++i){
        if(i)std::cout<<',';
        const auto& foot=s.feet[i];
        std::cout<<"{\"deployment\":"<<foot.gate.deployment<<",\"requested\":"<<(foot.gate.requested?"true":"false")
            <<",\"speed_blocked\":"<<(foot.gate.speed_blocked?"true":"false")
            <<",\"upright_blocked\":"<<(foot.gate.upright_blocked?"true":"false")
            <<",\"ground_contact_candidate\":"<<(foot.ground_contact_candidate?"true":"false")<<",\"joints\":[";
        for(std::size_t j=0;j<foot.joints.size();++j){if(j)std::cout<<',';posture_axis(foot.joints[j]);}
        std::cout<<"]}";
    }
    std::cout<<"]}";
    const auto& z=s.balance;
    std::cout<<",\"balance\":{\"enabled\":"<<(s.balance_enabled?"true":"false")
        <<",\"evaluated\":"<<(s.balance_evaluated?"true":"false")<<",\"gate\":\""<<br::balance_gate_name(z.gate)<<'"'
        <<",\"blend\":"<<z.blend
        <<",\"target_lean_rad\":"<<z.target_lean_rad
        <<",\"feedforward_steer_rad\":"<<z.feedforward_steer_rad
        <<",\"target_steer_rad\":"<<z.target_steer_rad
        <<",\"torque_nm\":"<<z.torque_nm
        <<",\"unsaturated_torque_nm\":"<<z.unsaturated_torque_nm
        <<",\"instantaneous_work_w\":"<<z.instantaneous_work_w
        <<",\"torque_limited\":"<<(z.torque_limited?"true":"false")
        <<",\"turn\":"<<z.input.turn
        <<",\"speed_m_s\":"<<z.input.speed_m_s
        <<",\"lean_rad\":"<<z.input.lean_rad
        <<",\"roll_rate_rad_s\":"<<z.input.roll_rate_rad_s
        <<",\"steer_rad\":"<<z.input.steer_rad
        <<",\"steer_rate_rad_s\":"<<z.input.steer_rate_rad_s
        <<",\"both_loaded\":"<<(z.input.both_loaded?"true":"false")
        <<",\"upright_frame\":"<<(z.input.upright_frame?"true":"false")<<'}';
    const auto& d=s.drivetrain_last;
    std::cout<<",\"drivetrain\":{\"enabled\":"<<(s.drivetrain_enabled?"true":"false")
        <<",\"evaluated\":"<<(s.drivetrain_evaluated?"true":"false")<<",\"engine_rad_s\":"<<s.drivetrain_state.engine_rad_s
        <<",\"gear\":"<<s.drivetrain_state.gear<<",\"ratio\":"<<d.ratio<<",\"clutch_nm\":"<<d.clutch_nm
        <<",\"throttle\":"<<d.throttle<<",\"clutch_engagement\":"<<d.clutch_engagement<<",\"wheel_forward_rad_s\":"<<d.wheel_forward_rad_s
        <<",\"wheel_nm\":"<<d.wheel_nm<<",\"combustion_nm\":"<<d.combustion_nm<<",\"drag_nm\":"<<d.drag_nm
        <<",\"clutch_loss_j\":"<<d.clutch_loss_j<<",\"drag_loss_j\":"<<d.drag_loss_j
        <<",\"combustion_work_j\":"<<d.combustion_work_j<<",\"wheel_work_j\":"<<d.wheel_work_j
        <<",\"engine_energy_change_j\":"<<d.engine_energy_change_j
        <<",\"energy_residual_j\":"<<d.energy_residual_j
        <<",\"firing\":"<<(s.drivetrain_state.firing?"true":"false")<<",\"ignition\":"<<(s.drivetrain_state.ignition?"true":"false")
        <<",\"starter_nm\":"<<d.starter_nm
        <<",\"starter_work_j\":"<<d.starter_work_j
        <<",\"stop_reaction_nm\":"<<d.stop_reaction_nm
        <<",\"starter_requested\":"<<(d.starter_requested?"true":"false")
        <<",\"starter_active\":"<<(d.starter_active?"true":"false")
        <<",\"starter_interlocked\":"<<(d.starter_interlocked?"true":"false")
        <<",\"stalled_this_tick\":"<<(d.stalled_this_tick?"true":"false")
        <<",\"started_this_tick\":"<<(d.started_this_tick?"true":"false")
        <<",\"zero_stop\":"<<(d.zero_stop?"true":"false")<<'}';
    std::cout<<",\"station\":"<<s.station<<",\"contact_mode\":\""<<(s.contact_mode==br::RigContactMode::rounded_tread?"rounded_tread":"primitive")<<"\",\"tires\":[";
    tire(s.tires[0]);std::cout<<',';tire(s.tires[1]);std::cout<<']';
    std::cout<<",\"bodies\":[";
    for(std::size_t i=0;i<s.bodies.size();++i){
        if(i)std::cout<<',';
        const auto& b=s.bodies[i];
        std::cout<<"{\"name\":\""<<br::rig_part_names[i]<<"\",\"mass_kg\":"<<b.mass_kg<<",\"position\":";vec(b.position);
        std::cout<<",\"linear_velocity\":";vec(b.linear_velocity);
        std::cout<<",\"angular_velocity\":";vec(b.angular_velocity);
        const auto& q=b.rotation_xyzw;
        std::cout<<",\"rotation_xyzw\":["<<q[0]<<','<<q[1]<<','<<q[2]<<','<<q[3]<<"]}";
    }
    std::cout<<"]}\n";
}
}
int main(int argc,char** argv){
    try{
        auto mode=br::RigContactMode::primitive;
        std::uint32_t station=1;bool seen_station=false,seen_mode=false,drivetrain=false,seen_gear=false,seen_clutch=false;
        unsigned gear=0;double clutch=0;
        bool ignition=true,starter=false,cold_start=false,balance=false,rider=false,seen_left=false,seen_forward=false;
        double rider_left=0,rider_forward=0;
        bool feet=false,seen_feet=false;unsigned foot_mask=0;
        while(argc>1){
            const std::string flag=argv[argc-1];
            if(flag=="--drivetrain"&&!drivetrain){drivetrain=true;--argc;}
            else if(flag=="--rider-feet"&&!feet){feet=true;--argc;}
            else if(flag.starts_with("--feet-down=")&&!seen_feet){
                const auto value=flag.substr(12);
                if(value=="left")foot_mask=1;else if(value=="right")foot_mask=2;
                else if(value=="both")foot_mask=3;else if(value=="none")foot_mask=0;
                else throw std::invalid_argument("invalid feet-down selection");
                seen_feet=true;--argc;
            }
            else if(flag=="--rider-body"&&!rider){rider=true;--argc;}
            else if(flag.starts_with("--rider-left=")&&!seen_left){
                std::size_t n=0;const auto value=flag.substr(13);rider_left=std::stod(value,&n);
                if(n!=value.size()||!std::isfinite(rider_left)||std::abs(rider_left)>1)throw std::invalid_argument("invalid rider left");
                seen_left=true;--argc;
            }else if(flag.starts_with("--rider-forward=")&&!seen_forward){
                std::size_t n=0;const auto value=flag.substr(16);rider_forward=std::stod(value,&n);
                if(n!=value.size()||!std::isfinite(rider_forward)||std::abs(rider_forward)>1)throw std::invalid_argument("invalid rider forward");
                seen_forward=true;--argc;
            }
            else if(flag=="--rider-balance"&&!balance){balance=true;--argc;}
            else if(flag=="--ignition-off"&&ignition){ignition=false;--argc;}
            else if(flag=="--starter"&&!starter){starter=true;--argc;}
            else if(flag=="--cold-start"&&!cold_start){cold_start=true;--argc;}
            else if(flag.starts_with("--gear=")&&!seen_gear){
                std::size_t n=0;const auto value=flag.substr(7);const auto g=std::stoul(value,&n);
                if(n!=value.size()||g>6)throw std::invalid_argument("invalid gear");
                gear=static_cast<unsigned>(g);seen_gear=true;--argc;
            }else if(flag.starts_with("--clutch=")&&!seen_clutch){
                std::size_t n=0;const auto value=flag.substr(9);clutch=std::stod(value,&n);
                if(n!=value.size()||!std::isfinite(clutch)||clutch<0||clutch>1)throw std::invalid_argument("invalid clutch");
                seen_clutch=true;--argc;
            }else if(flag=="--rounded-tread"&&!seen_mode){mode=br::RigContactMode::rounded_tread;seen_mode=true;--argc;}
            else if(flag.starts_with("--station=")&&!seen_station){
                std::size_t n=0;const auto value=flag.substr(10);const auto id=std::stoul(value,&n);
                if(n!=value.size()||id>10||id==0)throw std::invalid_argument("invalid station");
                station=static_cast<std::uint32_t>(id);seen_station=true;--argc;
            }else break;
        }
        if(argc!=4&&argc!=8)throw std::invalid_argument("usage: br_rig_runner ENGINEERING_MESH TICKS INITIAL_SPEED_M_S [STEER DRIVE FRONT_BRAKE REAR_BRAKE] [--rounded-tread] [--rider-balance] [--rider-body --rider-left=-1..1 --rider-forward=-1..1] [--rider-feet --feet-down=none|left|right|both] [--station=ID] [--drivetrain --gear=0..6 --clutch=0..1 --cold-start --starter --ignition-off]");
        if(!drivetrain&&(seen_gear||seen_clutch||!ignition||starter||cold_start))throw std::invalid_argument("power controls require drivetrain");
        if(!rider&&(seen_left||seen_forward))throw std::invalid_argument("posture requires rider body");
        if((feet&&!rider)||(seen_feet&&!feet))throw std::invalid_argument("feet require rider body and explicit feet mode");
        std::size_t end=0;
        const auto ticks=std::stoul(argv[2],&end);
        if(end!=std::string(argv[2]).size()||ticks>2400)throw std::invalid_argument("tick count exceeds budget");
        const auto speed=std::stod(argv[3],&end);
        if(end!=std::string(argv[3]).size())throw std::invalid_argument("invalid speed");
        br::RigControl control;
        control.gear=gear;control.clutch_engagement=clutch;control.ignition=ignition;control.starter=starter;control.rider_left=rider_left;control.rider_forward=rider_forward;control.foot_mask=foot_mask;
        if(argc==8){
            const auto parse=[&](int i){const auto x=std::stod(argv[i],&end);if(end!=std::string(argv[i]).size())throw std::invalid_argument("invalid control");return x;};
            control.steer=parse(4);control.drive=parse(5);control.front_brake=parse(6);control.rear_brake=parse(7);control.validate();
        }
        std::ifstream in(argv[1],std::ios::binary|std::ios::ate);
        if(!in)throw std::runtime_error("cannot open mesh");
        const auto n=in.tellg();
        if(n<static_cast<std::streamoff>(br::mesh_header_bytes)||n>static_cast<std::streamoff>(br::mesh_max_bytes))
            throw std::invalid_argument("mesh byte budget exceeded");
        std::vector<std::uint8_t> bytes(static_cast<std::size_t>(n));
        in.seekg(0);
        if(!in.read(reinterpret_cast<char*>(bytes.data()),static_cast<std::streamsize>(bytes.size())))
            throw std::runtime_error("mesh read failed");
        // Standalone diagnostic only. This does not authenticate source metadata.
        br::SyntheticBikeRig rig(br::decode_diagnostic_mesh(bytes),{.initial_speed_m_s=speed,.contact_mode=mode,.station=station,.drivetrain_enabled=drivetrain,.cold_start=cold_start,.rider_balance=balance,.rider_body=rider,.rider_feet=feet});
        std::cout.imbue(std::locale::classic());std::cout<<std::setprecision(17);
        emit(rig.snapshot());
        for(unsigned long i=0;i<ticks;++i){control.tick=i;auto current=control;if(drivetrain&&i==0)current.clutch_engagement=0;rig.step(current);if((i+1)%24==0||i+1==ticks)emit(rig.snapshot());}
        return 0;
    }catch(const std::exception& e){std::cerr<<"rig rejected: "<<e.what()<<'\n';return 1;}
}

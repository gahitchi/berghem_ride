// SPDX-License-Identifier: GPL-3.0-only
#include "jolt_bike_baseline.hpp"
#include <fstream>
#include <iomanip>
#include <iostream>
#include <locale>
#include <sstream>
namespace {
using br_baseline::Baseline;
using br_baseline::Control;
void vec(br::Vec3 v){std::cout<<'['<<v.x<<','<<v.y<<','<<v.z<<']';}
void emit(const br_baseline::Snapshot& s,bool road=false,const Baseline* world=nullptr){
    std::cout<<"{\"scope\":\""<<(road?"jolt_road_candidate":"jolt_vehicle_comparison")<<"\",\"gameplay_verified\":false,\"zontes_admitted\":false"
        <<",\"tick\":"<<s.tick<<",\"station\":"<<(road?0:1)<<",\"mass_kg\":"<<(road?br_baseline::zontes_running_mass+br_baseline::zontes_rider_mass:br_baseline::mass)
        <<",\"lean_assist\":"<<(s.assist?"true":"false")<<",\"pitch_roll_limit\":false"
        <<",\"position\":";vec(s.chassis.position);
    std::cout<<",\"linear_velocity\":";vec(s.velocity);
    std::cout<<",\"angular_velocity\":";vec(s.angular_velocity);
    const auto& q=s.chassis.rotation;
    std::cout<<",\"rotation_xyzw\":["<<q[0]<<','<<q[1]<<','<<q[2]<<','<<q[3]<<']'
        <<",\"lean_rad\":"<<s.lean<<",\"engine_rpm\":"<<s.rpm
        <<",\"gear\":"<<s.gear<<",\"clutch\":"<<s.clutch
        <<",\"controls\":{\"steer\":"<<s.command.steer<<",\"throttle\":"<<s.command.throttle
        <<",\"front_brake\":"<<s.command.front<<",\"rear_brake\":"<<s.command.rear
        <<",\"gear\":"<<s.command.gear<<",\"clutch\":"<<s.command.clutch<<"}";
    if(road&&world){
        const auto& ignition=world->ignition_state();
        const auto& electrical=world->electrical_state();
        std::cout<<",\"ignition\":{\"firing\":"<<(ignition.firing?"true":"false")
            <<",\"starter_active\":"<<(ignition.starter_active?"true":"false")
            <<",\"starter_interlocked\":"<<(ignition.starter_interlocked?"true":"false")
            <<",\"battery_v\":"<<electrical.bus_v<<"}";
    }
    std::cout<<",\"wheels\":[";
    for(unsigned i=0;i<2;++i){
        const auto& w=s.wheels[i];if(i)std::cout<<',';
        std::cout<<"{\"contact\":"<<(w.contact?"true":"false")<<",\"evaluated\":"<<(w.evaluated?"true":"false")
            <<",\"spin_rad_s\":"<<w.spin<<",\"steer_rad\":"<<w.steer<<",\"suspension_m\":"<<w.suspension
            <<",\"suspension_lambda_nms\":"<<w.normal_lambda<<",\"longitudinal_lambda_nms\":"<<w.longitudinal_lambda
            <<",\"lateral_lambda_nms\":"<<w.lateral_lambda<<",\"position\":";vec(w.pose.position);
        if(w.contact){std::cout<<",\"point\":";vec(w.point);std::cout<<",\"normal\":";vec(w.normal);}
        std::cout<<'}';
    }
    std::cout<<"]}\n";
}
double number(const char* x){
    std::size_t end=0;const auto value=std::stod(x,&end);
    if(end!=std::string(x).size()||!std::isfinite(value))throw std::invalid_argument("invalid numeric argument");
    return value;
}
}
int main(int argc,char** argv){
    try{
        bool assist=false,road=false,every_tick=false,powered_cycle=false;
        br_baseline::RoadSpawn spawn{};
        while(argc>1){
            const std::string flag=argv[argc-1];
            if(flag=="--lean-assist"&&!assist){assist=true;--argc;}
            else if(flag=="--every-tick"&&!every_tick){every_tick=true;--argc;}
            else if(flag=="--powered-cycle"&&!powered_cycle){powered_cycle=true;--argc;}
            else if(flag.starts_with("--road-spawn=")&&!road){
                std::istringstream input(flag.substr(13));
                std::string token;
                for(double* v:{&spawn.rear_x,&spawn.rear_z,&spawn.forward_x,&spawn.forward_z}){
                    if(!std::getline(input,token,','))throw std::invalid_argument("missing road spawn value");
                    *v=number(token.c_str());
                }
                if(input.peek()!=std::char_traits<char>::eof()||flag.back()==',')
                    throw std::invalid_argument("extra road spawn value");
                road=true;--argc;
            }else break;
        }
        if(argc!=4&&argc!=10)throw std::invalid_argument("usage: br_jolt_bike_runner MESH TICKS SPEED [STEER THROTTLE FRONT_BRAKE REAR_BRAKE GEAR CLUTCH] [--lean-assist] [--road-spawn=X,Z,DX,DZ] [--every-tick] [--powered-cycle]");
        const double count=number(argv[2]),speed=number(argv[3]);
        if(count<0||count>2400||std::floor(count)!=count)throw std::invalid_argument("tick count outside budget");
        if(powered_cycle&&(!road||argc!=4||count!=1440||speed!=0.||!assist))
            throw std::invalid_argument("powered cycle requires road spawn, 1440 ticks, zero speed and lean assist");
        Control input;
        if(argc==10){
            const auto gear=number(argv[8]);
            if(gear<0||gear>6||std::floor(gear)!=gear)throw std::invalid_argument("invalid gear");
            input={number(argv[4]),number(argv[5]),number(argv[6]),number(argv[7]),number(argv[9]),static_cast<unsigned>(gear)};
        }
        input.validate();
        std::ifstream in(argv[1],std::ios::binary|std::ios::ate);
        if(!in)throw std::runtime_error("cannot open mesh");
        const auto n=in.tellg();
        if(n<static_cast<std::streamoff>(br::mesh_header_bytes)||n>static_cast<std::streamoff>(br::mesh_max_bytes))
            throw std::invalid_argument("mesh byte budget exceeded");
        std::vector<std::uint8_t> bytes(static_cast<std::size_t>(n));
        in.seekg(0);
        if(!in.read(reinterpret_cast<char*>(bytes.data()),static_cast<std::streamsize>(bytes.size())))
            throw std::runtime_error("mesh read failed");
        br::ensure_jolt_runtime();
        Baseline world(br::decode_diagnostic_mesh(bytes),speed,assist,road?&spawn:nullptr,road);
        std::cout.imbue(std::locale::classic());std::cout<<std::setprecision(17);
        emit(world.snapshot(),road,&world);
        for(unsigned i=0;i<static_cast<unsigned>(count);++i){
            auto c=input;
            if(powered_cycle){
                // Fixed control sequence; never inject velocity or force.
                // 0-2 s start in neutral, 2-2.5 s select first with
                // clutch disengaged, 2.5-3.5 s ramp clutch, 3.5-5 s
                // drive, 5-6 s disengage and brake.
                if(i<480){c.starter=true;c.front=.35;c.rear=.35;c.feet=3;}
                else if(i<600){c.gear=1;c.front=.35;c.rear=.35;c.feet=3;}
                else if(i<840){c.gear=1;c.throttle=.35;c.clutch=static_cast<double>(i-600)/240.;}
                else if(i<1200){c.gear=1;c.throttle=.35;c.clutch=1.;}
                else{c.gear=1;c.front=.5;c.rear=.35;}
            }
            if(i==0)c.clutch=0;
            world.step(c);
            if(every_tick||(i+1)%24==0||i+1==static_cast<unsigned>(count))emit(world.snapshot(),road,&world);
        }
    }catch(const std::exception& e){std::cerr<<"baseline rejected: "<<e.what()<<'\n';return 1;}
}

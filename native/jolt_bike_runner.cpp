// SPDX-License-Identifier: GPL-3.0-only
#include "jolt_bike_baseline.hpp"
#include "route_follower.hpp"
#include <optional>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <locale>
#include <sstream>
namespace {
using br_baseline::Baseline;
using br_baseline::Control;
void vec(br::Vec3 v){std::cout<<'['<<v.x<<','<<v.y<<','<<v.z<<']';}
void emit(const br_baseline::Snapshot& s,bool road=false,const Baseline* world=nullptr,const br::RouteCommand* route=nullptr,const br::RoutePace* pace=nullptr,bool upstream_grip=false){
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
        std::cout<<",\"pedestrian_support_loaded\":"<<(world->has_pedestrian_support()?"true":"false")
            <<",\"facade_collision_loaded\":"<<(world->has_facade_collision()?"true":"false");
        const auto& ignition=world->ignition_state();
        const auto& electrical=world->electrical_state();
        std::cout<<",\"ignition\":{\"firing\":"<<(ignition.firing?"true":"false")
            <<",\"starter_active\":"<<(ignition.starter_active?"true":"false")
            <<",\"starter_interlocked\":"<<(ignition.starter_interlocked?"true":"false")
            <<",\"battery_v\":"<<electrical.bus_v<<"}";
    }
    if(road&&world){
        std::cout<<",\"upstream_grip\":"<<(upstream_grip?"true":"false")
            <<",\"kinematic_lean\":"<<(world->kinematic_lean_enabled()?"true":"false")
            <<",\"kinematic_lean_target_rad\":"<<world->kinematic_lean_target_rad()
            <<",\"standstill_feet\":"<<(world->standstill_feet_enabled()?"true":"false");
        const auto& abs=world->abs_state();
        const auto& grip=world->candidate_grip_limits();
        std::cout<<",\"abs_candidate\":{\"enabled\":"<<(world->candidate_abs_enabled()?"true":"false")
            <<",\"armed\":"<<(abs.armed?"true":"false")<<",\"channels\":[";
        for(unsigned i=0;i<2;++i){
            if(i)std::cout<<',';
            const auto& a=abs.channel[i];
            std::cout<<"{\"evaluated\":"<<(a.evaluated?"true":"false")
                <<",\"intervening\":"<<(a.intervening?"true":"false")<<",\"slip\":"<<a.slip
                <<",\"scale\":"<<a.scale<<",\"applied\":"<<a.applied<<'}';
        }
        std::cout<<"]},\"grip_callback_limits\":[";
        for(unsigned i=0;i<2;++i){
            if(i)std::cout<<',';
            std::cout<<"{\"longitudinal_impulse\":"<<grip[i].longitudinal
                <<",\"lateral_impulse\":"<<grip[i].lateral<<",\"load_factor\":"<<grip[i].load_factor<<'}';
        }
        std::cout<<"],\"foot_support\":[";
        for(unsigned i=0;i<2;++i){
            if(i)std::cout<<',';
            const auto& f=world->foot_support_state()[i];
            std::cout<<"{\"deployment\":"<<f.gate.deployment
                <<",\"requested\":"<<(f.gate.requested?"true":"false")
                <<",\"speed_blocked\":"<<(f.gate.speed_blocked?"true":"false")
                <<",\"upright_blocked\":"<<(f.gate.upright_blocked?"true":"false")
                <<",\"surface_hit\":"<<(f.surface_hit?"true":"false")
                <<",\"normal_n\":"<<f.normal_n<<",\"tangent_n\":"<<f.tangent_n<<'}';
        }
        std::cout<<']';
    }
    if(route)std::cout<<",\"route\":{\"steer\":"<<route->steer<<",\"along_m\":"<<route->along_m
        <<",\"offset_m\":"<<route->offset_m<<",\"remaining_m\":"<<route->remaining_m
        <<",\"stop\":"<<(route->stop?"true":"false")<<"}";
    if(pace)std::cout<<",\"route_target_speed_m_s\":"<<pace->target_m_s;
    std::cout<<",\"wheels\":[";
    for(unsigned i=0;i<2;++i){
        const auto& w=s.wheels[i];if(i)std::cout<<',';
        std::cout<<"{\"contact\":"<<(w.contact?"true":"false")<<",\"evaluated\":"<<(w.evaluated?"true":"false")
            <<",\"spin_rad_s\":"<<w.spin<<",\"steer_rad\":"<<w.steer<<",\"suspension_m\":"<<w.suspension
            <<",\"suspension_lambda_nms\":"<<w.normal_lambda<<",\"longitudinal_lambda_nms\":"<<w.longitudinal_lambda
            <<",\"lateral_lambda_nms\":"<<w.lateral_lambda<<",\"position\":";vec(w.pose.position);
        if(w.contact){
            std::cout<<",\"point\":";vec(w.point);std::cout<<",\"normal\":";vec(w.normal);
            if(road){std::cout<<",\"contact_surface\":"<<w.contact_surface<<",\"contact_triangle\":"<<w.contact_triangle<<",\"lateral_direction\":";vec(w.lateral_direction);}
        }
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
        bool assist=false,road=false,every_tick=false,powered_cycle=false,require_all_triangles=false,abs_off=false,upstream_grip=false,kinematic_lean=false,steering_sweep=false,hill_start_overlap=false,standstill_feet=false;
        br_baseline::RoadSpawn spawn{};
        std::string route_path,support_path,facade_path;
        while(argc>1){
            const std::string flag=argv[argc-1];
            if(flag=="--lean-assist"&&!assist){assist=true;--argc;}
            else if(flag=="--standstill-feet"&&!standstill_feet){standstill_feet=true;--argc;}
            else if(flag=="--hill-start-overlap"&&!hill_start_overlap){hill_start_overlap=true;--argc;}
            else if(flag=="--kinematic-lean"&&!kinematic_lean){kinematic_lean=true;--argc;}
            else if(flag=="--steering-sweep"&&!steering_sweep){steering_sweep=true;--argc;}
            else if(flag=="--upstream-grip"&&!upstream_grip){upstream_grip=true;--argc;}
            else if(flag=="--abs-off"&&!abs_off){abs_off=true;--argc;}
            else if(flag=="--every-tick"&&!every_tick){every_tick=true;--argc;}
            else if(flag=="--require-all-triangles"&&!require_all_triangles){require_all_triangles=true;--argc;}
            else if(flag=="--powered-cycle"&&!powered_cycle){powered_cycle=true;--argc;}
            else if(flag.starts_with("--support-mesh=")&&support_path.empty()){
                support_path=flag.substr(15);
                if(support_path.empty())throw std::invalid_argument("empty support path");
                --argc;
            }
            else if(flag.starts_with("--facade-mesh=")&&facade_path.empty()){
                facade_path=flag.substr(14);
                if(facade_path.empty())throw std::invalid_argument("empty facade path");
                --argc;
            }
            else if(flag.starts_with("--track-path=")&&route_path.empty()){
                route_path=flag.substr(13);
                if(route_path.empty())throw std::invalid_argument("empty route path");
                --argc;
            }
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
        if(argc!=4&&argc!=10)throw std::invalid_argument("usage: br_jolt_bike_runner MESH TICKS SPEED [STEER THROTTLE FRONT_BRAKE REAR_BRAKE GEAR CLUTCH] [--lean-assist] [--road-spawn=X,Z,DX,DZ] [--every-tick] [--abs-off] [--upstream-grip] [--kinematic-lean] [--steering-sweep] [--powered-cycle] [--hill-start-overlap] [--standstill-feet] [--track-path=FILE] [--support-mesh=FILE] [--facade-mesh=FILE]");
        const double count=number(argv[2]),speed=number(argv[3]);
        if(count<0||count>(!route_path.empty()&&powered_cycle?7200:2400)||std::floor(count)!=count)throw std::invalid_argument("tick count outside budget");
        if(powered_cycle&&(!road||argc!=4||(count!=1440&&count!=2400&&(count!=7200||route_path.empty()))||speed!=0.||!assist))
            throw std::invalid_argument("powered cycle requires road spawn, 1440 or 2400 ticks (7200 with tracking), zero speed and lean assist");
        if(hill_start_overlap&&(!powered_cycle||!route_path.empty()||count!=2400))throw std::invalid_argument("hill start comparison requires ten-second powered cycle without route tracking");
        std::optional<br::RouteFollower> follower;
        if(!route_path.empty()){
            if(!powered_cycle)throw std::invalid_argument("route tracking requires powered cycle");
            std::ifstream route_file(route_path,std::ios::binary|std::ios::ate);
            if(!route_file||route_file.tellg()<=0||route_file.tellg()>256*1024)
                throw std::invalid_argument("route file budget");
            route_file.seekg(0);
            std::vector<br::RoutePoint> points;
            double x,z;
            while(route_file>>x){
                if(!(route_file>>z)||points.size()>=4096)throw std::invalid_argument("invalid route record");
                points.push_back({x,z});
            }
            if(!route_file.eof())throw std::invalid_argument("invalid route file");
            if(points.empty()||std::hypot(points.front().x-spawn.rear_x,points.front().z-spawn.rear_z)>.005)
                throw std::invalid_argument("route start does not match rear spawn");
            follower.emplace(std::move(points));
        }
        Control input;
        if(argc==10){
            const auto gear=number(argv[8]);
            if(gear<0||gear>6||std::floor(gear)!=gear)throw std::invalid_argument("invalid gear");
            input={number(argv[4]),number(argv[5]),number(argv[6]),number(argv[7]),number(argv[9]),static_cast<unsigned>(gear)};
        }
        input.validate();
        if(kinematic_lean&&(!road||!assist))throw std::invalid_argument("kinematic lean requires assisted road candidate");
        if(steering_sweep&&(!road||!assist||powered_cycle||count!=1440||std::abs(input.steer)<.01||input.gear!=0||input.throttle!=0.||input.front!=0.||input.rear!=0.))throw std::invalid_argument("steering sweep requires neutral unbraked assisted six-second road run");
        if((abs_off||upstream_grip)&&!road)throw std::invalid_argument("comparison requires road candidate");
        if(!road&&(!support_path.empty()||!facade_path.empty()))throw std::invalid_argument("environment requires road spawn");
        const auto read_mesh=[](const std::string& path){
        std::ifstream in(path,std::ios::binary|std::ios::ate);
        if(!in)throw std::runtime_error("cannot open mesh");
        const auto n=in.tellg();
        if(n<static_cast<std::streamoff>(br::mesh_header_bytes)||n>static_cast<std::streamoff>(br::mesh_max_bytes))
            throw std::invalid_argument("mesh byte budget exceeded");
        std::vector<std::uint8_t> bytes(static_cast<std::size_t>(n));
        in.seekg(0);
        if(!in.read(reinterpret_cast<char*>(bytes.data()),static_cast<std::streamsize>(bytes.size())))
            throw std::runtime_error("mesh read failed");
        return br::decode_diagnostic_mesh(bytes);
        };
        const auto mesh=read_mesh(argv[1]);
        br::ensure_jolt_runtime();
        Baseline world(mesh,speed,assist,road?&spawn:nullptr,road,.010,!abs_off,require_all_triangles,upstream_grip,kinematic_lean,standstill_feet);
        const auto overlay=[&](const std::string& path){
            auto q=read_mesh(path);
            if(q.origin.east!=mesh.origin.east||q.origin.north!=mesh.origin.north||q.origin.height!=mesh.origin.height)
                throw std::invalid_argument("environment frame mismatch");
            return q;
        };
        if(!support_path.empty())world.add_pedestrian_support(overlay(support_path));
        if(!facade_path.empty())world.add_facade_collision(overlay(facade_path));
        std::cout.imbue(std::locale::classic());std::cout<<std::setprecision(17);
        emit(world.snapshot(),road,&world,nullptr,nullptr,upstream_grip);
        bool route_stopped=false;
        for(unsigned i=0;i<static_cast<unsigned>(count);++i){
            auto c=input;
            if(steering_sweep)c.steer=i<480?input.steer:(i<960?-input.steer:0.);
            if(powered_cycle){
                // Fixed control sequence; never inject velocity or force.
                // 0-2 s start in neutral, 2-2.5 s select first with
                // clutch disengaged, 2.5-3.5 s ramp clutch, 3.5-5 s
                // drive until the last second, then disengage and brake.
                if(i<480){c.starter=true;c.front=.35;c.rear=.35;c.feet=3;}
                else if(i<600){c.gear=1;c.front=.35;c.rear=.35;c.feet=3;}
                else if(i<840){c.gear=1;c.throttle=.35;c.clutch=static_cast<double>(i-600)/240.;
                    // Diagnostic manual rear-brake release overlaps clutch engagement.
                    // No new assist, no torque injection, unchanged default cycle.
                    if(hill_start_overlap)c.rear=.35*(1.-c.clutch);
                }
                else if(i<static_cast<unsigned>(count)-240){c.gear=1;c.throttle=.35;c.clutch=1.;}
                else{c.gear=1;c.front=.5;c.rear=.35;}
            }
            std::optional<br::RouteCommand> track;
            std::optional<br::RoutePace> pace;
            if(follower&&i>=600){
                const auto state=world.snapshot();
                const auto& q=state.chassis.rotation;
                const br::RoutePoint heading{2*(q[0]*q[2]+q[1]*q[3]),1-2*(q[0]*q[0]+q[1]*q[1])};
                track=follower->update({state.chassis.position.x,state.chassis.position.z},heading,
                    std::hypot(state.velocity.x,state.velocity.z));
                route_stopped=route_stopped||track->stop;
                track->stop=route_stopped;
                if(route_stopped)track->steer=0.;
                c.steer=track->steer;
                if(route_stopped){c.throttle=0.;c.clutch=0.;c.front=.5;c.rear=.35;}
                else if(count==7200&&i>=840&&i<static_cast<unsigned>(count)-240){
                    pace=br::route_pace(*track,std::hypot(state.velocity.x,state.velocity.z));
                    c.throttle=pace->throttle;c.clutch=pace->clutch;c.front=pace->front;c.rear=pace->rear;
                }
            }
            if(i==0)c.clutch=0;
            world.step(c);
            if(every_tick||(i+1)%24==0||i+1==static_cast<unsigned>(count))
                emit(world.snapshot(),road,&world,track?&*track:nullptr,pace?&*pace:nullptr,upstream_grip);
        }
    }catch(const std::exception& e){std::cerr<<"baseline rejected: "<<e.what()<<'\n';return 1;}
}

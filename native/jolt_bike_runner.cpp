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
void emit(const br_baseline::Snapshot& s,bool road=false,const Baseline* world=nullptr,const br::RouteCommand* route=nullptr,const br::RoutePace* pace=nullptr){
    std::cout<<"{\"scope\":\""<<(road?"jolt_road_candidate":"jolt_vehicle_comparison")<<"\",\"gameplay_verified\":false,\"zontes_admitted\":false"
        <<",\"tick\":"<<s.tick<<",\"station\":"<<(road?0:1)<<",\"mass_kg\":"<<(road?br_baseline::zontes_running_mass+br_baseline::zontes_rider_mass:br_baseline::mass)
        <<",\"lean_assist\":"<<(s.assist?"true":"false")<<",\"pitch_roll_limit\":false"
        <<",\"position\":";vec(s.chassis.position);
    std::cout<<",\"linear_velocity\":";vec(s.velocity);
    std::cout<<",\"angular_velocity\":";vec(s.angular_velocity);
    const auto& q=s.chassis.rotation;
    std::cout<<",\"rotation_xyzw\":["<<q[0]<<','<<q[1]<<','<<q[2]<<','<<q[3]<<']'
        <<",\"lean_rad\":"<<s.lean<<",\"engine_rpm\":"<<s.rpm
        <<",\"requested_lean_rad\":"<<s.requested_lean<<",\"rider_offset_m\":"<<s.rider_offset
        <<",\"lateral_acceleration_m_s2\":"<<s.lateral_acceleration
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
    if(route){
        std::cout<<",\"route\":{\"steer\":"<<route->steer<<",\"along_m\":"<<route->along_m
            <<",\"offset_m\":"<<route->offset_m<<",\"remaining_m\":"<<route->remaining_m
            <<",\"heading_error_rad\":"<<route->heading_error_rad
            <<",\"stop\":"<<(route->stop?"true":"false")<<",\"stop_reason\":";
        if(route->stop_reason)std::cout<<'"'<<route->stop_reason<<'"';
        else std::cout<<"null";
        std::cout<<'}';
    }
    if(pace)std::cout<<",\"route_target_speed_m_s\":"<<pace->target_m_s;
    std::cout<<",\"wheels\":[";
    for(unsigned i=0;i<2;++i){
        const auto& w=s.wheels[i];if(i)std::cout<<',';
        std::cout<<"{\"contact\":"<<(w.contact?"true":"false")<<",\"evaluated\":"<<(w.evaluated?"true":"false")
            <<",\"spin_rad_s\":"<<w.spin<<",\"steer_rad\":"<<w.steer<<",\"suspension_m\":"<<w.suspension
            <<",\"suspension_lambda_nms\":"<<w.normal_lambda<<",\"longitudinal_lambda_nms\":"<<w.longitudinal_lambda
            <<",\"lateral_lambda_nms\":"<<w.lateral_lambda<<",\"position\":";vec(w.pose.position);
        if(world&&world->uses_physics03()){
            const auto& t=world->tyre(i);
            std::cout<<",\"tyre\":{\"deflection_m\":"<<t.deflection<<",\"rolling_radius_m\":"<<t.rolling_radius
                <<",\"pressure_kpa\":"<<t.pressure_kpa<<",\"temperature_c\":"<<t.temperature
                <<",\"disc_c\":"<<t.disc_c<<",\"utilization\":"<<t.utilization<<",\"grip_scale\":"<<t.grip<<"}";
        }
        if(w.contact){
            std::cout<<",\"point\":";vec(w.point);std::cout<<",\"normal\":";vec(w.normal);
            if(road)std::cout<<",\"contact_surface\":"<<w.contact_surface<<",\"contact_triangle\":"<<w.contact_triangle;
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

// Scripted rider inputs for continuous-route qualification only.
struct RiderStops {
    std::vector<double> stations;
    std::size_t next{};
    unsigned held{}, launch{}, settled_tick{};
    bool braking{};
    double stopped_at{};

    void apply(Control& c, const br::RouteCommand& route, const br_baseline::Snapshot& state, unsigned tick) {
        if(next==stations.size())return;
        const double speed=std::hypot(state.velocity.x,state.velocity.z);
        const double distance=stations[next]-route.along_m;
        if(distance>5.&&!braking)return;
        if(launch!=0){
            const double seconds=launch*br_baseline::dt;
            c.feet=0;
            // Hold the friction zone until the first-gear road speed matches
            // the idling engine. Rev feedback approximates the rider's hand.
            c.throttle=std::clamp(.24+(2050.-state.rpm)*.00022,.10,.55);
            c.clutch=std::min(std::clamp((seconds-.34)*.57,0.,1.),
                              std::clamp(.32+speed*.32,.32,1.));
            c.front=.52*std::clamp((.86-seconds)/.30,0.,1.);
            c.rear=.35*std::clamp((1.04-seconds)/.29,0.,1.);
            if(++launch>5400)throw std::runtime_error("hill restart did not regain riding speed");
            if(seconds>2.&&speed>=.25&&route.along_m-stopped_at>=1.){
                std::cerr<<"RIDER_RESTART "<<next<<' '<<tick<<' '<<route.along_m<<' '<<speed<<'\n';
                ++next;held=launch=0;braking=false;
            }
            return;
        }
        if(distance>1.20&&!braking){
            const double target=std::clamp(distance*.40,.48,1.9);
            c.throttle=std::clamp(.17+.37*(target-speed),0.,.28);
            c.clutch=1.;
            if(speed>target+.10){
                c.throttle=0.;c.clutch=0.;
                c.front=std::clamp((speed-target)*.32,.08,.54);
                c.rear=c.front*.7;
            }else c.front=c.rear=0.;
            return;
        }
        braking=true;
        c.feet=3;c.throttle=0.;c.clutch=0.;c.front=.65;c.rear=.49;
        if(speed<.05){
            if(held==0)settled_tick=tick;
            if(++held==480){
                stopped_at=route.along_m;
                std::cerr<<"RIDER_STOP "<<next<<' '<<settled_tick<<' '<<route.along_m<<' '<<speed<<'\n';
                launch=1;
            }
        }else held=0;
    }
};
}
int main(int argc,char** argv){
    try{
        bool assist=false,road=false,every_tick=false,powered_cycle=false,require_all_triangles=false,road_rider=false,road_dynamics=false,response02=false,physics03=false;
        br_baseline::RoadSpawn spawn{};
        std::string route_path,support_path,facade_path,stop_path;
        std::vector<std::string> corridor_parts;
        while(argc>1){
            const std::string flag=argv[argc-1];
            if(flag=="--lean-assist"&&!assist){assist=true;--argc;}
            else if(flag=="--physics-03"&&!road_dynamics){road_dynamics=response02=physics03=true;--argc;}
            else if(flag=="--response-02"&&!road_dynamics){road_dynamics=response02=true;--argc;}
            else if(flag=="--road-dynamics"&&!road_dynamics){road_dynamics=true;--argc;}
            else if(flag=="--rider-steering"&&!road_rider){road_rider=true;--argc;}
            else if(flag=="--every-tick"&&!every_tick){every_tick=true;--argc;}
            else if(flag=="--require-all-triangles"&&!require_all_triangles){require_all_triangles=true;--argc;}
            else if(flag=="--powered-cycle"&&!powered_cycle){powered_cycle=true;--argc;}
            else if(flag.starts_with("--corridor-part=")){
                if(flag.size()==16||corridor_parts.size()>=16)throw std::invalid_argument("corridor part budget");
                corridor_parts.push_back(flag.substr(16));--argc;
            }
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
            else if(flag.starts_with("--stops-path=")&&stop_path.empty()){
                stop_path=flag.substr(13);
                if(stop_path.empty())throw std::invalid_argument("empty stop path");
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
        if(argc!=4&&argc!=10)throw std::invalid_argument("usage: br_jolt_bike_runner MESH TICKS SPEED [STEER THROTTLE FRONT_BRAKE REAR_BRAKE GEAR CLUTCH] [--lean-assist] [--road-dynamics|--response-02|--physics-03] [--road-spawn=X,Z,DX,DZ] [--every-tick] [--powered-cycle] [--track-path=FILE] [--support-mesh=FILE] [--facade-mesh=FILE]");
        const double count=number(argv[2]),speed=number(argv[3]);
        const bool tracked_cycle=powered_cycle&&!route_path.empty()&&count>=7200;
        const bool corridor=!corridor_parts.empty();
        if(corridor&&(!road||!require_all_triangles||!support_path.empty()))
            throw std::invalid_argument("corridor requires strict road spawn with shared ground");
        if(count<0||count>(tracked_cycle?(corridor?1500000:24000):2400)||std::floor(count)!=count)throw std::invalid_argument("tick count outside budget");
        if(powered_cycle&&(!road||argc!=4||(count!=1440&&count!=2400&&!tracked_cycle)||speed!=0.||!assist))
            throw std::invalid_argument("powered cycle requires road spawn, 1440 or 2400 ticks (7200 to 24000 with tracking), zero speed and lean assist");
        std::optional<br::RouteFollower> follower;
        RiderStops stops;
        if(!stop_path.empty()){
            if(!tracked_cycle||!corridor)throw std::invalid_argument("scheduled stops require a tracked corridor ride");
            std::ifstream file(stop_path,std::ios::binary|std::ios::ate);
            if(!file||file.tellg()<=0||file.tellg()>2048)throw std::invalid_argument("stop file budget");
            file.seekg(0);
            double station, previous=0.;
            while(file>>station){
                if(!std::isfinite(station)||station<previous+20.||station>5950.||stops.stations.size()>=16)
                    throw std::invalid_argument("invalid stop station");
                stops.stations.push_back(station);
                previous=station;
            }
            if(!file.eof()||stops.stations.empty())throw std::invalid_argument("invalid stop file");
        }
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
            follower.emplace(std::move(points),corridor?6000.:500.);
        }
        Control input;
        if(argc==10){
            const auto gear=number(argv[8]);
            if(gear<0||gear>6||std::floor(gear)!=gear)throw std::invalid_argument("invalid gear");
            input={number(argv[4]),number(argv[5]),number(argv[6]),number(argv[7]),number(argv[9]),static_cast<unsigned>(gear)};
        }
        input.validate();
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
        Baseline world(mesh,speed,assist,road?&spawn:nullptr,road,.010,true,require_all_triangles,road_rider||road_dynamics,road_dynamics,response02,physics03);
        const auto overlay=[&](const std::string& path){
            auto q=read_mesh(path);
            if(q.origin.east!=mesh.origin.east||q.origin.north!=mesh.origin.north||q.origin.height!=mesh.origin.height)
                throw std::invalid_argument("environment frame mismatch");
            return q;
        };
        if(!support_path.empty())world.add_pedestrian_support(overlay(support_path));
        if(!facade_path.empty())world.add_facade_collision(overlay(facade_path));
        std::reverse(corridor_parts.begin(),corridor_parts.end());
        for(const auto& part:corridor_parts)world.add_terrain_support(overlay(part),true);
        std::cout.imbue(std::locale::classic());std::cout<<std::setprecision(17);
        emit(world.snapshot(),road,&world);
        const char* route_stop_reason=nullptr;
        std::array<unsigned,2> no_support{},longest_gap{},supported{};
        unsigned driven=0;
        for(unsigned i=0;i<static_cast<unsigned>(count);++i){
            auto c=input;
            if(powered_cycle){
                // Fixed control sequence; never inject velocity or force.
                // 0-2 s start in neutral, 2-2.5 s select first with
                // clutch disengaged, 2.5-3.5 s ramp clutch, 3.5-5 s
                // drive until the last second, then disengage and brake.
                if(i<480){c.starter=true;c.front=.35;c.rear=.35;c.feet=3;}
                else if(i<600){c.gear=1;c.front=.35;c.rear=.35;c.feet=3;}
                else if(i<840){c.gear=1;c.throttle=.35;c.clutch=static_cast<double>(i-600)/240.;}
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
                if(track->stop&&!route_stop_reason){
                    route_stop_reason=track->stop_reason;
                    std::cerr<<"ROUTE_STOP "<<route_stop_reason<<' '<<track->along_m<<' '
                        <<track->heading_error_rad<<' '<<track->offset_m<<'\n';
                }
                track->stop_reason=route_stop_reason;
                track->stop=route_stop_reason!=nullptr;
                if(track->stop)track->steer=0.;
                c.steer=track->steer;
                if(track->stop){c.throttle=0.;c.clutch=0.;c.front=.5;c.rear=.35;}
                else if(tracked_cycle&&i>=840&&i<static_cast<unsigned>(count)-240){
                    pace=br::route_pace(*track,std::hypot(state.velocity.x,state.velocity.z));
                    c.throttle=pace->throttle;c.clutch=pace->clutch;c.front=pace->front;c.rear=pace->rear;
                    stops.apply(c,*track,state,i);
                }
            }
            if(i==0)c.clutch=0;
            world.step(c);
            if(corridor&&i>=600){
                const auto snapshot=world.snapshot();
                ++driven;
                for(unsigned w=0;w<2;++w){
                    if(snapshot.wheels[w].contact){
                        ++supported[w];
                        no_support[w]=0;
                    }else longest_gap[w]=std::max(longest_gap[w],++no_support[w]);
                }
            }
            if(every_tick||(i+1)%24==0||i+1==static_cast<unsigned>(count))
                emit(world.snapshot(),road,&world,track?&*track:nullptr,pace?&*pace:nullptr);
            if(corridor&&route_stop_reason&&std::hypot(world.snapshot().velocity.x,world.snapshot().velocity.z)<.03){
                emit(world.snapshot(),road,&world,track?&*track:nullptr,pace?&*pace:nullptr);
                break;
            }
        }
        if(corridor)std::cerr<<"CORRIDOR_CONTACT "<<driven<<' '<<supported[0]<<' '<<supported[1]<<' '
            <<longest_gap[0]<<' '<<longest_gap[1]<<'\n';
    }catch(const std::exception& e){std::cerr<<"baseline rejected: "<<e.what()<<'\n';return 1;}
}

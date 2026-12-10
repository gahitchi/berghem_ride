// SPDX-License-Identifier: GPL-3.0-only
#include "chrono_tire_reference.hpp"
#include "tire_contact.hpp"
#include <iomanip>
#include <iostream>
#include <locale>
#include <string_view>
namespace {
using br::chrono_reference::Pair;
using br::chrono_reference::Integrator;
double dot(br::Vec3 a,br::Vec3 b){return a.x*b.x+a.y*b.y+a.z*b.z;}
br::Vec3 cross(br::Vec3 a,br::Vec3 b){return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}
br::Vec3 sub(br::Vec3 a,br::Vec3 b){return {a.x-b.x,a.y-b.y,a.z-b.z};}
br::Vec3 add(br::Vec3 a,br::Vec3 b){return {a.x+b.x,a.y+b.y,a.z+b.z};}
void pair(Pair p){std::cout<<'['<<p.x<<','<<p.y<<']';}
struct Phase {const char* name;double vx,vy,spin,deflection,grip;unsigned ticks;};
constexpr Phase phases[]{
    {"preload",0,.05,0,.0055,1,120},
    {"stationary_hold",0,0,0,.0055,1,120},
    {"combined_sliding",.3,.25,0,.0055,1,120},
    {"load_drop",.3,.25,0,.002,1,60},
    {"reversal",-.3,-.25,0,.002,1,120},
    {"detach",0,0,0,-.001,1,24},
    {"reattach",0,0,0,.0055,1,24},
    {"rolling_transition_1",1.5,.1,4.7,.0055,1,120},
    {"rolling_transition_2",2.5,.1,8.0,.0055,1,120},
    {"rolling_combined",8,.7,24,.0055,1,120},
    {"reduced_grip",8,.7,24,.0055,.5,120}
};
void emit_dahl(const br::chrono_reference::DahlResult& a){
    std::cout<<"{\"force_n\":";pair(a.force);
    std::cout<<",\"next_bristle_m\":";pair(a.next);
    std::cout<<",\"raw_force_n\":"<<a.raw_force_n<<",\"limit_n\":"<<a.limit_n
        <<",\"limited\":"<<a.limited<<",\"energy_change_j\":"<<a.energy_change_j
        <<",\"work_j\":"<<a.work_j<<",\"energy_plus_work_j\":"<<a.energy_plus_work_j<<'}';
}
}
int main(int argc,char** argv){
    try{
        const double dt=argc==1?1./240.:(argc==2&&std::string_view(argv[1])=="--fine"?1./480.:0.);
        if(dt==0)throw std::invalid_argument("usage: br_chrono_tire_probe [--fine]");
        auto p=br::synthetic_tire_parameters();
        // Compare tangential formulations on a stationary, upright flat
        // contact: no empirical camber source or rotating frame mismatch.
        p.camber_stiffness_n_rad=0;
        br::TireMemory current;
        Pair be{},trap{};
        unsigned tick=0;
        std::cout.imbue(std::locale::classic());std::cout<<std::setprecision(17)<<std::boolalpha;
        for(const auto& phase:phases){
            const unsigned steps=phase.ticks*(dt<.003?2:1);
            for(unsigned i=0;i<steps;++i){
                const br::TireKinematics k{{0,p.outer_radius_m-phase.deflection,0},{0,0,1},
                    {phase.vx,0,phase.vy},{0,0,-phase.spin}};
                const br::TirePlane plane{{0,0,0},{0,1,0},{0,0,0},phase.grip,1,1};
                const auto o=br::evaluate_tire(p,k,plane,current,dt);current=o.next;
                Pair slip{},steady{},blended{};
                br::chrono_reference::DahlResult a{},b{};
                double weight=0;
                if(o.contact){
                    const auto velocity=add(k.linear_velocity,cross(k.angular_velocity,sub(o.point,k.center)));
                    slip={dot(velocity,o.forward),dot(velocity,o.right)};
                    const double load=o.normal_load_n,ratio=load/p.reference_load_n;
                    // Isotropic Coulomb reference limit uses the smaller
                    // existing axis capacity. Not Chrono's original car data.
                    const double fc=load*std::min(o.mu_x,o.mu_y);
                    a=br::chrono_reference::dahl(be,slip,p.tangential_stiffness_n_m,50,fc,dt,Integrator::backward_euler);
                    b=br::chrono_reference::dahl(trap,slip,p.tangential_stiffness_n_m,50,fc,dt,Integrator::trapezoidal);
                    be=a.next;trap=b.next;
                    // Shared toroidal contact kinematics, Chrono-style
                    // rolling denominator and synthetic characteristic knots.
                    const double denominator=std::abs(o.rolling_speed_m_s)+p.regularization_speed_m_s;
                    const br::chrono_reference::Curve x{ratio*p.longitudinal_stiffness_n,.12,load*o.mu_x,.5,.8*load*o.mu_x};
                    const br::chrono_reference::Curve y{ratio*p.cornering_stiffness_n_rad,.15,load*o.mu_y,.6,.8*load*o.mu_y};
                    steady=br::chrono_reference::combined({-slip.x/denominator,-slip.y/denominator},x,y,1);
                    weight=br::chrono_reference::rolling_weight(o.longitudinal_speed_m_s);
                    blended={(1-weight)*a.force.x+weight*steady.x,(1-weight)*a.force.y+weight*steady.y};
                }else{
                    // Explicit comparison reset; don't claim upstream
                    // detached-state energy accounting.
                    a.energy_change_j=-.5*p.tangential_stiffness_n_m*(be.x*be.x+be.y*be.y);
                    b.energy_change_j=-.5*p.tangential_stiffness_n_m*(trap.x*trap.x+trap.y*trap.y);
                    a.energy_plus_work_j=a.energy_change_j;b.energy_plus_work_j=b.energy_change_j;
                    be={};trap={};
                }
                std::cout<<"{\"scope\":\"prescribed_tire_comparison\",\"calibrated\":false,\"runtime_admitted\":false"
                    <<",\"tick\":"<<++tick<<",\"dt_s\":"<<dt<<",\"phase\":\""<<phase.name<<"\",\"contact\":"<<o.contact
                    <<",\"normal_load_n\":"<<o.normal_load_n<<",\"slip_velocity_m_s\":";pair(slip);
                std::cout<<",\"current_force_n\":";pair({o.longitudinal_force_n,o.lateral_force_n});
                std::cout<<",\"current_energy_residual_j\":"<<o.tangential_energy_residual_j
                    <<",\"current_dissipation_j\":"<<o.tangential_dissipation_j<<",\"dahl_be\":";emit_dahl(a);
                std::cout<<",\"dahl_trapezoidal\":";emit_dahl(b);
                std::cout<<",\"rolling_force_n\":";pair(steady);
                std::cout<<",\"rolling_weight\":"<<weight<<",\"blended_force_n\":";pair(blended);
                std::cout<<",\"blended_work_j\":"<<dt*(blended.x*slip.x+blended.y*slip.y)<<"}\n";
            }
        }
        return 0;
    }catch(const std::exception& e){std::cerr<<"Chrono reference rejected: "<<e.what()<<'\n';return 1;}
}

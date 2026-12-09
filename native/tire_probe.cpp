// SPDX-License-Identifier: GPL-3.0-only
#include "tire_contact.hpp"
#include <iomanip>
#include <iostream>
#include <locale>
#include <numbers>
#include <string>
namespace {
double parse(const char* s){std::size_t end=0;double x=std::stod(s,&end);if(end!=std::string(s).size()||!std::isfinite(x))throw std::invalid_argument("invalid numeric input");return x;}
void vec(br::Vec3 p){std::cout<<'['<<p.x<<','<<p.y<<','<<p.z<<']';}
}
int main(int argc,char** argv){
    try{
        if(argc!=8)throw std::invalid_argument("usage: br_tire_probe VX VZ WHEEL_SPIN_RAD_S CAMBER_DEG DEFLECTION_M GRIP_SCALE TICKS");
        const double vx=parse(argv[1]),vz=parse(argv[2]),spin=parse(argv[3]),angle=parse(argv[4])*std::numbers::pi/180.;
        const double deflection=parse(argv[5]),grip=parse(argv[6]),steps=parse(argv[7]);
        if(steps<1||steps>2400||std::floor(steps)!=steps||std::abs(angle)>1.2||std::abs(vx)>100||std::abs(vz)>100||std::abs(spin)>1000)
            throw std::invalid_argument("probe input outside diagnostic budget");
        const auto p=br::synthetic_tire_parameters();
        const br::Vec3 axis{0,std::sin(angle),std::cos(angle)};
        const double height=(p.outer_radius_m-p.crown_radius_m)*std::cos(angle)+p.crown_radius_m-deflection;
        const br::TireKinematics k{{0,height,0},axis,{vx,0,vz},{0,-spin*axis.y,-spin*axis.z}};
        const br::TirePlane plane{{0,0,0},{0,1,0},{0,0,0},grip,0,1};
        br::TireMemory state;
        std::cout.imbue(std::locale::classic());std::cout<<std::setprecision(17)<<std::boolalpha;
        for(int i=0;i<static_cast<int>(steps);++i){
            const auto o=br::evaluate_tire(p,k,plane,state,1./240.);state=o.next;
            std::cout<<"{\"scope\":\"prescribed_synthetic_tire_probe\",\"calibrated\":false,\"integrated_rig\":false,\"tick\":"<<i+1
                <<",\"contact\":"<<o.contact<<",\"point\":";vec(o.point);
            std::cout<<",\"force\":";vec(o.force);std::cout<<",\"torque_about_center\":";vec(o.torque_about_center);
            std::cout<<",\"normal_load_n\":"<<o.normal_load_n<<",\"slip_ratio\":"<<o.slip_ratio<<",\"slip_angle_rad\":"<<o.slip_angle_rad
                <<",\"camber_rad\":"<<o.camber_rad<<",\"relaxed_longitudinal\":"<<o.relaxed_longitudinal
                <<",\"relaxed_lateral\":"<<o.relaxed_lateral<<",\"friction_utilization\":"<<o.friction_utilization
                <<",\"tangential_power_w\":"<<o.tangential_power_w
                <<",\"sliding\":"<<o.sliding
                <<",\"tangential_elastic_energy_j\":"<<o.tangential_elastic_energy_j
                <<",\"tangential_energy_change_j\":"<<o.tangential_energy_change_j
                <<",\"tangential_work_j\":"<<o.tangential_work_j
                <<",\"tangential_dissipation_j\":"<<o.tangential_dissipation_j
                <<",\"camber_input_work_j\":"<<o.camber_input_work_j
                <<",\"tangential_energy_residual_j\":"<<o.tangential_energy_residual_j
                <<",\"bristle_world\":";vec(o.bristle_world);std::cout<<"}\n";
        }
        return 0;
    }catch(const std::exception& e){std::cerr<<"tire probe rejected: "<<e.what()<<'\n';return 1;}
}

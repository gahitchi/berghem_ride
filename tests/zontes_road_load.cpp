// SPDX-License-Identifier: GPL-3.0-only
#include "zontes_road_load_candidate.hpp"
#include <iostream>
using namespace br::zontes_candidate;
int main(){
    int failed=0;
    auto check=[&](bool ok,const char* name){if(!ok){++failed;std::cerr<<name<<'\n';}};
    constexpr double dt=1./240.,n=reference_load_n*dt;
    for(double x:{0.,.04,.12,.3})for(double y:{0.,.05,.10,.3}){
        const auto g=grip_budget(n,.9,.8,x,y,dt);
        check(std::hypot(g.longitudinal/(n*.9),g.lateral/(n*.8))<=1.+1.e-12,"ellipse budget");
    }
    const auto pure=grip_budget(n,.9,.8,.12,0.,dt);
    check(pure.longitudinal>0.&&pure.lateral==0.,"pure longitudinal");
    const auto heavy=grip_budget(2*n,.9,.8,.12,0.,dt);
    check(heavy.load_factor<1.&&heavy.longitudinal<2*pure.longitudinal,"load sensitivity");
    check(grip_budget(0.,.9,.8,.1,.1,dt).longitudinal==0.,"no load no grip");
    check(drag_force(0.)==0.&&drag_force(20.)==4*drag_force(10.),"quadratic drag");
    check(rolling_torque(20.,1000.,.3,.5,dt)<0.&&rolling_torque(-20.,1000.,.3,.5,dt)>0.,"opposes spin");
    check(rolling_torque(20.,0.,.3,.5,dt)==0.,"airborne rolling loss");
    check(std::abs(rolling_torque(.0001,10000.,.3,.5,dt))*dt<=.0001*.5+1.e-12,"no reverse spin");
    if(!failed)std::cout<<"Zontes road-load candidate PASS\n";
    return failed?1:0;
}

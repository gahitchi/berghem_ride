// SPDX-License-Identifier: GPL-3.0-only
#include "zontes_road_load_candidate.hpp"
#include "road_response.hpp"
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
    namespace road=br::response;
    check(road::road_weight(2.7)==0.&&road::road_weight(6.5)==1.,"walking and road regimes");
    for(double weight:{0.,.2,.7,1.})for(double drive:{-20.,0.,1.,20.}){
        const auto g=road::allocate(pure,n,.9,.8,.12,drive,.65,weight);
        check(g.longitudinal>=0.&&g.lateral>=0.&&
              std::hypot(g.longitudinal/(n*.9),g.lateral/(n*.8))<=1.+1.e-12,"rolling impulse ellipse");
        if(weight==0.)check(g.longitudinal==pure.longitudinal&&g.lateral==pure.lateral,"original budget");
        if(weight==1.)check(g.lateral>0.,"bank reserve");
    }
    check(road::adhesion(0.f,0.f,.06f,.20f,1.)>0.f&&road::adhesion(1.f,.22f,.06f,.20f,1.)==1.f,"sliding falloff");
    road::Damper damper;
    check(damper.update(1000.,.4,true,dt,1.)==1000.,"initial contact");
    const double compression=damper.update(1000.,.39,true,dt,1.);
    const double rebound=damper.update(1000.,.4,true,dt,1.);
    check(0.<compression&&compression<rebound&&rebound<1000.,"digressive damping");
    damper.update(1000.,.435,false,dt,1.);
    check(damper.update(1000.,.38,true,dt,1.)==1000.,"no false compression on landing");
    road::BrakeLine armed,unarmed;
    for(int i=0;i<120;++i){
        armed.update(1.,500.,.3,500.,.6,1.,true,dt);
        unarmed.update(1.,500.,.3,500.,.6,1.,false,dt);
    }
    check(armed.pressure<.25&&armed.pressure>0.&&unarmed.pressure>.99,"independent pressure cap");
    check(armed.update(1.,0.,.3,500.,0.,0.,true,dt)==1.,"static brake hold");
    check(road::lift_scale(100.,225.,1.355,.8)==1.&&
          road::lift_scale(1800.,225.,1.355,.8)<1.,"rear lift margin");
    check(std::abs(rolling_torque(.0001,10000.,.3,.5,dt))*dt<=.0001*.5+1.e-12,"no reverse spin");
    if(!failed)std::cout<<"Zontes road-load candidate PASS\n";
    return failed?1:0;
}

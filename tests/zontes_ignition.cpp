// SPDX-License-Identifier: GPL-3.0-only
#include "zontes_ignition_candidate.hpp"
#include "zontes_powertrain_candidate.hpp"
#include "zontes_thermal_candidate.hpp"
#include <iostream>
using namespace br::zontes_candidate;
int main(){
    const auto p=parameters();
    IgnitionState s;
    IgnitionInput in{true,true,false,false,0,0.,1.,12.5};
    int failed=0;
    auto check=[&](bool ok,const char* name){if(!ok){++failed;std::cerr<<name<<'\n';}};
    auto a=ignition_before(s,in,p,0.,10.);
    check(a.acceleration==0.&&a.starter_nm==0.&&!s.firing,"throttle cannot start");
    in.starter=true;in.gear=1;in.clutch=1.;
    a=ignition_before(s,in,p,0.,10.);
    check(s.starter_interlocked&&a.starter_nm==0.,"gear engaged interlock");
    in.clutch=0.;in.stand_down=true;
    a=ignition_before(s,in,p,0.,10.);
    check(s.starter_interlocked&&a.starter_nm==0.,"stand interlock in gear");
    in.gear=0;
    a=ignition_before(s,in,p,0.,10.);
    check(s.starter_active&&a.starter_nm>0.,"neutral starter");
    ignition_after(s,in,a,p,p.restart_rad_s,false);
    check(s.firing,"starter relight");
    in.starter=false;in.throttle=0.;
    a=ignition_before(s,in,p,p.idle_rad_s-10.,10.);
    check(a.acceleration>0.,"idle compensation");
    ignition_after(s,in,a,p,p.stall_rad_s-1.,false);
    check(!s.firing,"stall");
    in.stand_down=false;in.gear=2;in.clutch=1.;
    a=ignition_before(s,in,p,p.restart_rad_s+1.,10.);
    ignition_after(s,in,a,p,p.restart_rad_s+1.,true);
    check(s.firing,"forward bump start");
    in.kill_enabled=false;
    a=ignition_before(s,in,p,p.idle_rad_s,10.);
    check(!s.firing&&a.acceleration==0.&&s.cutoff,"kill cutoff");
    in.kill_enabled=true;in.fuel_l=0.;
    a=ignition_before(s,in,p,p.idle_rad_s,10.);
    check(!a.enabled,"fuel cutoff");
    const auto t=thermal_step(ThermalState{},0.,2.,.004,false);
    check(t.fuel_used_l==0.&&t.distance_m>0.,"coasting without combustion");
    if(!failed)std::cout<<"Zontes ignition logic PASS\n";
    return failed?1:0;
}

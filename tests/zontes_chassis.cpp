// SPDX-License-Identifier: GPL-3.0-only
#include "zontes_chassis_candidate.hpp"
#include <iostream>
using namespace br::zontes_candidate;
int main(){
    int failed=0;
    auto check=[&](bool ok,const char* name){if(!ok){++failed;std::cerr<<name<<'\n';}};
    const auto base=chassis_setup(225.,.2929,.3069,.010);
    const auto tight=chassis_setup(225.,.2929,.3069,.020);
    check(base.front.max_m>base.front.min_m&&base.rear.max_m>base.rear.min_m,"positive travel");
    check(base.rear.rate_n_m==tight.rear.rate_n_m&&base.rear.damping_ns_m==tight.rear.damping_ns_m,"preload preserves rate");
    check(base.rear.max_m==tight.rear.max_m&&base.rear.min_m==tight.rear.min_m,"preload preserves travel");
    check(tight.rear.preload_m>base.rear.preload_m,"preload adjustable");
    check(base.front_brake_nm>base.rear_brake_nm&&base.rear_brake_nm>0.,"brake capacity");
    try{(void)chassis_setup(225.,.2929,.3069,.031);check(false,"reject out-of-range preload");}
    catch(const std::invalid_argument&){}
    AbsController abs;
    abs.arm(true,true,abs_min_mps);
    check(!abs.armed,"strict arming threshold");
    abs.arm(true,true,10.);
    check(abs.armed,"arm above threshold");
    check(abs.modulate(0,true,10.,5.,1.,.004)<1.&&abs.channel[0].intervening,"release slipping front");
    check(abs.modulate(1,true,10.,10.,1.,.004)==1.&&!abs.channel[1].intervening,"independent rear");
    const auto released=abs.channel[0].scale;
    check(abs.modulate(0,true,10.,8.9,1.,.004)==released,"hold inside hysteresis");
    check(abs.modulate(0,true,10.,10.,1.,.004)>released,"recover pressure");
    check(abs.modulate(0,true,abs_min_mps,0.,.5,.004)==.5,"low speed bypass");
    check(abs.modulate(1,false,10.,0.,.8,.004)==.8,"unobserved contact bypass");
    abs.arm(false,true,10.);
    check(!abs.armed&&abs.modulate(0,true,10.,0.,1.,.004)==1.,"power off conventional brake");
    if(!failed)std::cout<<"Zontes chassis candidate PASS\n";
    return failed?1:0;
}

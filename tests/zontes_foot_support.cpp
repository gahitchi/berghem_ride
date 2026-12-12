// SPDX-License-Identifier: GPL-3.0-only
#include "zontes_foot_support.hpp"
#include <iostream>
using namespace br::zontes_candidate;
int main(){
    int failed=0;
    auto check=[&](bool ok,const char* label){if(!ok){++failed;std::cerr<<label<<'\n';}};
    check(foot_contact(0.,-1.,2.,1.).normal_n==0.,"no penetration");
    check(foot_contact(.02,0.,1.,0.).normal_n==0.,"stowed");
    auto f=foot_contact(.02,0.,1.,1.);
    check(std::abs(f.normal_n-280.)<1.e-9,"spring load");
    check(f.tangent_n<=foot_friction*f.normal_n,"friction bound");
    check(foot_contact(.02,2.,1.,1.).normal_n==0.,"no tensile contact");
    check(foot_contact(.1,-2.,1.,.5).normal_n<=425.,"deployment cap");
    check(foot_contact(.02,0.,0.,1.).tangent_n==0.,"no friction at zero slip");
    auto g=br::advance_foot(0.,true,0.,true,1./240.);
    check(g.deployment>0.&&g.deployment<1.,"deploy slew");
    check(br::advance_foot(g.deployment,true,3.,true,1./240.).deployment==0.,"speed retract");
    check(br::advance_foot(g.deployment,true,0.,false,1./240.).deployment==0.,"upright gate");
    check(automatic_foot_request(0.,0.,false),"standstill auto support");
    check(!automatic_foot_request(1.,0.,false),"no automatic rolling drag");
    check(!automatic_foot_request(.45,0.,false),"no new deployment in hysteresis band");
    check(automatic_foot_request(.45,.5,false),"retain deployment in hysteresis band");
    check(!automatic_foot_request(.55,1.,false),"retract above standstill envelope");
    check(!automatic_foot_request(0.,1.,true),"launch intent releases auto support");
    check(br::advance_foot(0.,true,1.,true,1./240.).deployment>0.,"explicit request remains possible at walking speed");
    if(!failed)std::cout<<"Zontes foot support candidate PASS\n";
    return failed?1:0;
}

// SPDX-License-Identifier: GPL-3.0-only
#include "zontes_electrical_candidate.hpp"
#include <iostream>
using namespace br::zontes_candidate;
int main(){
    const br::DriveParameters p{};
    ElectricalState s;
    int failed=0;
    auto check=[&](bool ok,const char* name){if(!ok){++failed;std::cerr<<name<<'\n';}};
    auto step=[&](ElectricalState initial,ElectricalInput in){
        auto o=electrical_step(initial,in,p,1./240.);
        check(std::abs(o.bus_residual_a)<1.e-8,"Kirchhoff balance");
        check(o.soc>=0.&&o.soc<=1.&&o.bus_v>=0.&&o.bus_v<=regulator_v,"bounded state");
        check(o.starter_nm*in.crank_rad_s<=o.starter_w+1.e-8,"starter energy bound");
        check(o.generator_w<=o.generator_nm*in.crank_rad_s+1.e-8,"alternator energy bound");
        return o;
    };
    auto off=step(s,{});
    check(off.battery_a>0.&&off.soc<s.soc&&off.starter_nm==0.,"standby");
    ElectricalInput in{true,false,false,false,0,0.};
    auto on=step(s,in);
    check(on.bus_v<off.bus_v&&on.accessory_a>off.accessory_a,"ignition load");
    in.lamps=lamp_high|lamp_left|lamp_right;in.braking=true;
    auto lit=step(s,in);
    check(lit.accessory_a>on.accessory_a&&lit.bus_v<on.bus_v,"lights and brake load");
    in.starter=true;
    auto crank=step(s,in);
    check(crank.starter_a>0.&&crank.starter_nm>0.&&crank.bus_v<lit.bus_v,"starter sag");
    in.crank_rad_s=100.;
    auto spinning=step(s,in);
    check(spinning.starter_a<crank.starter_a,"back EMF");
    in.starter=false;in.crank_rad_s=450.;in.lamps=0;in.braking=false;
    auto charging=step(s,in);
    check(charging.battery_a<0.&&charging.soc>s.soc&&charging.generator_nm>0.,"regulated charging");
    auto full=s;full.soc=1.;
    check(step(full,in).battery_a>=-1.e-10,"full battery charge limit");
    auto empty=s;empty.soc=0.;in.crank_rad_s=0.;in.starter=true;
    auto depleted=step(empty,in);
    check(depleted.brownout&&depleted.starter_nm<1.e-9&&depleted.soc==0.,"depleted battery");
    in.powered=false;
    check(step(s,in).starter_a==0.,"ignition off inhibits starter");
    try{in.lamps=8;electrical_step(s,in,p,.004);check(false,"invalid bitmask accepted");}
    catch(const std::invalid_argument&){}
    if(!failed)std::cout<<"Zontes electrical candidate PASS\n";
    return failed?1:0;
}

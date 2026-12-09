// SPDX-License-Identifier: GPL-3.0-only
#include "jolt_world.hpp"
#include <cmath>
#include <iostream>
#include <stdexcept>
void require(bool b){if(!b)throw std::runtime_error("fixture failed");}
int main(){
    for(unsigned hz:{120u,240u,480u}){
        br::JoltWorld world(hz);
        require(world.snapshot().position.y==2.0);
        bool rejected=false;
        try{world.step({.tick=1});}catch(const std::invalid_argument&){rejected=true;}
        require(rejected && world.snapshot().tick==0);
        rejected=false;
        try{world.step({.tick=0,.throttle=1});}catch(const std::invalid_argument&){rejected=true;}
        require(rejected && world.snapshot().tick==0);
        for(unsigned i=0;i<hz/4;++i)world.step({.tick=i});
        auto free=world.snapshot();
        require(std::abs(free.position.y-(2.0-0.5*9.81*0.25*0.25))<0.03);
        require(std::abs(free.velocity.y+9.81*0.25)<0.04);
        for(unsigned i=hz/4;i<3*hz;++i)world.step({.tick=i});
        auto rest=world.snapshot();
        require(rest.position.finite() && rest.velocity.finite());
        require(std::abs(rest.position.y-0.5)<0.04 && std::abs(rest.velocity.y)<0.05);
        std::cout<<"{\"scope\":\"synthetic_jolt_sphere\",\"hz\":"<<hz<<",\"freefall_y\":"<<free.position.y<<",\"rest_y\":"<<rest.position.y<<",\"gameplay_verified\":false}\n";
    }
}

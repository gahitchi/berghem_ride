// SPDX-License-Identifier: GPL-3.0-only
#include "jolt_world.hpp"
#include "fixture_geometry.hpp"
#include <array>
#include <iomanip>
#include <iostream>
#include <locale>
int main(){
    std::cout.imbue(std::locale::classic());
    std::cout<<std::setprecision(17);
    br::JoltWorld world(br::fixture::tick_rate);
    constexpr std::array<unsigned,7> ticks{0,1,60,120,240,480,720};
    std::cout<<"{\"scope\":\"native_fixture_trace\",\"hz\":"<<br::fixture::tick_rate
             <<",\"gameplay_verified\":false,\"samples\":[";
    bool first=true;
    for(auto tick:ticks){
        while(world.snapshot().tick<tick)world.step({.tick=world.snapshot().tick});
        auto s=world.snapshot();
        if(!s.position.finite()||!s.velocity.finite()||s.tick!=tick)return 2;
        if(!first)std::cout<<',';
        first=false;
        std::cout<<"{\"tick\":"<<s.tick<<",\"position\":["<<s.position.x<<','<<s.position.y<<','<<s.position.z
                 <<"],\"velocity\":["<<s.velocity.x<<','<<s.velocity.y<<','<<s.velocity.z<<"]}";
    }
    std::cout<<"]}\n";
}

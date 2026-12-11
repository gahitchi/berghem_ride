// SPDX-License-Identifier: GPL-3.0-only
#include "route_follower.hpp"
#include <iostream>

int main(){
    const auto require=[](bool pass){if(!pass)throw std::runtime_error("route follower contract failure");};
    br::RouteFollower line({{0,0},{10,0}});
    auto a=line.update({0,0},{1,0},2.);
    require(!a.stop&&std::abs(a.steer)<1e-12&&a.along_m==0.);
    a=line.update({1,.4},{1,0},2.);
    require(!a.stop&&a.steer>0&&std::abs(a.offset_m-.4)<1e-12);
    a=line.update({2,-.4},{1,0},2.);
    require(!a.stop&&a.steer<0);
    br::RouteFollower curve({{0,0},{2,0},{6,-1},{10,-2}});
    a=curve.update({1,0},{1,0},3.);
    require(!a.stop&&a.steer>0);
    br::RouteFollower endpoint({{0,0},{2,0}});
    a=endpoint.update({1,0},{1,0},1.);
    require(a.stop);
    br::RouteFollower deviation({{0,0},{10,0}});
    a=deviation.update({0,2},{1,0},1.);
    require(a.stop);
    br::RouteFollower reverse({{0,0},{10,0}});
    require(reverse.update({0,0},{-1,0},1.).stop);
    bool rejected=false;
    try{br::RouteFollower bad({{0,0},{0,0}});}catch(const std::invalid_argument&){rejected=true;}
    require(rejected);
    br::RouteCommand cruise{0.,0.,0.,30.,false};
    const auto slow=br::route_pace(cruise,1.);
    require(slow.target_m_s==2.4&&slow.throttle==.35&&slow.front==0.&&slow.clutch==1.);
    const auto overspeed=br::route_pace(cruise,6.);
    require(overspeed.throttle==0.&&overspeed.front==.35&&overspeed.rear>0.&&overspeed.clutch==0.);
    auto turn=cruise;turn.steer=.35;
    require(br::route_pace(turn,2.).target_m_s<slow.target_m_s);
    auto end=cruise;end.remaining_m=1.5;
    require(br::route_pace(end,2.).target_m_s<slow.target_m_s);
    require(br::route_pace(turn,2.).front>0.);
    std::cout<<"route follower control contract passed\n";
}

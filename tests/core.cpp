// SPDX-License-Identifier: GPL-3.0-only
#include "core.hpp"
#include <iostream>
#include <limits>
#include <stdexcept>
void require(bool ok){if(!ok)throw std::runtime_error("contract assertion failed");}
template<class F> void rejects(F f){
    bool caught=false;
    try{f();}catch(const std::invalid_argument&){caught=true;}
    require(caught);
}
int main(){
    for(auto hz:{120u,240u,480u}){
        br::Clock c(hz);
        for(unsigned i=0;i<hz;++i)c.advance();
        require(c.seconds()==1.0 && c.tick()==hz);
        require(std::abs(c.dt()*hz-1.0)<1e-14);
    }
    rejects([]{br::Clock c(0);});
    rejects([]{br::Clock c(10001);});
    br::GeoPoint o{550000,5060000,250}, p{550012.25,5060004.5,252};
    auto v=br::local(p,o);
    require(v.x==12.25 && v.y==2 && v.z==-4.5);
    auto q=br::absolute(v,o);
    require(q.east==p.east && q.north==p.north && q.height==p.height);
    br::GeoPoint n{550010,5060002,250};
    auto w=br::local(q,n);
    require(w.x==2.25 && w.z==-2.5);
    br::InputFrame in{.steer=-1,.throttle=1,.shift=-1};in.validate();
    rejects([]{br::InputFrame a{.steer=1.1};a.validate();});
    rejects([]{br::InputFrame a{.throttle=-0.1};a.validate();});
    rejects([]{br::InputFrame a{.front_brake=std::numeric_limits<double>::quiet_NaN()};a.validate();});
    rejects([]{br::InputFrame a{.shift=2};a.validate();});
    rejects([]{br::local({std::numeric_limits<double>::infinity(),0,0},{});});
    std::cout<<"Core contract passed (synthetic; not motorcycle validation)\n";
}

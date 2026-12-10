// SPDX-License-Identifier: GPL-3.0-only
#include "core.hpp"
#include "drivetrain.hpp"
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
    // Explicit primary ratio, neutral and both torque directions.
    br::DriveParameters drive;
    drive.validate();
    require(drive.primary_ratio==1.0);
    for(unsigned gear=1;gear<=drive.gear_ratios.size();++gear)
        require(drive.crank_to_wheel(gear)==drive.final_ratio*drive.gear_ratios[gear-1]);
    drive.primary_ratio=3.0;
    drive.final_ratio=43./14.;
    drive.validate();
    require(drive.crank_to_wheel(0)==0);
    require(drive.crank_to_gearbox_output(1)==9.0);
    require(std::abs(drive.crank_to_wheel(1)-9.*43./14.)<1e-12);
    rejects([&]{drive.crank_to_wheel(7);});
    rejects([]{br::DriveParameters p;p.primary_ratio=0;p.validate();});
    rejects([]{br::DriveParameters p;p.primary_ratio=std::numeric_limits<double>::infinity();p.validate();});
    rejects([]{br::DriveParameters p;p.primary_ratio=std::numeric_limits<double>::max();p.validate();});
    for(double shaft_speed:{0.,200.}){
        br::DriveState ds;ds.gear=1;
        br::DriveInput di;di.gear=1;di.clutch_engagement=.5;
        di.wheel_forward_rad_s=shaft_speed/drive.crank_to_wheel(1);
        auto result=br::evaluate_drive(drive,ds,di,1./240.);
        require(result.ratio==drive.crank_to_wheel(1));
        require(std::abs(result.wheel_nm-result.ratio*result.clutch_nm)<1e-10);
        require((shaft_speed==0&&result.wheel_nm>0)||(shaft_speed==200&&result.wheel_nm<0));
        require(std::abs(result.energy_residual_j)<1e-8);
    }
    std::cout<<"Core contract passed (synthetic; not motorcycle validation)\n";
}

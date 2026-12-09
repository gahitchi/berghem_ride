// SPDX-License-Identifier: GPL-3.0-only
#include "drivetrain.hpp"
#include <iostream>
#include <iomanip>
#include <locale>
int main(){
    try{
        br::DriveParameters p;
        br::DriveState s;
        std::cout.imbue(std::locale::classic());
        std::cout<<std::setprecision(17)<<std::boolalpha;
        for(unsigned tick=0;tick<1440;++tick){
            br::DriveInput in;
            const char* phase="idle";
            if(tick>=24&&tick<480){
                phase="loaded_clutch";in.gear=1;in.clutch_engagement=tick==24?0:1;
            }else if(tick>=480&&tick<960){
                phase="neutral_restart";in.starter=true;
            }else if(tick>=960&&tick<1080){
                phase="ignition_off";in.ignition=false;
            }else if(tick>=1080){
                phase="reverse_shaft";in.ignition=false;in.gear=1;
                in.clutch_engagement=tick==1080?0:1;in.wheel_forward_rad_s=-10;
            }
            const auto o=br::evaluate_drive(p,s,in,1./240.);s=o.next;
            std::cout<<"{\"tick\":"<<tick+1<<",\"phase\":\""<<phase<<"\",\"engine_rad_s\":"<<s.engine_rad_s
                <<",\"firing\":"<<s.firing<<",\"gear\":"<<s.gear<<",\"starter_active\":"<<o.starter_active
                <<",\"stall\":"<<o.stalled_this_tick<<",\"start\":"<<o.started_this_tick
                <<",\"stop\":"<<o.zero_stop<<",\"stop_reaction_nm\":"<<o.stop_reaction_nm
                <<",\"clutch_loss_j\":"<<o.clutch_loss_j<<",\"starter_work_j\":"<<o.starter_work_j
                <<",\"energy_residual_j\":"<<o.energy_residual_j<<"}\n";
        }
    }catch(const std::exception& e){std::cerr<<"drive probe rejected: "<<e.what()<<'\n';return 1;}
}

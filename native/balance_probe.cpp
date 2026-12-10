// SPDX-License-Identifier: GPL-3.0-only
#include "rider_balance.hpp"
#include <iostream>
#include <iomanip>
#include <locale>
int main(){
    try{
        const br::BalanceParameters p;
        std::cout.imbue(std::locale::classic());
        std::cout<<std::setprecision(17)<<std::boolalpha;
        // Prescribed observations only: no dynamics or stability claim.
        for(double v:{-2.,0.,.5,1.,2.,4.,8.,15.})
            for(double turn:{-1.,0.,1.})
                for(double lean:{-.3,0.,.3})
                    for(double rate:{-.5,0.,.5}){
                        const auto o=br::evaluate_balance(p,{turn,v,lean,rate,0,0,true,true});
                        std::cout<<"{\"speed_m_s\":"<<v<<",\"turn\":"<<turn<<",\"lean_rad\":"<<lean
                            <<",\"roll_rate_rad_s\":"<<rate<<",\"gate\":\""<<br::balance_gate_name(o.gate)
                            <<"\",\"blend\":"<<o.blend<<",\"target_lean_rad\":"<<o.target_lean_rad
                            <<",\"target_steer_rad\":"<<o.target_steer_rad<<",\"torque_nm\":"<<o.torque_nm
                            <<",\"limited\":"<<o.torque_limited<<"}\n";
                    }
        for(const auto& i:{br::BalanceInput{1,8,0,0,0,0,false,true},br::BalanceInput{1,8,1.1,0,0,0,true,true}}){
            const auto o=br::evaluate_balance(p,i);
            std::cout<<"{\"gate\":\""<<br::balance_gate_name(o.gate)<<"\",\"torque_nm\":"<<o.torque_nm<<"}\n";
        }
    }catch(const std::exception& e){std::cerr<<"balance probe rejected: "<<e.what()<<'\n';return 1;}
}

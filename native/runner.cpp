// SPDX-License-Identifier: GPL-3.0-only
#include "core.hpp"
#include <iostream>
int main() {
    br::Clock clock;
    for(int i=0;i<240;++i){
        br::InputFrame input{.tick=clock.tick()};
        input.validate();
        clock.advance();
    }
    std::cout << "{\"scope\":\"clock_and_input_contract\",\"ticks\":" << clock.tick()
              << ",\"seconds\":" << clock.seconds()
              << ",\"physical_backend\":false,\"gameplay_verified\":false}\n";
    return clock.tick()==240 && clock.seconds()==1.0 ? 0 : 1;
}

// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "core.hpp"
#include <memory>
namespace br {
class JoltWorld final : public SimulationWorld {
    struct Impl;
    std::unique_ptr<Impl> p_;
public:
    explicit JoltWorld(unsigned hz=240);
    ~JoltWorld() override;
    JoltWorld(const JoltWorld&)=delete;
    JoltWorld& operator=(const JoltWorld&)=delete;
    void step(const InputFrame&) override;
    Snapshot snapshot() const override;
};
}

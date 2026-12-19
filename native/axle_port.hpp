// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <Jolt/Physics/Vehicle/VehicleConstraint.h>
// This build reserves VehicleConstraint user data for a two-wheel port.
// Bodies are non-sleeping, stable for the constraint lifetime. No external
// body lookup or lock is allowed inside the Jolt constraint solve.
namespace structure01 {
struct Ports {
    float steer{};
    bool support = true;
    JPH::Vec3 balance = JPH::Vec3::sZero();
    JPH::Body *axle[2]{};
    static JPH::Body *body(const JPH::VehicleConstraint &v, const JPH::Wheel *w) {
        if (auto p = reinterpret_cast<Ports *>(v.GetUserData())) {
            if (auto b = p->axle[w == v.GetWheel(0) ? 0 : 1])
                return b;
        }
        return v.GetVehicleBody();
    }
};
} // namespace structure01

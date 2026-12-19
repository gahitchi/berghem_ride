// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <Jolt/Physics/Body/Body.h>
namespace structure01 {
// Reserved body user data on this project's structural path. One island
// writes each dynamic body's accumulator during Jolt's impulse store.
struct ContactWork {
    JPH::Vec3 v, w;
    double rigid{};
    static void record(const JPH::Body &body, JPH::RVec3Arg p, JPH::Vec3Arg impulse) {
        if (auto *log = reinterpret_cast<ContactWork *>(body.GetUserData())) {
            auto initial = log->v + log->w.Cross(JPH::Vec3(p - body.GetCenterOfMassPosition()));
            log->rigid += .5 * impulse.Dot(initial + body.GetPointVelocity(p));
        }
    }
};
} // namespace structure01

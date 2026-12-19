// SPDX-License-Identifier: GPL-3.0-only
#include "structure01.hpp"
#include <iostream>
using namespace structure01;
static void check(bool result, const char *msg) {
    if (!result)
        throw std::runtime_error(msg);
}
int main() {
    float mass = 0;
    Vec3 center = Vec3::sZero();
    for (auto &p : parts) {
        mass += p.mass;
        center += p.mass * p.p;
        check(p.inertia.ReduceMin() > 0 &&
                  p.inertia.ReduceMax() * 2 <= p.inertia.GetX() + p.inertia.GetY() + p.inertia.GetZ(),
              "invalid principal inertia");
    }
    check(std::abs(mass - 225) < .001f, "mass");
    center /= mass;
    std::cout << "nominal center y,z " << center.GetY() << " " << center.GetZ() << "\n";
    auto beams = assembly();
    check(beams.size() == 20, "unexpected connectivity");
    for (auto &b : beams) {
        auto q = Quat::sRotation(Vec3(1, 2, -3).Normalized(), 1.1f);
        Vec3 omega(2, -3, 4);
        auto state = [&](Part i) {
            auto p = q * parts[i].p;
            return State{RVec3(p), q, omega.Cross(p), omega};
        };
        auto x = state(b.a), y = state(b.b);
        auto [f, t, c] = b.evaluate(x, y, true);
        check(f.Length() / b.s.axial < 1.e-6f && t.Length() / b.s.bend < 1.e-6f && !b.broken,
              "rigid motion strain");
        y.p += RVec3(.001, .002, -.003);
        y.q = Quat::sRotation(Vec3::sAxisZ(), .004f) * q;
        auto load = b.evaluate(x, y, false);
        auto j = load.f / load.f.Length();
        auto m = load.t / load.f.Length();
        auto l1 = Vec3(x.p).Cross(j) + Vec3(load.at - x.p).Cross(j) + m;
        auto l2 = Vec3(y.p).Cross(-j) + Vec3(load.at - y.p).Cross(-j) - m;
        check((l1 + l2).Length() < 1.e-4f, "angular impulse");
        Vec3 d = 2 * b.s.yield_m * b.axis, a = Vec3::sZero();
        b.project(d, a, true);
        check(std::abs(b.set.Length() - b.s.yield_m) < 1.e-6f, "return map");
        auto saved = b.travel;
        d = b.set;
        b.project(d, a, true);
        check(d.Length() < 1.e-6f && b.travel == saved, "elastic unload");
        d = b.set + Vec3(.1f, 0, 0);
        b.project(d, a, true);
        check(b.broken, "failure");
        auto w = b.bound(b.a, .1f);
        check(safe_step(w, b.s.loss) >= 9 * safe_step(100 * w, b.s.loss), "insufficient refinement");
        check(b.bound(b.a, .2f) > w, "mount inertia");
    }
    // Independent axial, shear, bend and twist at coincident ports.
    Beam b(Frame, Head, rail, parts[Frame].p, Vec3::sAxisZ());
    State x{RVec3(parts[Frame].p), Quat::sIdentity(), Vec3::sZero(), Vec3::sZero()};
    State y{RVec3(parts[Head].p), Quat::sIdentity(), Vec3::sZero(), Vec3::sZero()};
    y.p += RVec3(.001, 0, .001);
    auto load = b.evaluate(x, y, false);
    check((load.f - Vec3(390, 0, 650)).Length() < .1f, "section force");
    for (auto axis : {Vec3::sAxisX(), Vec3::sAxisZ()}) {
        y.q = Quat::sRotation(axis, .01f);
        auto t = b.evaluate(x, y, false).t;
        check((t - axis * (axis.GetX() ? 480.f : 320.f)).Length() < .001f, "section torque");
    }

    // Proportional loading has a closed form independent of partition.
    for (int count : {1, 7, 73, 1000}) {
        Beam path(Frame, Head, rail, parts[Frame].p, Vec3::sAxisZ());
        double length = rail.yield_m + rail.rupture_m;
        float rate = .1f;
        for (int i = 1; i <= count; i++) {
            Vec3 d = path.axis * (rate * i / count), a = Vec3::sZero();
            path.project(d, a, true);
            if (!path.broken)
                continue;
            double distance = rate * (i - 1 + path.fraction) / count;
            check(std::abs(distance - length) < 2e-6, "rupture localization");
            check(std::abs(path.travel - rail.rupture_m) < 1e-7, "plastic overshoot");
            check(std::abs(path.plastic_work - rail.axial * rail.yield_m * rail.rupture_m) < .02,
                  "plastic work");
            check(std::abs(path.rupture_energy - .5 * rail.axial * rail.yield_m * rail.yield_m) < .01,
                  "rupture energy");
            break;
        }
        check(path.broken, "missed rupture");
    }
    Beam reverse(Frame, Head, rail, parts[Frame].p, Vec3::sAxisZ());
    Vec3 d = rail.yield_m * Vec3::sAxisZ(), a = Vec3::sZero();
    reverse.project(d, a, false);
    d = -2 * d;
    reverse.project(d, a, true);
    check(std::abs(reverse.yield_fraction - 2.f / 3) < 1e-5, "load reversal");
    check(reverse.plastic_work > 0 && reverse.travel > 0, "irreversibility");
}

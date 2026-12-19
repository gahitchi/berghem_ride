// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <Jolt/Jolt.h>
#include <Jolt/Physics/PhysicsSystem.h>
#include "axle_port.hpp"
#include "contact_work.hpp"
#include "road_response.hpp"
#include "road_rider.hpp"
#include "zontes_chassis_candidate.hpp"
#include <Jolt/Physics/Body/BodyCreationSettings.h>
#include <Jolt/Physics/Collision/CollideShape.h>
#include <Jolt/Physics/Collision/SimShapeFilter.h>
#include <Jolt/Physics/Collision/CollisionCollectorImpl.h>
#include <Jolt/Physics/Collision/GroupFilterTable.h>
#include <Jolt/Physics/Collision/Shape/BoxShape.h>
#include <Jolt/Physics/Collision/Shape/CapsuleShape.h>
#include <Jolt/Physics/Collision/Shape/StaticCompoundShape.h>
#include <Jolt/Physics/Collision/Shape/OffsetCenterOfMassShape.h>
#include <Jolt/Physics/Collision/Shape/CylinderShape.h>
#include <Jolt/Physics/Collision/Shape/RotatedTranslatedShape.h>
#include <Jolt/Physics/Constraints/DistanceConstraint.h>
#include <Jolt/Physics/Constraints/HingeConstraint.h>
#include <Jolt/Physics/Constraints/SliderConstraint.h>
#include <Jolt/Physics/Vehicle/VehicleCollisionTester.h>
#include <Jolt/Physics/Vehicle/VehicleConstraint.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <stdexcept>
#include <vector>

namespace structure01 {
using namespace JPH;
enum Part { Frame, Motor, Tank, Tail, Head, Yoke, Bars, Fork, Front, Pivot, Arm, Rear, Lower, Eye, Torso, N };
struct Station {
    const char *name;
    float mass;
    Vec3 p, inertia, box;
};
// SI. Local datum as in Physics 03. Positions relative to the rear contact
// patch in the asset, translated to the frame datum here. Boxes are half sizes.
inline const Vec3 origin(0, .8f, .6775f);
inline const Station parts[N] = {
    {"frame", 67, origin, {6, 5, 3}, {.105f, .10f, .14f}}, // 28 kg frame and services + 39 pelvis/legs
    {"engine", 34, {0, .466f, .74f}, {.93f, .81f, .72f}, {.14f, .155f, .145f}},
    {"tank", 18, {0, .78f, .915f}, {.45f, .48f, .33f}, {.115f, .09f, .12f}},
    {"tail", 9, {0, .832f, .202f}, {.56f, .54f, .11f}, {.09f, .055f, .235f}},
    {"head", 6, {0, .76f, 1.10f}, {.11f, .09f, .08f}, {.05f, .075f, .05f}},
    {"yoke", 5, {0, .807f, 1.15f}, {.105f, .085f, .097f}, {.122f, .085f, .045f}},
    {"bars", 3, {0, 1.01f, .94f}, {.045f, .16f, .16f}, {.416f, .09f, .14f}},
    {"fork", 4, {0, .665f, 1.18f}, {.126f, .067f, .126f}, {.108f, .106f, .038f}},
    {"front", 10, {0, .3029f, 1.355f}, {.429f, .225f, .225f}, {.055f, .282f, .282f}},
    {"pivot", 6, {0, .389f, .571f}, {.105f, .122f, .118f}, {.13f, .069f, .06f}},
    {"arm", 10, {0, .355f, .31f}, {.31f, .42f, .156f}, {.135f, .04f, .16f}},
    {"rear", 12, {0, .3169f, 0}, {.565f, .3f, .3f}, {.065f, .296f, .296f}},
    {"lower", 3, {0, .437f, 1.296f}, {.09f, .055f, .09f}, {.106f, .095f, .035f}},
    {"eye", 2, {0, .664f, .49f}, {.026f, .032f, .029f}, {.046f, .041f, .029f}},
    {"torso", 36, {0, 1.126f, .63f}, {1.72f, .81f, 1.59f}, {.145f, .19f, .104f}}};
struct Section {
    float yield_m, yield_rad, rupture_m;
    float axial, shear, bend, twist, loss; // N/m, N/m, Nm/rad, Nm/rad, seconds
};
inline const Section rail{.018f, .063f, .038f, 650000, 390000, 48000, 32000, .00022f},
    weld{.014f, .054f, .023f, 820000, 530000, 62000, 41000, .00021f},
    bolt{.012f, .056f, .015f, 480000, 330000, 23000, 16000, .00025f},
    tube{.014f, .052f, .047f, 570000, 320000, 30000, 18000, .00021f},
    trim{.011f, .069f, .028f, 190000, 125000, 7800, 5200, .00032f};
struct State {
    RVec3 p;
    Quat q;
    Vec3 v, w;
    Vec3 velocity(RVec3Arg x) const { return v + w.Cross(Vec3(x - p)); }
};
struct Wrench {
    Vec3 f, t;
    RVec3 at;
};
struct Beam {
    Part a, b;
    Section s;
    Vec3 anchor, axis;
    Vec3 set = Vec3::sZero(), bend = Vec3::sZero();
    float travel{};
    bool broken{};
    double plastic_work{}, rupture_energy{}, yield_time = -1, break_time = -1;
    Vec3 previous_gap = Vec3::sZero(), previous_rot = Vec3::sZero();
    float last_ratio{}, yield_fraction{};
    float elastic{}, utilization{}, fraction = 1;
    float energy(Vec3 d, Vec3 r) const {
        auto square = [](float x) { return x * x; };
        return .5f * (s.shear * d.LengthSq() + (s.axial - s.shear) * square(d.Dot(axis)) +
                      s.bend * r.LengthSq() + (s.twist - s.bend) * square(r.Dot(axis)));
    }
    // Elliptical elastic domain in co-rotating section coordinates.
    // Radial return, perfect plasticity. Only commit once per drift.
    void project(Vec3 &d, Vec3 &a, bool commit) {
        d -= set;
        a -= bend;
        float r =
            std::sqrt(d.LengthSq() / (s.yield_m * s.yield_m) + a.LengthSq() / (s.yield_rad * s.yield_rad));
        utilization = r;
        fraction = 1;
        if (!commit || r <= 1) {
            previous_gap = d;
            previous_rot = a;
            return;
        }
        auto dp = d * (1 - 1 / r), da = a * (1 - 1 / r);
        float increment = s.yield_m * (r - 1);
        fraction = std::min(1.f, (s.rupture_m - travel) / increment);
        // Yield traction dotted with the actual plastic increment.
        plastic_work += 2. * energy(d / r, a / r) * (r - 1) * fraction;
        // Intersect the actual six-dimensional strain chord with the
        // unit yield sphere. Use the exit root, also for load reversal.
        Vec3 u = previous_gap / s.yield_m, v = previous_rot / s.yield_rad;
        Vec3 du = d / s.yield_m - u, dv = a / s.yield_rad - v;
        double A = du.LengthSq() + dv.LengthSq(), B = u.Dot(du) + v.Dot(dv);
        double slack = std::max(0., 1. - u.LengthSq() - v.LengthSq());
        double det = std::sqrt(B * B + A * slack);
        double exit = B > 0 ? slack / (det + B) : (A > 0 ? (det - B) / A : 0);
        yield_fraction = float(std::clamp(exit, 0., 1.));
        fraction = yield_fraction + (1 - yield_fraction) * fraction;
        float accepted = std::min(s.rupture_m - travel, increment);
        set += dp * (accepted / increment);
        bend += da * (accepted / increment);
        travel += accepted;
        d -= dp;
        a -= da;
        previous_gap = d;
        previous_rot = a;
        broken = travel >= s.rupture_m;
        if (broken)
            rupture_energy = energy(d, a);
    }
    Beam(Part i, Part j, Section k, Vec3 point, Vec3 direction)
        : a(i), b(j), s(k), anchor(point), axis(direction.Normalized()) {}
    // Both section ends extrapolate to one material interface. Evaluate
    // objective rates at the same spatial point, including rotational transport.
    Wrench evaluate(const State &x, const State &y, bool commit) {
        auto pa = x.p + RVec3(x.q * (anchor - parts[a].p));
        auto pb = y.p + RVec3(y.q * (anchor - parts[b].p));
        auto mid = (pa + pb) * .5;
        auto q = x.q.SLERP(y.q, .5f);
        Vec3 gap = q.Conjugated() * Vec3(pb - pa);
        auto rel = (y.q * x.q.Conjugated()).EnsureWPositive();
        float n = rel.GetXYZ().Length();
        Vec3 rot = q.Conjugated() * rel.GetXYZ() * (n > 1.e-6f ? 2 * std::atan2(n, rel.GetW()) / n : 2.f);
        project(gap, rot, commit);
        last_ratio = std::min(1.f, utilization);
        elastic = broken ? 0 : energy(gap, rot);
        auto stress = [&](Vec3 d, float k, float l) { return q * (l * d + (k - l) * axis.Dot(d) * axis); };
        return {
            stress(gap + s.loss * (q.Conjugated() * (y.velocity(mid) - x.velocity(mid))), s.axial, s.shear),
            stress(rot + s.loss * (q.Conjugated() * (y.w - x.w)), s.twist, s.bend), mid};
    }
    float bound(Part i, float radius) const {
        const auto &p = parts[i];
        return 2 * (std::max(s.axial, s.shear) * (1 / p.mass + radius * radius / p.inertia.ReduceMin()) +
                    std::max(s.bend, s.twist) / p.inertia.ReduceMin());
    }
};
inline std::vector<Beam> assembly() {
    const auto X = Vec3::sAxisX(), Y = Vec3::sAxisY(), Z = Vec3::sAxisZ();
    const Vec3 rake(0, .906308f, -.422618f);
    std::vector<Beam> beams;
    auto add = [&](Part a, Part b, Section s, Vec3 point, Vec3 axis) {
        beams.emplace_back(a, b, s, point, axis);
    };
    for (float side : {-.09f, .09f}) {
        add(Frame, Head, rail, {side, .73f, .982f}, Z);
        add(Frame, Pivot, rail, {side, .57f, .581f}, Y);
        add(Frame, Tail, bolt, {side, .757f, .454f}, X);
        add(Frame, Motor, bolt, {side, .6f, .811f}, X);
        add(Pivot, Motor, bolt, {side, .44f, .614f}, X);
        add(Yoke, Fork, tube, {side, .65f, 1.185f}, rake);
        add(Lower, Front, weld, {side, .358f, 1.33f}, X);
        add(Arm, Rear, weld, {side, .325f, .081f}, X);
    }
    for (float side : {-.034f, .034f})
        add(Frame, Eye, weld, {side, .672f, .506f}, X);
    add(Frame, Tank, trim, {0, .782f, .841f}, Y);
    add(Yoke, Bars, bolt, {0, .99f, .98f}, X);
    return beams;
}
inline float safe_step(float omega2, float loss) {
    // Rayleigh bound and conservative explicit dashpot limit.
    return std::min(.96f / std::sqrt(omega2), 1.25f / (loss * omega2));
}
} // namespace structure01
namespace structure01 {
constexpr ObjectLayer member = 1, facade_layer = 2, rim = 3;
class Assembly {
    // Separate the rigid bottoming stop from the envelope used for
    // self contact. Both shapes use the same axle mass and pose.
    struct WheelFilter final : SimShapeFilter {
        enum Surface : uint64 { Metal = 1, Casing = 2 };
        static bool accepts(const Body &a, const Shape *shape, const Body &b) {
            if (a.IsStatic())
                return true;
            if (shape->GetUserData() == Metal)
                return b.GetObjectLayer() == facade_layer;
            if (shape->GetUserData() == Casing)
                return b.GetObjectLayer() != facade_layer;
            return true;
        }
        bool ShouldCollide(const Body &a, const Shape *x, const SubShapeID &, const Body &b, const Shape *y,
                           const SubShapeID &) const override {
            return accepts(a, x, b) && accepts(b, y, a);
        }
    } wheel_filter;
    static RefConst<Shape> wheel_shape(const Station &p) {
        StaticCompoundShapeSettings hull;
        for (auto tag : {WheelFilter::Metal, WheelFilter::Casing}) {
            auto *cylinder =
                new CylinderShape(p.box.GetX(), tag == WheelFilter::Metal ? .2159f : p.box.GetY(), .02f);
            cylinder->SetUserData(tag);
            hull.AddShape(Vec3::sZero(), Quat::sRotation(Vec3::sAxisZ(), JPH_PI / 2), cylinder);
        }
        auto result = hull.Create();
        if (result.HasError())
            throw std::runtime_error("Invalid wheel compound");
        return result.Get();
    }
    PhysicsSystem &sys;
    BodyInterface &bi;
    VehicleConstraint &vehicle;
    BodyID id[N];
    Ports ports;
    bool history;
    float resolution;
    ContactWork contacts[N];
    State start[N], drift[N];
    double initial_y[N], rot_speed[3];
    float speed(int i) const {
        return i == 2 ? static_cast<MotorcycleController *>(vehicle.GetController())
                            ->GetEngine()
                            .GetAngularVelocity()
                      : vehicle.GetWheel(i)->GetAngularVelocity();
    }
    static constexpr Part shaft[3] = {Front, Rear, Motor};
    float inertia(int i) const {
        return i == 2 ? br::road_crank_inertia : static_cast<const WheelSettingsWV *>(wheels[i])->mInertia;
    }
    int component[N]{};
    std::vector<std::pair<int, int>> pending;
    // Do not turn pre-existing overlap of coarse design envelopes into
    // penetration correction. Once clear, normal self contact stays enabled.
    void restore_pairs() {
        std::erase_if(pending, [&](auto pair) {
            auto [i, j] = pair;
            AnyHitCollisionCollector<CollideShapeCollector> hits;
            auto p = bi.GetPosition(id[i]);
            bi.GetTransformedShape(id[j]).CollideShape(bi.GetShape(id[i]), Vec3::sReplicate(1),
                                                       bi.GetCenterOfMassTransform(id[i]),
                                                       CollideShapeSettings(), p, hits);
            if (hits.HadHit())
                return false;
            filter->EnableCollision(i, j);
            bi.InvalidateContactCache(id[i]);
            return true;
        });
    }
    void rebuild() {
        read();
        State previous[N];
        std::copy_n(state, N, previous);
        Vec3 old_rotors[3] = {rotor(0), rotor(1), rotor(2)};
        pending.clear();
        for (int i = 0; i < N; i++)
            component[i] = i;
        auto join = [&](Part a, Part b) {
            int old = component[b], next = component[a];
            for (auto &c : component)
                if (c == old)
                    c = next;
        };
        join(Frame, Torso);
        join(Head, Yoke);
        join(Fork, Lower);
        join(Pivot, Arm);
        join(Eye, Arm);
        for (auto &b : beams)
            if (!b.broken)
                join(b.a, b.b);
        islands = 0;
        for (int i = 0; i < N; i++) {
            if (i == component[i])
                islands++;
            for (int j = 0; j < i; j++)
                if (component[i] != component[j] && !filter->IsCollisionEnabled(i, j))
                    pending.emplace_back(i, j);
            bi.InvalidateContactCache(id[i]);
        }
        vehicle.ResetWarmStart();
        for (int i = 0; i < 2; i++) {
            Part p = i ? Rear : Front;
            if (!ports.axle[i] || component[p] == component[i ? Arm : Lower])
                continue;
            // Collapse the scalar rotor into the free rigid wheel. The inertia
            // about the axle already includes its locked polar inertia.
            auto spin = rotor(i);
            auto v = bi.GetLinearVelocity(id[p]);
            auto w = bi.GetAngularVelocity(id[p]);
            bi.AddAngularImpulse(id[p], spin);
            auto dw = bi.GetAngularVelocity(id[p]) - w;
            auto q = bi.GetRotation(id[p]);
            release_error =
                std::max(release_error, (q * (parts[p].inertia * (q.Conjugated() * dw)) - spin).Length());
            release_error =
                std::max(release_error, (bi.GetLinearVelocity(id[p]) - v).Length() * parts[p].mass);
            log.handoff += .5 * spin.Dot(dw) - .5 * inertia(i) * speed(i) * speed(i);
            vehicle.GetWheel(i)->SetAngularVelocity(0);
            ports.axle[i] = nullptr;
            bi.SetObjectLayer(id[p], member);
        }
        // Whole-system jumps across mutation alone, with orbital angular
        // momentum relative to the same (pre-release) frame position.
        read();
        for (int i = 0; i < 2; i++)
            if (!rolling(i))
                drift[shaft[i]] = state[shaft[i]];
        RVec3 dp = RVec3::sZero(), dh = RVec3::sZero();
        for (int i = 0; i < N; i++) {
            auto &x = state[i];
            auto &old = previous[i];
            RVec3 delta = RVec3(x.v - old.v) * parts[i].mass;
            dp += delta;
            dh += (x.p - previous[Frame].p).Cross(delta) +
                  RVec3(x.q * (parts[i].inertia * (x.q.Conjugated() * (x.w - old.w))));
        }
        for (int i = 0; i < 3; i++)
            dh += RVec3(rotor(i) - old_rotors[i]);
        log.linear_jump = std::max(log.linear_jump, dp.Length());
        log.angular_jump = std::max(log.angular_jump, dh.Length());
        // The shock alone cannot locate a powered swingarm pivot.
        bool carrier = false, mount = false, bridge = false;
        for (auto &b : beams)
            if (!b.broken) {
                carrier |= b.a == Frame && b.b == Pivot;
                mount |= b.a == Frame && b.b == Motor;
                bridge |= b.a == Pivot && b.b == Motor;
            }
        pivot_path = carrier || (bridge && mount);
        chain_path = pivot_path && (mount || bridge);
        ports.support = pivot_path && connected(Front) && connected(Rear) && connected(Bars);
        if (!ports.support) {
            hip->SetMotorState(EMotorState::Off);
            hip->ResetWarmStart();
        }
        if (!connected(Bars) || !connected(Head) || !connected(Fork) || !connected(Front)) {
            steering->SetMotorState(EMotorState::Off);
            steering->ResetWarmStart();
        }
    }
    Vec3 spin_before[3];
    Vec3 rotor(int i) const {
        auto a = i == 0 ? Front : (i == 1 ? Rear : Motor);
        float speed = i == 2 ? static_cast<MotorcycleController *>(vehicle.GetController())
                                   ->GetEngine()
                                   .GetAngularVelocity()
                             : vehicle.GetWheel(i)->GetAngularVelocity();
        float inertia =
            i == 2 ? br::road_crank_inertia : static_cast<const WheelSettingsWV *>(wheels[i])->mInertia;
        return (inertia * speed) * (bi.GetRotation(id[a]) * Vec3::sAxisX());
    }
    WheelSettings *wheels[2];
    Ref<HingeConstraint> hip, steering, pivot;
    Ref<SliderConstraint> slider;
    Ref<DistanceConstraint> spring[2];
    br::zontes_candidate::ChassisSetup setup;
    br::response::Damper damping[2];
    static constexpr float leverage = .345f;
    static constexpr float ratio[2] = {1.f, leverage};

    Ref<GroupFilterTable> filter = new GroupFilterTable(N);
    std::vector<Beam> beams = assembly();
    // Centreline fitted to the F35 group and both grip meshes in
    // Reconstruction 02. Preserve the chosen mass datum of the station.
    static RefConst<Shape> handlebar() {
        StaticCompoundShapeSettings tubes;
        auto segment = [&](Vec3 a, Vec3 b, float radius) {
            auto axis = b - a;
            tubes.AddShape(.5f * (a + b) - parts[Bars].p, Quat::sFromTo(Vec3::sAxisY(), axis.Normalized()),
                           new CapsuleShape(.5f * axis.Length(), radius));
        };
        segment({-.1f, .994f, .977f}, {.1f, .994f, .977f}, .015f);
        for (float side : {-1.f, 1.f}) {
            segment({side * .06f, .94f, 1.05f}, {side * .06f, .994f, .977f}, .017f);
            segment({side * .10f, .994f, .977f}, {side * .24f, 1.036f, .9f}, .013f);
            segment({side * .24f, 1.036f, .9f}, {side * .395f, 1.037f, .88f}, .021f);
        }
        auto result = tubes.Create();
        if (result.HasError())
            throw std::runtime_error("Invalid handlebar compound");
        return new OffsetCenterOfMassShape(result.Get(), -result.Get()->GetCenterOfMass());
    }
    void exclude() {
        // Neighbours share section volume. Also suppress overlapping design
        // envelopes. Separated islands will regain collision.
        for (int i = 0; i < N; i++)
            for (int j = 0; j < i; j++) {
                auto overlap = (parts[i].box + parts[j].box - (parts[i].p - parts[j].p).Abs()).ReduceMin();
                bool adjacent = std::any_of(beams.begin(), beams.end(), [&](auto &b) {
                    return (b.a == i && b.b == j) || (b.b == i && b.a == j);
                });
                if ((i == Lower && j == Fork) || (i == Arm && j == Pivot) || adjacent || overlap > -.04f ||
                    (i == Torso && (j == Tank || j == Tail || j == Frame)))
                    filter->DisableCollision(i, j);
            }
    }

  public:
    State state[N];
    struct Audit {
        double seconds{}, linear{}, angular{}, rotors{}, gravity{}, elastic{}, initial{}, plastic{},
            fracture{}, loss{}, rigid{}, road{}, suspension{}, damper{}, steering{}, hip{}, balance{}, feet{},
            aero{}, engine{}, clutch{}, brake{}, rolling{}, drive{}, positive{}, peak{}, residual{},
            linear_jump{}, angular_jump{}, handoff{}, wall{}, wall_loss{}, wall_store{}, wall_peak{},
            peak_load{}, peak_yield{}, projection{}, transport{}, hinge_loss{}, constraint_work{},
            solver_work{};
    } log;
    int island(int i) const { return component[i]; }
    void sample() {
        log.linear = log.angular = log.rotors = log.gravity = 0;
        for (int i = 0; i < N; i++) {
            const auto &x = state[i];
            Vec3 w = x.q.Conjugated() * x.w;
            log.linear += .5 * parts[i].mass * x.v.LengthSq();
            log.angular += .5 * w.Dot(parts[i].inertia * w);
            log.gravity += 9.81 * parts[i].mass * (x.p.GetY() - initial_y[i]);
        }
        for (int i = 0; i < 3; i++) {
            auto &x = state[shaft[i]];
            log.rotors += inertia(i) * speed(i) * (.5 * speed(i) + x.w.Dot(x.q * Vec3::sAxisX()));
        }
        double net = log.engine + log.drive + log.clutch + log.rolling + log.brake + log.steering + log.hip +
                     log.aero + log.feet + log.balance + log.rigid + log.road + log.suspension + log.wall;
        log.residual = log.linear + log.angular + log.rotors + log.gravity + log.elastic - log.initial - net +
                       log.loss + log.plastic + log.fracture;
        if (log.seconds > 0)
            log.peak = std::max(log.peak, std::abs(log.residual));
    }
    // Signed external power integrated across the constraint update.
    Vec3 foot_force = Vec3::sZero(), foot_torque = Vec3::sZero(), drag = Vec3::sZero();
    void foot(Vec3 force, RVec3Arg at) {
        foot_force += force;
        foot_torque += Vec3(at - state[Frame].p).Cross(force);
    }
    void supplied(double &meter, double work) {
        meter += work;
        log.positive += std::max(0., work);
    }
    void account(float h) {
        auto mean_w = [&](Part a) { return .5f * (state[a].w + start[a].w); };
        auto mean_v = [&](Part a, RVec3Arg p) { return .5f * (state[a].velocity(p) + start[a].velocity(p)); };
        auto hinge = [&](Part a, Part b, Vec3 axis, float impulse) {
            return impulse * (mean_w(b) - mean_w(a)).Dot(start[a].q * axis);
        };
        for (int i = 0; i < N; i++) {
            auto &o = start[i], &x = state[i];
            log.solver_work += .5 * parts[i].mass * (x.v.LengthSq() - o.v.LengthSq());
            Vec3 w0 = o.q.Conjugated() * o.w, w1 = x.q.Conjugated() * x.w;
            log.solver_work += .5 * (w1.Dot(parts[i].inertia * w1) - w0.Dot(parts[i].inertia * w0));
        }
        auto point_work = [&](HingeConstraint &joint, Part i, Part j) {
            auto p = start[i].p + RVec3(start[i].q * joint.GetConstraintToBody1Matrix().GetTranslation());
            return joint.GetTotalLambdaPosition().Dot(mean_v(j, p) - mean_v(i, p));
        };
        log.constraint_work += point_work(*hip, Frame, Torso) + point_work(*steering, Head, Yoke) +
                               point_work(*pivot, Pivot, Arm);
        log.hinge_loss +=
            hinge(Frame, Torso, Vec3::sAxisZ(), hip->GetTotalLambdaRotationLimits()) +
            hinge(Head, Yoke, Vec3(0, .906308f, -.422618f), steering->GetTotalLambdaRotationLimits()) +
            hinge(Pivot, Arm, Vec3::sAxisX(), pivot->GetTotalLambdaRotationLimits());
        supplied(log.hip, hinge(Frame, Torso, Vec3::sAxisZ(), hip->GetTotalLambdaMotor()));
        supplied(log.steering,
                 hinge(Head, Yoke, Vec3(0, .906308f, -.422618f), steering->GetTotalLambdaMotor()));
        supplied(log.balance, h * ports.balance.Dot(mean_w(Frame)));
        Vec3 v = .5f * (state[Frame].v + start[Frame].v);
        supplied(log.feet, h * (v.Dot(foot_force) + mean_w(Frame).Dot(foot_torque)));
        log.aero += h * v.Dot(drag);
        for (auto &c : contacts)
            log.rigid += c.rigid;
        const auto crank =
            br::road_crank_motion(*static_cast<MotorcycleController *>(vehicle.GetController()));
        double clutch = crank.clutch_nm * h;
        double rear_speed = .5 * (rot_speed[1] + speed(1));
        double engine_speed = .5 * (rot_speed[2] + speed(2));
        log.drive += clutch * crank.ratio * rear_speed;
        log.clutch -= clutch * engine_speed;
        for (int i = 0; i < 2; i++) {
            Part a = i ? Eye : Fork, b = i ? Arm : Lower;
            auto p =
                start[a].p + RVec3(start[a].q * spring[i]->GetConstraintToBody1Matrix().GetTranslation());
            auto q =
                start[b].p + RVec3(start[b].q * spring[i]->GetConstraintToBody2Matrix().GetTranslation());
            auto rate = (mean_v(b, q) - mean_v(a, p)).Dot(Vec3(q - p).NormalizedOr(Vec3::sAxisY()));
            log.suspension += rate * spring[i]->GetTotalLambdaPosition();
            log.damper += h * rate * rate * spring[i]->GetLimitsSpringSettings().mDamping;
            auto *wheel = vehicle.GetWheel(i);
            if (!rolling(i))
                continue;
            double spin = .5 * (rot_speed[i] + speed(i));
            double road_j = 0;
            if (wheel->HasContact()) {
                road_j = -wheel->GetSettings()->mRadius * wheel->GetLongitudinalLambda();
                Vec3 impulse = wheel->GetSuspensionLambda() * wheel->GetContactNormal() +
                               wheel->GetLongitudinalLambda() * wheel->GetContactLongitudinal() +
                               wheel->GetLateralLambda() * wheel->GetContactLateral();
                log.road += impulse.Dot(mean_v(shaft[i], wheel->GetContactPosition())) + spin * road_j;
            }
            if (braking[i])
                log.brake += spin * (inertia(i) * (speed(i) - rot_speed[i]) - road_j - rolling_j[i] -
                                     (i ? clutch * crank.ratio : 0.));
            log.rolling += spin * rolling_j[i];
        }
    }
    bool braking[2]{};
    double rolling_j[2]{};
    void power(float h, double torque, const std::array<double, 2> &rolling, double front, double rear,
               double aero) {
        supplied(log.engine, h * torque * .5 * (rot_speed[2] + speed(2)));
        for (int i = 0; i < 2; i++) {
            braking[i] = (i ? rear : front) > 0;
            rolling_j[i] = h * rolling[i];
        }
        drag = -float(aero) * start[Frame].v.NormalizedOr(Vec3::sZero());
    }
    int steps{}, cuts{}, islands = 1;
    float plastic{}, release_error{};
    bool connected(int p) const { return component[p] == component[Frame]; }
    bool chain_path = true, pivot_path = true;
    bool drive() const { return chain_path && connected(Motor) && connected(Rear); }
    bool rolling(int i) const { return ports.axle[i]; }
    const auto &links() const { return beams; }
    float max_gap{}, max_angle{};
    explicit Assembly(PhysicsSystem &sys_, VehicleConstraint &v, WheelSettings *f, WheelSettings *r,
                      br::zontes_candidate::ChassisSetup setup_, int mode)
        : sys(sys_), bi(sys.GetBodyInterface()), vehicle(v), history(mode % 2 == 0),
          resolution(mode >= 5   ? .25f
                     : mode >= 3 ? .5f
                                 : 1.f),
          wheels{f, r}, setup(setup_) {
        id[Frame] = v.GetVehicleBody()->GetID();
        exclude();
        bi.SetCollisionGroup(id[Frame], CollisionGroup(filter, 1, Frame));
        auto base = bi.GetPosition(id[Frame]);
        auto rot = bi.GetRotation(id[Frame]);
        for (int i = 1; i < N; i++) {
            const auto &p = parts[i];
            bool wheel = i == Front || i == Rear;
            RefConst<Shape> shape;
            if (wheel)
                shape = wheel_shape(p);
            else if (i == Bars)
                shape = handlebar();
            else
                shape = new BoxShape(p.box, .01f);
            BodyCreationSettings s(shape, base + RVec3(rot * (p.p - origin)), rot, EMotionType::Dynamic,
                                   wheel ? rim : member);
            s.mCollisionGroup = CollisionGroup(filter, 1, i);
            s.mOverrideMassProperties = EOverrideMassProperties::MassAndInertiaProvided;
            s.mMassPropertiesOverride.mMass = p.mass;
            s.mMassPropertiesOverride.mInertia = Mat44::sScale(p.inertia);
            s.mAllowSleeping = false;
            s.mMotionQuality = EMotionQuality::LinearCast;
            // Jolt defaults to 47 rad/s. A rolling front wheel already exceeds
            // that at 14 m/s. Do not truncate spin when a bearing separates.
            s.mMaxAngularVelocity = 500.f;
            s.mApplyGyroscopicForce = true;
            s.mLinearDamping = s.mAngularDamping = 0;
            s.mLinearVelocity = bi.GetLinearVelocity(id[Frame]);
            id[i] = bi.CreateAndAddBody(s, EActivation::Activate);
            if (id[i].IsInvalid())
                throw std::runtime_error("Structural body allocation failed");
        }
        for (int i = 0; i < 2; i++) {
            BodyLockWrite lock(sys.GetBodyLockInterface(), id[i ? Rear : Front]);
            ports.axle[i] = &lock.GetBody();
        }
        sys.SetSimShapeFilter(&wheel_filter);
        vehicle.SetUserData(reinterpret_cast<uint64>(&ports));
        HingeConstraintSettings h;
        h.mPoint1 = h.mPoint2 = base + RVec3(rot * Vec3(0, .044f, -.155f));
        h.mHingeAxis1 = h.mHingeAxis2 = rot * Vec3::sAxisZ();
        h.mNormalAxis1 = h.mNormalAxis2 = rot * Vec3::sAxisX();
        h.mLimitsMin = -.36f;
        h.mLimitsMax = .36f;
        h.mMotorSettings = MotorSettings(5.f, .85f);
        h.mMotorSettings.SetTorqueLimit(180.f);
        hip = static_cast<HingeConstraint *>(bi.CreateConstraint(&h, id[Frame], id[Torso]));
        hip->SetMotorState(EMotorState::Position);
        sys.AddConstraint(hip);
        auto point = [&](Vec3 p) { return base + RVec3(rot * (p - origin)); };
        const Vec3 rake(0, .906308f, -.422618f);
        h.mPoint1 = h.mPoint2 = point({0, .733f, 1.136f});
        h.mHingeAxis1 = h.mHingeAxis2 = rot * rake;
        h.mLimitsMin = -.611f;
        h.mLimitsMax = .611f;
        h.mMotorSettings = MotorSettings(18.f, .95f);
        h.mMotorSettings.SetTorqueLimit(64.f);
        steering = static_cast<HingeConstraint *>(bi.CreateConstraint(&h, id[Head], id[Yoke]));
        steering->SetMotorState(EMotorState::Position);
        sys.AddConstraint(steering);
        h.mPoint1 = h.mPoint2 = point(parts[Pivot].p);
        h.mHingeAxis1 = h.mHingeAxis2 = rot * Vec3::sAxisX();
        h.mNormalAxis1 = h.mNormalAxis2 = rot * Vec3::sAxisY();
        h.mLimitsMin = -.061f;
        h.mLimitsMax = .131f;
        pivot = static_cast<HingeConstraint *>(bi.CreateConstraint(&h, id[Pivot], id[Arm]));
        sys.AddConstraint(pivot);
        SliderConstraintSettings slide;
        slide.SetSliderAxis(rot * rake);
        slide.mPoint1 = slide.mPoint2 = point(parts[Fork].p);
        slide.mLimitsMin = -.04f;
        slide.mLimitsMax = .08f;
        slider = static_cast<SliderConstraint *>(bi.CreateConstraint(&slide, id[Fork], id[Lower]));
        sys.AddConstraint(slider);
        for (int i = 0; i < 2; i++) {
            const auto &rate = i ? setup.rear : setup.front;
            DistanceConstraintSettings d;
            d.mPoint1 = point(i ? Vec3(0, .664f, .49f) : parts[Fork].p);
            d.mPoint2 = point(i ? Vec3(0, .371f, .368f) : parts[Fork].p - .27f * rake);
            float length =
                float((d.mPoint1 - d.mPoint2).Length()) + ratio[i] * float(rate.max_m - .4 + rate.preload_m);
            d.mMinDistance = d.mMaxDistance = length;
            spring[i] = static_cast<DistanceConstraint *>(
                bi.CreateConstraint(&d, id[i ? Eye : Fork], id[i ? Arm : Lower]));
            sys.AddConstraint(spring[i]);
            // Vehicle spring now models only the radial tyre constraint.
            wheels[i]->mSuspensionMinLength = .02f;
            wheels[i]->mSuspensionMaxLength = .04f;
            wheels[i]->mSuspensionPreloadLength = 0;
        }
        read();
        for (int i = 0; i < N; i++) {
            drift[i] = state[i];
            initial_y[i] = state[i].p.GetY();
            bi.SetUserData(id[i], reinterpret_cast<uint64>(&contacts[i]));
        }
        sample();
        log.initial = log.linear + log.angular + log.rotors;
        log.residual = 0;
    }
    ~Assembly() {
        bi.SetUserData(id[Frame], 0);
        sys.SetSimShapeFilter(nullptr);
        vehicle.SetUserData(0);
        sys.RemoveConstraint(hip);
        sys.RemoveConstraint(steering);
        sys.RemoveConstraint(slider);
        sys.RemoveConstraint(pivot);
        for (auto &d : spring)
            sys.RemoveConstraint(d);
        for (int i = 1; i < N; i++) {
            bi.RemoveBody(id[i]);
            bi.DestroyBody(id[i]);
        }
    }
    void read() {
        for (int i = 0; i < N; i++) {
            auto &x = state[i];
            bi.GetPositionAndRotation(id[i], x.p, x.q);
            bi.GetLinearAndAngularVelocity(id[i], x.v, x.w);
            if (!std::isfinite(x.v.LengthSq() + x.w.LengthSq() + x.q.LengthSq() + x.p.LengthSq()))
                throw std::runtime_error("Structural divergence");
        }
    }
    float limit() const {
        float k[N]{}, c[N]{}, speed = 0, event = 1;
        float utilization = 0;

        for (auto &b : beams) {
            if (b.broken)
                continue;
            auto point = (state[b.a].p + RVec3(state[b.a].q * (b.anchor - parts[b.a].p)) + state[b.b].p +
                          RVec3(state[b.b].q * (b.anchor - parts[b.b].p))) *
                         .5;
            // Bound advance in the section's normalized strain metric.
            // Predict the remaining elastic / rupture arc from the local rate.
            float scale = b.s.yield_m / b.s.yield_rad;
            float rate = std::sqrt((state[b.a].velocity(point) - state[b.b].velocity(point)).LengthSq() +
                                   scale * scale * (state[b.a].w - state[b.b].w).LengthSq());
            utilization = std::max(utilization, b.last_ratio);
            float yield_left = (1 - b.last_ratio) * b.s.yield_m;
            float remaining = b.s.rupture_m - b.travel;
            float arc = std::min(std::max(.00025f, yield_left), std::max(.00005f, remaining));
            event = std::min(event, arc / std::max(.001f, rate));
            for (auto i : {b.a, b.b}) {
                float w = b.bound(i, float((point - state[i].p).Length()));
                k[i] += w;
                c[i] += w * b.s.loss;
            }
        }
        for (int i = 0; i < N; i++) {
            // Axial spin never sweeps a cylinder through new space.
            auto w = state[i].w;
            if (i == Front || i == Rear) {
                auto axis = state[i].q * Vec3::sAxisX();
                w -= axis.Dot(w) * axis;
            }
            speed = std::max(speed, state[i].v.Length() + w.Length() * parts[i].box.Length());
        }
        // Casing tangent at the metal rim and 20 mm road stop.
        // Include explicit casing loss in the dashpot bound.
        for (unsigned i = 0; i < 2; i++) {
            Part a = i ? Rear : Front;
            float inv = 1 / parts[a].mass + .1f / parts[a].inertia.ReduceMin();
            float rate = (i ? 178000 : 154000) * (.30f + .70f * pressure[i] / 250);
            k[a] += inv * (rate + 4.4e6f * 1.4f * parts[a].box.GetX() +
                           (vehicle.GetWheel(i)->HasContact() ? rate + 88000 : 0));
            c[a] += inv * (i ? 2500 : 2200);
        }
        float w = std::max(1.f, *std::max_element(k, k + N));
        // During loading or separation allow at most half the margin
        // per endpoint, since two bodies can approach each other. Use the
        // actual Jolt contact margin. Rigid debris retains linear CCD.
        bool impact = log.wall_store > 0 || utilization > .5f || (cuts && cuts < int(beams.size()));
        float sweep = impact ? .5f * sys.GetPhysicsSettings().mPenetrationSlop : .012f;
        return resolution * std::min(std::min(event, sweep / std::max(1.f, speed)),
                                     safe_step(w, std::max(1.f, *std::max_element(c, c + N)) / w));
    }
    std::vector<Wrench> opening = std::vector<Wrench>(beams.size());
    void kick(float h, bool commit = false) {
        int before = cuts;
        log.elastic = log.plastic = log.fracture = 0;
        Vec3 force[N], moment[N];
        for (int i = 0; i < N; i++)
            force[i] = moment[i] = Vec3::sZero();
        for (auto &b : beams) {
            if (b.broken) {
                log.plastic += b.plastic_work;
                log.fracture += b.rupture_energy;
                continue;
            }
            const auto &a = state[b.a];
            const auto &y = state[b.b];
            auto [f, t, x] = b.evaluate(a, y, commit && history);
            if (b.travel > 0 && b.yield_time < 0)
                b.yield_time = log.seconds + 2 * h * b.yield_fraction;
            if (b.broken)
                b.break_time = log.seconds + 2 * h * b.fraction;
            if (commit) {
                // Correction to energy from motion outside the integrated
                // velocity, e.g. Jolt's penetration and joint projection.
                auto error = [&](int i, const State &y) {
                    auto &o = start[i];
                    auto dq = (y.q * o.q.Conjugated()).EnsureWPositive();
                    Vec3 w = 2 * dq.GetXYZ() - 2 * h * y.w;
                    return Vec3(y.p - o.p) - 2 * h * y.v + w.Cross(Vec3(x - y.p));
                };
                auto rot = [&](int i, const State &y) {
                    return 2 * (y.q * start[i].q.Conjugated()).EnsureWPositive().GetXYZ() - 2 * h * y.w;
                };
                log.projection += f.Dot(error(b.b, y) - error(b.a, a)) + t.Dot(rot(b.b, y) - rot(b.a, a));
            }
            log.peak_yield = std::max<double>(log.peak_yield, b.utilization);
            log.peak_load = std::max<double>(log.peak_load, f.Length());
            log.elastic += b.elastic;
            log.plastic += b.plastic_work;
            log.fracture += b.rupture_energy;
            if (commit) {
                // Power at physical drift rates. The half-kick state includes
                // already balanced constraint loads at static equilibrium.
                auto q = a.q.SLERP(y.q, .5f).Conjugated();
                Vec3 dv = q * (y.velocity(x) - a.velocity(x)), dw = q * (y.w - a.w);
                log.loss += 4 * h * b.s.loss * b.energy(dv, dw) * (b.broken ? b.fraction : 1);
            }
            plastic = std::max(plastic, b.travel);
            if (b.broken) {
                ++cuts;
                // Trapezoidal prefix only. Undo the unused portion of the
                // opening half impulse, terminate traction at the event.
                auto [f0, t0, x0] = opening[&b - beams.data()];
                Vec3 j = (b.fraction - 1) * f0 + b.fraction * f;
                Vec3 m = (b.fraction - 1) * t0 + b.fraction * t;
                force[b.a] += j;
                force[b.b] -= j;
                moment[b.a] += m + Vec3(x - a.p).Cross(j);
                moment[b.b] -= m + Vec3(x - y.p).Cross(j);
                continue;
            }
            if (!commit)
                opening[&b - beams.data()] = {f, t, x};
            force[b.a] += f;
            force[b.b] -= f;
            moment[b.a] += t + Vec3(x - a.p).Cross(f);
            moment[b.b] -= t + Vec3(x - y.p).Cross(f);
            max_gap = std::max(
                max_gap,
                Vec3(y.p - a.p + y.q * (b.anchor - parts[b.b].p) - a.q * (b.anchor - parts[b.a].p)).Length());
            max_angle = std::max(max_angle, (y.q * a.q.Conjugated()).GetXYZ().Length() * 2);
        }

        for (int i = 0; i < N; i++) {
            bi.AddImpulse(id[i], force[i] * h);
            bi.AddAngularImpulse(id[i], moment[i] * h);
        }
        if (cuts != before)
            rebuild();
    }
    float damper(int i) const { return spring[i]->GetLimitsSpringSettings().mDamping * ratio[i] * ratio[i]; }
    float phase(int i) const { return vehicle.GetWheel(i)->GetRotationAngle(); }
    float steer() const { return steering->GetCurrentAngle(); }
    float travel(int i) const {
        return .4f - (i ? .571f * pivot->GetCurrentAngle() : slider->GetCurrentPosition());
    }
    BodyID facade;
    float pressure[2] = {250, 250};
    // The inflated tread and metal rim have different radii. Use the same
    // unilateral radial law as Physics 03 up to rim bottoming. The rigid
    // core handles further penetration. Vertical facade mesh only.
    void casing(float h) {
        log.wall_store = 0;
        if (facade.IsInvalid())
            return;
        auto mesh = bi.GetTransformedShape(facade);
        for (int i = 0; i < 2; ++i) {
            auto p = shaft[i];
            auto &x = state[p];
            float width = parts[p].box.GetX();
            float radius = .2159f + 1.4f * width;
            CylinderShape cylinder(width, radius, width);
            cylinder.SetEmbedded();
            auto q = x.q * Quat::sRotation(Vec3::sAxisZ(), JPH_PI / 2);
            ClosestHitCollisionCollector<CollideShapeCollector> hits;
            mesh.CollideShape(&cylinder, Vec3::sOne(), RMat44::sRotationTranslation(q, x.p),
                              CollideShapeSettings(), x.p, hits);
            if (!hits.HadHit())
                continue;
            auto &hit = hits.mHit;
            float d = std::clamp(hit.mPenetrationDepth, 0.f, radius - .2159f);
            auto n = -hit.mPenetrationAxis.NormalizedOr(Vec3::sAxisY());
            auto at = x.p + RVec3(hit.mContactPointOn2);
            float vn = x.velocity(at).Dot(n);
            float k = (i ? 178000 : 154000) * (.30f + .70f * pressure[i] / 250);
            float elastic = d * (k + 2.2e6f * d);
            float load = std::max(0.f, elastic - (i ? 2500 : 2200) * vn);
            log.wall_store += d * d * (.5 * k + 2.2e6 / 3 * d);
            log.wall_peak = std::max<double>(log.wall_peak, d);
            log.wall_loss += h * (elastic - load) * vn;
            log.wall += h * load * vn;
            bi.AddImpulse(id[p], h * load * n, at);
            // Isotropic Coulomb impulse at the casing, including the angular
            // velocity of the tread. Split axial torque onto the scalar rotor
            // here, outside the two rotor samples bracketing the Jolt solve.
            auto axis = x.q * Vec3::sAxisX();
            auto r = Vec3(at - x.p);
            auto velocity = x.velocity(at) + speed(i) * axis.Cross(r);
            auto tangent = velocity - velocity.Dot(n) * n;
            float slip = tangent.Length();
            if (slip > 1e-6f) {
                auto t = tangent / slip;
                auto arm = r.Cross(t);
                float lever = rolling(i) ? arm.Dot(axis) : 0.f;
                auto local = x.q.Conjugated() * (arm - lever * axis);
                float inverse =
                    1 / parts[p].mass + local.Dot(local / parts[p].inertia) + lever * lever / inertia(i);
                float j = std::min(std::sqrt(bi.GetFriction(id[p]) * bi.GetFriction(facade)) * h * load,
                                   slip / inverse);
                bi.AddImpulse(id[p], -j * t, at);
                bi.AddAngularImpulse(id[p], j * lever * axis);
                if (rolling(i))
                    vehicle.GetWheel(i)->SetAngularVelocity(speed(i) - j * lever / inertia(i));
                double work = j * (slip - .5 * j * inverse);
                log.wall_loss += work;
                log.wall -= work;
            }
        }
    }
    bool assists() const { return ports.support; }
    float grip_angle() const {
        auto relative = (state[Yoke].q.Conjugated() * state[Bars].q).EnsureWPositive();
        return relative.GetRotationAngle(Vec3(0, .906308f, -.422618f));
    }
    void begin(float h, float shift) {
        if (!pending.empty())
            restore_pairs();
        foot_force = foot_torque = ports.balance = Vec3::sZero();
        casing(h * .5f);
        for (int i = 0; i < 3; i++)
            rot_speed[i] = speed(i);
        for (int i = 0; i < 3; i++)
            spin_before[i] = rotor(i);
        hip->SetTargetAngle(-shift / .282f);
        const auto &base = state[Frame];
        for (int i = 0; i < 2; i++) {
            auto &w = *wheels[i];
            auto &hub = state[i ? Rear : Front];
            auto q = base.q.Conjugated() * hub.q;
            w.mWheelUp = q * Vec3::sAxisY();
            w.mWheelForward = q * Vec3::sAxisZ();
            w.mSuspensionDirection = base.q.Conjugated() * (-Vec3::sAxisY());
            const auto &rate = i ? setup.rear : setup.front;
            double stroke = (rate.max_m - travel(i)) / (rate.max_m - rate.min_m);
            double stop = std::clamp((stroke - .78) / .22, 0., 1.);
            auto damp = damping[i].update(rate.damping_ns_m, travel(i), true, h,
                                          br::response::road_weight(base.v.Dot(base.q * Vec3::sAxisZ())));
            auto l2 = ratio[i] * ratio[i];
            spring[i]->SetLimitsSpringSettings(
                SpringSettings(ESpringMode::StiffnessAndDamping,
                               float(rate.rate_n_m * (1 + .65 * stop * stop) / l2), float(damp / l2)));
            w.mSteeringAxis =
                i ? Vec3::sAxisY() : (base.q.Conjugated() * state[Head].q) * Vec3(0, .906308f, -.422618f);
            if (rolling(i))
                w.mPosition = base.q.Conjugated() * Vec3(hub.p - base.p) - .04f * w.mSuspensionDirection;
        }
        kick(h * .5f);
        read();
        for (int i = 0; i < N; i++) {
            start[i] = state[i];
            contacts[i] = {drift[i].v, drift[i].w, 0};
            start[i].v = drift[i].v;
            start[i].w = drift[i].w;
        }
    }
    void end(float h) {
        // The rider aims the grip line. A bent clamp changes the hinge
        // angle needed to achieve that direction even with unchanged inputs.
        steering->SetTargetAngle(ports.steer - grip_angle());
        // Scalar crank and wheel speeds carry angular momentum in addition to
        // rigid transport. Return their world-space changes to the housing.
        for (int i = 0; i < 3; i++)
            bi.AddAngularImpulse(id[i == 0 ? Front : (i == 1 ? Rear : Motor)], spin_before[i] - rotor(i));
        read();
        for (int i = 0; i < 3; i++) {
            int p = shaft[i];
            auto &o = start[p], &x = state[p];
            log.transport += .5 * (rotor(i) + spin_before[i]).Dot(x.w - o.w);
        }
        account(h);
        std::copy_n(state, N, drift);
        casing(h * .5f);
        kick(h * .5f, true);
        read();
        log.seconds += h;
        sample();
    }
};
} // namespace structure01

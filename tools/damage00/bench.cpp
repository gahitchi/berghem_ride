// SPDX-License-Identifier: GPL-3.0-only
// Cycle 00. Synthetic SI coupons, isolated from the game.
#include <Jolt/Jolt.h>
#include <Jolt/Core/JobSystemSingleThreaded.h>
#include <Jolt/Core/TempAllocator.h>
#include <Jolt/Physics/PhysicsSystem.h>
#include <Jolt/Physics/Body/BodyCreationSettings.h>
#include <Jolt/Physics/Collision/Shape/SphereShape.h>
#include <Jolt/Physics/Constraints/DistanceConstraint.h>
#include "jolt_runtime.hpp"
#include <Jolt/Physics/Constraints/HingeConstraint.h>
#include <Jolt/Physics/Collision/Shape/BoxShape.h>
#include <algorithm>
#include <chrono>
#include <cmath>
#include <ctime>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <numeric>
#include <stdexcept>
#include <string>
#include <vector>

using namespace JPH;
using V = DVec3;
const V O = V::sZero(), X = V::sAxisX(), Y = V::sAxisY();
constexpr double tick = 1. / 240, off = .1, inertia = .4 * 4 * .125 * .125;
struct Node {
    V p, v = O, old = O;
    double m, w;
    Node(V pos, double mass) : p(pos), m(mass), w(m ? 1 / m : 0) {}
};
struct Link {
    int a, b;
    double rest, k, yield, limit, initial;
    double travel = 0, lambda = 0;
    bool broken = false;
};
enum Method { Euler, Jolt, XPBD, Verlet };
struct Scheme {
    Method method;
    int sub, iterations;
};
const char *names[] = {"euler", "jolt", "xpbd", "verlet"};

struct Fixture {
    std::string name;
    std::vector<Node> n;
    std::vector<Link> links;
    int ticks = 48;
    bool port = false, self = false;
    double drag = 0;
    void link(int a, int b, double k, double yield = 1e20, double limit = 1e20) {
        double L = (n[b].p - n[a].p).Length();
        links.push_back({a, b, L, k, yield, limit, L});
    }
    // Complete four-node cross sections. Each bay has four longerons
    // and crossed side braces. Identical connectivity in all methods.
    void ring(double x, double y, double width, double depth, double mass, double k, double tilt = 0) {
        int base = int(n.size());
        for (int i = 0; i < 4; i++) {
            double dy = (i & 1 ? .5 : -.5) * depth;
            n.emplace_back(V(x + dy * std::sin(tilt), y + dy * std::cos(tilt), (i & 2 ? .5 : -.5) * width),
                           mass / 4);
            for (int j = 0; j < i; j++)
                if (mass)
                    link(base + j, base + i, k);
        }
    }
    void bay(int a, int b, double k, double yield = 1e20, double limit = 1e20) {
        for (int i = 0; i < 4; i++)
            for (int j = 0; j < 4; j++)
                if ((i ^ j) != 3)
                    link(a * 4 + i, b * 4 + j, k, yield, limit);
    }
    explicit Fixture(std::string test) : name(test) {
        if (name == "bend" || name == "twist" || name == "stiff") {
            double k = name == "stiff" ? 24e6 : 240000;
            ticks = 720;
            drag = 18;
            for (int i = 0; i <= 4; i++) {
                ring(.15 * i, 0, .1, .1, i ? 1.4 : 0, k);
                if (i)
                    bay(i - 1, i, k);
            }
        } else if (name == "snap") {
            n = {{V(-.2, 0, 0), 0}, {V(.2, 0, 0), 0}, {Y * .05, 1}};
            link(0, 2, 1e5);
            link(1, 2, 1e5);
            ticks = 600;
            drag = 40;
        } else if (name == "fold") {
            self = true;
            n = {{-X * .11, 1}, {X * .11, 1}, {Y * .32, 3}};
            n[0].v = X * 2;
            n[1].v = -X * 2;
            link(0, 2, 10000);
            link(1, 2, 10000);
        } else if (name == "frame" || name == "crush") {
            // swing pivot, rear hub, head, fork bridge, front hub, engine,
            // tail. Wheelbase is the only Zontes dimension used here.
            constexpr double k = 300000;
            ring(.49, .39, .21, .16, 16, k);
            ring(0, .30, .15, .09, 14, k);
            ring(1.11, .81, .14, .15, 9, k, 1.12);
            ring(1.23, .56, .14, .09, 6, k, 1.12);
            ring(1.355, .30, .14, .09, 12, k, 1.12);
            ring(.76, .38, .27, .25, 38, k);
            ring(.22, .78, .22, .11, 6, k);
            bay(0, 1, k);
            bay(0, 2, k, .009, .038);
            bay(2, 3, k, .006, .020);
            bay(3, 4, k, .006, .020);
            bay(0, 5, k);
            bay(5, 2, k, .009, .038);
            bay(6, 0, k);
            bay(6, 2, k);
            n[16].v = V(-1, .1, .35) * (name == "frame" ? 8 : 42);
            ticks = 96;
        } else if (name == "port") {
            port = true;
            n = {{Y * off, 4}, {V(.25, off, 0), 1}};
            n[1].v = -X * 2;
            link(0, 1, 20000);
        } else {
            n = {{O, 1}, {.25 * X, 1}};
            double speed = name == "extreme" ? 45 : name == "elastic" ? 1 : 3.2;
            n[1].v = X * speed;
            if (name == "elastic")
                link(0, 1, 20000);
            else
                link(0, 1, 20000, .01, name == "plastic" ? 1. : name == "weak" ? .009 : .018);
            if ((name == "repeat" || name == "weak"))
                ticks = 144;
        }
    }
    double load(double t) const {
        if (name == "snap")
            return 75 * t;
        return std::clamp(std::min(t, 1.5 - t) * 4., 0., 1.);
    }
    V force(int i, double f) const {
        if (name == "snap" && i == 2)
            return -f * Y;
        if (i < 16)
            return O;
        if (name == "twist")
            return V(0, (i & 2) ? -1 : 1, (i & 1) ? 1 : -1) * f;
        return -Y * f;
    }
};

// Only the two non-neighbour tips of the fold coupon may collide.
struct Layers final : BroadPhaseLayerInterface, ObjectVsBroadPhaseLayerFilter, ObjectLayerPairFilter {
    uint GetNumBroadPhaseLayers() const override { return 1; }
    BroadPhaseLayer GetBroadPhaseLayer(ObjectLayer) const override { return BroadPhaseLayer(0); }
#if defined(JPH_EXTERNAL_PROFILE) || defined(JPH_PROFILE_ENABLED)
    const char *GetBroadPhaseLayerName(BroadPhaseLayer) const override { return "coupon"; }
#endif
    bool ShouldCollide(ObjectLayer a, ObjectLayer b) const override { return a == 1 && b == 1; }
    bool ShouldCollide(ObjectLayer a, BroadPhaseLayer) const override { return a == 1; }
};

struct World {
    Layers layers;
    TempAllocatorImpl arena{8 * 1024 * 1024};
    JobSystemSingleThreaded jobs{cMaxPhysicsJobs};
    PhysicsSystem sys;
    std::vector<Body *> bodies;
    std::vector<Ref<DistanceConstraint>> joints;
    bool all;
    World(const Fixture &f, Scheme s) : all(s.method == Jolt) {
        sys.Init(128, 0, 512, 512, layers, layers, layers);
        sys.SetGravity(Vec3::sZero());
        auto cfg = sys.GetPhysicsSettings();
        cfg.mNumVelocitySteps = std::max(s.iterations, 1);
        cfg.mPenetrationSlop = .0001f;
        cfg.mSpeculativeContactDistance = .002f;
        sys.SetPhysicsSettings(cfg);
        auto &bi = sys.GetBodyInterface();
        for (size_t i = 0; i < (all ? f.n.size() : size_t(f.port)); i++) {
            auto &p = f.n[i];
            bool rigid = f.port && i == 0;
            BodyCreationSettings c(new SphereShape(rigid ? .125f : .04f), rigid ? O : p.p, Quat::sIdentity(),
                                   p.w ? EMotionType::Dynamic : EMotionType::Static, f.self && i < 2 ? 1 : 0);
            c.mLinearDamping = c.mAngularDamping = c.mFriction = c.mRestitution = 0;
            c.mAllowSleeping = false;
            c.mMaxLinearVelocity = 1000;
            c.mOverrideMassProperties = EOverrideMassProperties::CalculateInertia;
            c.mMassPropertiesOverride.mMass = float(p.m ? p.m : 1.);
            auto b = bi.CreateBody(c);
            if (!b)
                throw std::runtime_error("body capacity");
            bodies.push_back(b);
            bi.AddBody(b->GetID(), p.w ? EActivation::Activate : EActivation::DontActivate);
        }
        if (all)
            for (auto &l : f.links) {
                DistanceConstraintSettings c;
                c.mPoint1 = f.n[l.a].p;
                c.mPoint2 = f.n[l.b].p;
                c.mLimitsSpringSettings = SpringSettings(ESpringMode::StiffnessAndDamping, float(l.k), 0);
                auto j = static_cast<DistanceConstraint *>(c.Create(*bodies[l.a], *bodies[l.b]));
                joints.emplace_back(j);
                sys.AddConstraint(j);
            }
    }
    void advance(double h) {
        if (sys.Update(float(h), 1, &arena, &jobs) != EPhysicsUpdateError::None)
            throw std::runtime_error("Jolt step failed");
    }
    void readPort(Node &p) const {
        auto b = bodies[0];
        p.p = b->GetCenterOfMassPosition() + V(b->GetRotation() * Vec3(0, off, 0));
        p.v = V(b->GetPointVelocity(p.p));
    }
    void native(Fixture &f, double h) {
        for (size_t i = f.port; i < f.n.size(); i++)
            if (f.n[i].w)
                bodies[i]->SetLinearVelocity(Vec3(f.n[i].v));
        advance(h);
        for (size_t i = f.port; i < f.n.size(); i++) {
            f.n[i].p = bodies[i]->GetCenterOfMassPosition();
            f.n[i].v = V(bodies[i]->GetLinearVelocity());
        }
        if (f.port)
            readPort(f.n[0]);
    }
    ~World() {
        for (auto &j : joints)
            if (j)
                sys.RemoveConstraint(j);
        auto &bi = sys.GetBodyInterface();
        for (auto b : bodies) {
            auto id = b->GetID();
            bi.RemoveBody(id);
            bi.DestroyBody(id);
        }
    }
};

// Spring force integration and constraint projection use the same material
// state. Commit plastic flow and cuts only once per accepted substep.
struct Test : Fixture {
    Scheme scheme;
    World world;
    double h, work = 0, plastic = 0, release = 0, firstBreak = -1, critical = -1, penetration = 0;
    int cuts = 0;
    Test(std::string test, Scheme s) : Fixture(test), scheme(s), world(*this, s), h(tick / s.sub) {}
    static double lengthOf(V d) {
        double r = d.Length();
        if (!(r > 1e-12))
            throw std::runtime_error("collapsed link");
        return r;
    }
    void kick(double dt) {
        for (const auto &l : links)
            if (!l.broken) {
                auto &a = n[l.a];
                auto &b = n[l.b];
                V d = b.p - a.p;
                V impulse = d * (dt * l.k * (1 - l.rest / lengthOf(d)));
                if (port) {
                    world.bodies[0]->AddImpulse(Vec3(impulse), a.p);
                    world.readPort(a);
                } else
                    a.v += impulse * a.w;
                b.v -= impulse * b.w;
            }
    }
    void drift() {
        for (size_t i = port; i < n.size(); i++)
            n[i].p += h * n[i].v;
        if (port) {
            world.advance(h);
            world.readPort(n[0]);
        }
    }
    // One spring to a real rigid body. For one linearized distance row,
    // XPBD expressed in impulse units has the same effective mass.
    void projectPort() {
        auto b = world.bodies[0];
        auto &a = n[0];
        auto &tip = n[1];
        auto &l = links[0];
        V d = tip.p - a.p;
        V axis = d / lengthOf(d);
        V arm = (a.p - b->GetCenterOfMassPosition()).Cross(axis);
        double w = a.w + tip.w + arm.Dot(V(b->GetInverseInertia().Multiply3x3(Vec3(arm))));
        double j = ((d.Length() - l.rest) / h + axis.Dot(tip.v - a.v)) / (w + 1 / (l.k * h * h));
        b->AddImpulse(Vec3(axis * j), a.p);
        tip.v -= axis * (j * tip.w);
        drift();
    }
    void project() {
        if (port)
            return projectPort();
        for (auto &p : n)
            p.old = p.p;
        drift();
        for (auto &l : links)
            l.lambda = 0;
        for (int it = 0; it < scheme.iterations; it++) {
            for (auto &l : links)
                if (!l.broken) {
                    auto &a = n[l.a];
                    auto &b = n[l.b];
                    V d = b.p - a.p;
                    double length = lengthOf(d), alpha = 1 / (l.k * h * h);
                    double dl = (l.rest - length - alpha * l.lambda) / (a.w + b.w + alpha);
                    l.lambda += dl;
                    V corr = d * (dl / length);
                    a.p -= a.w * corr;
                    b.p += b.w * corr;
                }
        }
        for (auto &p : n)
            p.v = (p.p - p.old) / h;
    }
    void contact() {
        // Known non-adjacent sphere pair. Frictionless, no restitution.
        auto &a = n[0];
        auto &b = n[1];
        V d = b.p - a.p;
        double gap = d.Length() - .08;
        if (gap < 0 && scheme.method != Jolt) {
            V axis = d / lengthOf(d);
            double q = 1 / (a.w + b.w);
            a.p += axis * (gap * q * a.w);
            b.p -= axis * (gap * q * b.w);
            double j = std::min(0., axis.Dot(b.v - a.v)) * q;
            a.v += axis * (a.w * j);
            b.v -= axis * (b.w * j);
        }
        penetration = std::max(penetration, .08 - (b.p - a.p).Length());
    }
    void updateMaterial(double t) {
        for (size_t i = 0; i < links.size(); i++) {
            auto &l = links[i];
            if (l.broken || l.yield > 1e10)
                continue;
            double e = (n[l.a].p - n[l.b].p).Length() - l.rest;
            double dp = std::abs(e) - l.yield;
            if (dp <= 0)
                continue;
            dp = std::min(dp, l.limit - l.travel);
            l.rest += std::copysign(dp, e);
            l.travel += dp;
            plastic += l.k * l.yield * dp;
            if (l.travel >= l.limit - 1e-12) {
                if (cuts++ == 0)
                    firstBreak = t;
                l.broken = true;
                release += .5 * l.k * l.yield * l.yield;
            }
            if (world.all) {
                auto &j = world.joints[i];
                if (l.broken) {
                    world.sys.RemoveConstraint(j);
                    j = nullptr;
                } else {
                    j->SetDistance(l.rest, l.rest);
                    j->ResetWarmStart();
                }
            }
        }
    }
    bool step(int stepIndex) {
        double t = (stepIndex + 1) * h;
        if ((name == "repeat" || name == "weak") && stepIndex && stepIndex % (24 * scheme.sub) == 0) {
            double dv = (stepIndex / (24 * scheme.sub)) % 2 ? -3.2 : 3.2;
            work += dv * n[1].v.GetX() + .5 * dv * dv;
            n[1].v += X * dv;
        }
        if (drag) {
            double f = load(t - .5 * h), d = std::exp(-drag * h * .5);
            for (size_t i = 0; i < n.size(); i++)
                n[i].v = d * n[i].v + force(i, f) * (h * n[i].w * (scheme.method == Verlet ? .5 : 1.));
        }
        switch (scheme.method) {
        case Euler:
            kick(h);
            drift();
            break;
        case Verlet:
            kick(h * .5);
            drift();
            break;
        case XPBD:
            project();
            break;
        case Jolt:
            world.native(*this, h);
            break;
        }
        for (auto &p : n)
            if (!(p.p.LengthSq() < 10000 && p.v.LengthSq() < 250000))
                return false;
        if (self)
            contact();
        updateMaterial(t);
        if (scheme.method == Verlet)
            kick(h * .5);
        if (drag) {
            double f = load(t - .5 * h), d = std::exp(-drag * h * .5);
            for (size_t i = 0; i < n.size(); i++) {
                if (scheme.method == Verlet)
                    n[i].v += force(i, f) * (.5 * h * n[i].w);
                n[i].v *= d;
            }
        }
        // Detect passage through the analytical limit configuration,
        // not passage through the flat (already unstable) state.
        if (name == "snap" && critical < 0 &&
            n[2].p.GetY() < std::sqrt(std::pow(.04 * std::hypot(.2, .05), 2. / 3) - .04))
            critical = load(t);
        return true;
    }
    struct Balance {
        V P = O, L = O;
        double E = 0;
    };
    Balance balance() const {
        Balance b;
        for (size_t i = port; i < n.size(); i++) {
            auto &p = n[i];
            b.P += p.m * p.v;
            b.L += p.p.Cross(p.m * p.v);
            b.E += .5 * p.m * p.v.LengthSq();
        }
        if (port) {
            auto r = world.bodies[0];
            V v(r->GetLinearVelocity()), omega(r->GetAngularVelocity());
            b.P += 4 * v;
            b.L += r->GetCenterOfMassPosition().Cross(4 * v) + inertia * omega;
            b.E += 2 * v.LengthSq() + .5 * inertia * omega.LengthSq();
        }
        for (auto &l : links)
            if (!l.broken) {
                double x = (n[l.a].p - n[l.b].p).Length() - l.rest;
                b.E += .5 * l.k * x * x;
            }
        return b;
    }
    double read() const {
        if (name == "bend" || name == "stiff" || name == "twist") {
            double total = 0;
            for (int i = 16; i < 20; i++)
                total += force(i, 1).Dot(n[i].p);
            return total / (name == "twist" ? .4 : 4.);
        }
        if (name == "snap")
            return n[2].p.GetY();
        if (self)
            return (n[1].p - n[0].p).Length() - .08;
        if (port)
            return world.bodies[0]->GetAngularVelocity().GetZ();
        if (n.size() == 2)
            return (n[1].p - n[0].p).Length() - .25;
        V span = O;
        for (int i = 0; i < 4; i++)
            span += n[16 + i].p - n[4 + i].p;
        return .25 * span.Length() - 1.355;
    }
    int islands() const {
        std::vector<int> g(n.size());
        std::iota(g.begin(), g.end(), 0);
        for (auto &l : links)
            if (!l.broken) {
                int a = g[l.a], b = g[l.b];
                std::replace(g.begin(), g.end(), b, a);
            }
        std::sort(g.begin(), g.end());
        return int(std::unique(g.begin(), g.end()) - g.begin());
    }
};

struct Trial {
    std::string test;
    Scheme s;
    void key(std::ostream &o) const {
        o << test << ',' << names[s.method] << ',' << s.sub << ',' << s.iterations;
    }
    void measure(std::ostream &rows, std::ostream &trace) const {
        Test a(test, s);
        auto b0 = a.balance();
        double hold = 0, peak = 0, low = 1e30, errP = 0, errL = 0, errE = 0;
        int done = 0;
        bool ok = true;
        for (int i = 0; i < a.ticks * s.sub; i++) {
            if (!a.step(i)) {
                ok = false;
                break;
            }
            done++;
            auto b = a.balance();
            double y = a.read();
            double t = done * a.h;
            if (done == 240 * s.sub)
                hold = y;
            peak = std::max(peak, std::abs(y));
            low = std::min(low, y);
            double de = b.E + a.plastic + a.release - b0.E - a.work;
            if (!a.drag) {
                errE = std::max(errE, std::abs(de));
                V external = O;
                if ((test == "repeat" || test == "weak") && (i / (24 * s.sub)) % 2)
                    external = -3.2 * X;
                errP = std::max(errP, (b.P - b0.P - external).Length());
                errL = std::max(errL, (b.L - b0.L).Length());
            }
            if (done % s.sub == 0) {
                key(trace);
                trace << ',' << t << ',' << y << ',' << b.E << ',' << a.plastic << ',' << a.cuts << '\n';
            }
        }
        double travel = 0, set = 0;
        for (auto &l : a.links) {
            travel += l.travel;
            set = std::max(set, std::abs(l.rest - l.initial));
        }
        key(rows);
        rows << ',' << done * a.h << ',' << ok << ',' << hold << ',' << a.read() << ',' << peak << ',' << low
             << ',' << a.critical << ',' << travel << ',' << set << ',' << a.firstBreak << ',' << a.cuts
             << ',' << a.islands() << ',' << a.penetration << ',' << b0.E << ',' << a.work << ','
             << a.balance().E << ',' << a.plastic << ',' << a.release;
        if (a.drag)
            rows << ",,,";
        else
            rows << ',' << errE << ',' << errP << ',' << errL;
        rows << '\n';
    }
    void time(std::ostream &o) const {
        using clock = std::chrono::steady_clock;
        // Repeat fresh episodes. No tracing, allocation of worlds, or
        // diagnostics inside timing except guardrails in step().
        std::vector<double> us;
        us.reserve(12 * Fixture(test).ticks);
        double cpu = 0;
        for (int rep = -1; rep < 12; rep++) {
            Test a(test, s);
            auto before = std::clock();
            for (int i = 0; i < a.ticks; i++) {
                auto start = clock::now();
                for (int j = 0; j < s.sub; j++)
                    if (!a.step(i * s.sub + j))
                        throw std::runtime_error("unstable timing trial");
                if (rep >= 0)
                    us.push_back(std::chrono::duration<double, std::micro>(clock::now() - start).count());
            }
            if (rep >= 0)
                cpu += 1e6 * (std::clock() - before) / CLOCKS_PER_SEC;
        }
        std::sort(us.begin(), us.end());
        key(o);
        o << ',' << us.size() << ',' << cpu / us.size() << ',' << us[us.size() / 2] << ','
          << us[us.size() * 95 / 100] << ',' << us[us.size() * 99 / 100] << '\n';
    }
};
#include "sled.hpp"

// Capture an untimed subset at the external clock. Links retain their
// original indices even after cuts. No interpolation across events.
void writeReplay(const std::string &out) {
    std::ofstream file(out + "/nodes.csv");
    file.exceptions(std::ios::badbit | std::ios::failbit);
    file << std::setprecision(7) << "test,method,tick,xyz_m,links,plastic,broken\n";
    for (auto test : {"frame", "crush"})
        for (auto method : {Euler, Verlet, XPBD, Jolt}) {
            Test a(test, {method, 16, method == Jolt || method == XPBD ? 4 : 1});
            for (int i = 0; i <= a.ticks; i++) {
                file << test << ',' << names[method] << ',' << i << ',';
                for (auto &p : a.n)
                    for (int j = 0; j < 3; j++)
                        file << p.p[j] << ' ';
                file << ',';
                if (!i)
                    for (auto &l : a.links)
                        file << l.a << ' ' << l.b << ' ';
                file << ',';
                for (size_t j = 0; j < a.links.size(); j++)
                    if (a.links[j].travel > 0)
                        file << j << ' ';
                file << ',';
                for (size_t j = 0; j < a.links.size(); j++)
                    if (a.links[j].broken)
                        file << j << ' ';
                file << '\n';
                if (i < a.ticks)
                    for (int j = 0; j < a.scheme.sub; j++)
                        if (!a.step(i * a.scheme.sub + j))
                            throw std::runtime_error("replay unstable");
            }
        }
    file.close();
}
int main(int argc, char **argv) {
    if (argc != 2)
        return 2;
    std::string out = argv[1];
    if (out == "--version") {
        std::cout << __VERSION__ << " C++ " << __cplusplus << '\n';
        return 0;
    }
    br::ensure_jolt_runtime();
    std::ofstream rows(out + "/trials.csv"), trace(out + "/history.csv"), cost(out + "/cost.csv");
    for (auto file : {&rows, &trace, &cost}) {
        file->exceptions(std::ios::failbit | std::ios::badbit);
        *file << std::setprecision(12) << "test,method,sub,iterations,";
    }
    rows << "sim_s,completed,at_1s,final,peak_abs,minimum,limit_N,travel_m,max_set_m,break_s,cuts,islands,"
            "overlap_m,E0_J,input_J,E1_J,plastic_J,release_J,max_dE_J,max_dP_Ns,max_dL_Nms\n";
    trace << "t_s,signal,E_J,plastic_J,cuts\n";
    cost << "ticks,cpu_mean_us,median_us,p95_us,p99_us\n";
    for (auto test : {"bend", "twist", "stiff", "snap", "elastic", "plastic", "repeat", "weak", "extreme",
                      "fold", "port", "frame", "crush"}) {
        std::cerr << test << '\n';
        for (int sub : {1, 2, 4, 8, 16, 32, 64}) {
            for (auto method : {Euler, Verlet, XPBD, Jolt}) {
                if (sub > 16 && method == Jolt)
                    continue;
                for (int it : {1, 4, 12}) {
                    if ((method == Euler || method == Verlet) && it != 1)
                        continue;
                    if (sub > 16 && it != 4 && method == XPBD)
                        continue;
                    Scheme s{method, sub, it};
                    Trial{test, s}.measure(rows, trace);
                }
            }
        }
    }
    for (auto test : {"frame", "crush", "port", "fold"})
        for (int sub : {4, 8, 16, 32, 64}) {
            for (auto method : {Euler, Verlet, XPBD, Jolt}) {
                if ((method == Jolt || std::string(test) == "port") && sub > 16)
                    continue;
                int it = (method == XPBD || method == Jolt) ? 4 : 1;
                Trial{test, {method, sub, it}}.time(cost);
            }
        }
    sled(out);
    writeReplay(out);
    rows.close();
    trace.close();
    cost.close();
}

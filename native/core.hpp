// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <array>
#include <cmath>
#include <cstdint>
#include <limits>
#include <stdexcept>
namespace br {
struct Vec3 {
    double x{}, y{}, z{};
    bool finite() const { return std::isfinite(x) && std::isfinite(y) && std::isfinite(z); }
};
struct GeoPoint { double east{}, north{}, height{}; };
// Both inputs must already be in the same validated local metric frame and vertical datum.
inline Vec3 local(GeoPoint p, GeoPoint origin) {
    Vec3 v{p.east-origin.east,p.height-origin.height,origin.north-p.north};
    if (!v.finite()) throw std::invalid_argument("nonfinite coordinate");
    return v;
}
inline GeoPoint absolute(Vec3 p, GeoPoint origin) {
    GeoPoint q{origin.east+p.x,origin.north-p.z,origin.height+p.y};
    if (!Vec3{q.east,q.north,q.height}.finite()) throw std::invalid_argument("nonfinite coordinate");
    return q;
}
struct InputFrame {
    std::uint64_t tick{};
    double steer{}, throttle{}, front_brake{}, rear_brake{}, clutch{};
    int shift{};
    void validate() const {
        auto unit=[](double x){return std::isfinite(x)&&x>=0&&x<=1;};
        if(!std::isfinite(steer)||steer<-1||steer>1||!unit(throttle)||
           !unit(front_brake)||!unit(rear_brake)||!unit(clutch)||shift<-1||shift>1)
            throw std::invalid_argument("invalid input");
    }
};
class Clock {
    std::uint32_t hz_;
    std::uint64_t tick_{};
public:
    explicit Clock(std::uint32_t hz=240):hz_(hz) {
        if(hz<1||hz>10000) throw std::invalid_argument("invalid tick rate");
    }
    double dt() const {return 1.0/static_cast<double>(hz_);}
    std::uint64_t tick() const {return tick_;}
    double seconds() const {return static_cast<double>(tick_)/hz_;}
    void advance() {
        if(tick_==std::numeric_limits<std::uint64_t>::max()) throw std::overflow_error("tick overflow");
        ++tick_;
    }
};
struct Snapshot {
    std::uint64_t tick{};
    GeoPoint origin{};
    Vec3 position{}, velocity{};
};
// Testable boundary; no physical backend is supplied by C01.
class SimulationWorld {
public:
    virtual ~SimulationWorld()=default;
    virtual void step(const InputFrame&)=0;
    virtual Snapshot snapshot() const=0;
};
}

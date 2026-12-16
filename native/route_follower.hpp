// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <stdexcept>
#include <vector>
#include <utility>

namespace br {
struct RoutePoint { double x{},z{}; };
struct RouteCommand {
    double steer{},along_m{},offset_m{},remaining_m{};
    bool stop{};
    double heading_error_rad{};
    const char* stop_reason{};
};
struct RoutePace {
    double target_m_s{},throttle{},front{},rear{},clutch{1.};
};
// Diagnostic speed feedback, separate from player controls and the fixed
// short qualification profiles. No velocity/force injection.
inline RoutePace route_pace(const RouteCommand& route,double speed){
    if(!std::isfinite(speed)||speed<0.||!std::isfinite(route.steer)||!std::isfinite(route.remaining_m)||route.remaining_m<0.)
        throw std::invalid_argument("invalid route pace input");
    double target=std::clamp(2.4-2.5*std::abs(route.steer),1.5,2.4);
    if(route.remaining_m<5.)target=std::min(target,1.5+(route.remaining_m/5.)*.9);
    const double error=target-speed;
    if(error<-.15){
        const double brake=std::clamp(-error*.25,0.,.35);
        return {target,0.,brake,.65*brake,0.};
    }
    return {target,std::clamp(.20+.5*error,0.,.35),0.,0.,1.};
}

// Diagnostic driver for the existing assisted motorcycle controller.
// All outputs are ordinary rider inputs, never state corrections.
class RouteFollower {
    std::vector<RoutePoint> points_;
    std::vector<double> chainage_;
    double along_{};
    bool initialized_{};
    static double distance(RoutePoint a,RoutePoint b){
        return std::hypot(a.x-b.x,a.z-b.z);
    }
    RoutePoint point_at(double s) const {
        auto it=std::upper_bound(chainage_.begin(),chainage_.end(),s);
        const auto i=std::min(static_cast<std::size_t>(it-chainage_.begin()-1),points_.size()-2);
        const double t=std::clamp((s-chainage_[i])/(chainage_[i+1]-chainage_[i]),0.,1.);
        return {points_[i].x+t*(points_[i+1].x-points_[i].x),points_[i].z+t*(points_[i+1].z-points_[i].z)};
    }
public:
    explicit RouteFollower(std::vector<RoutePoint> points,double max_length=500.):points_(std::move(points)),chainage_{0.}{
        if(points_.size()<2||points_.size()>4096)throw std::invalid_argument("route point budget");
        for(const auto p:points_)
            if(!std::isfinite(p.x)||!std::isfinite(p.z)||std::abs(p.x)>10000||std::abs(p.z)>10000)
                throw std::invalid_argument("route point extent");
        for(std::size_t i=1;i<points_.size();++i){
            const auto d=distance(points_[i-1],points_[i]);
            if(d<1e-6)throw std::invalid_argument("duplicate route point");
            chainage_.push_back(chainage_.back()+d);
        }
        if(chainage_.back()>max_length+.0001)throw std::invalid_argument("route length budget");
    }
    RouteCommand update(RoutePoint p,RoutePoint heading,double speed){
        const auto norm=std::hypot(heading.x,heading.z);
        if(!std::isfinite(p.x)||!std::isfinite(p.z)||!std::isfinite(norm)||norm<.1||!std::isfinite(speed)||speed<0)
            throw std::invalid_argument("invalid route pose");
        heading.x/=norm;heading.z/=norm;
        // A bounded chainage window prevents snapping to remote branches of
        // a self-crossing path. Reverse movement is not a supported mode.
        const double lo=initialized_?std::max(0.,along_-1.):0.;
        const double hi=std::min(chainage_.back(),initialized_?along_+3.:3.);
        double best=std::numeric_limits<double>::infinity(),chosen=lo;
        auto first=std::lower_bound(chainage_.begin()+1,chainage_.end(),lo);
        for(std::size_t i=static_cast<std::size_t>(first-chainage_.begin()-1);
            i+1<points_.size()&&chainage_[i]<=hi;++i){
            const double a=chainage_[i],b=chainage_[i+1];
            const auto u=points_[i],v=points_[i+1];
            const double t=std::clamp(((p.x-u.x)*(v.x-u.x)+(p.z-u.z)*(v.z-u.z))/((b-a)*(b-a)),0.,1.);
            const double s=std::clamp(a+t*(b-a),std::max(a,lo),std::min(b,hi));
            const double error=distance(p,point_at(s));
            if(error<best){best=error;chosen=s;}
        }
        initialized_=true;along_=chosen;
        const double remaining=chainage_.back()-along_;
        const auto target=point_at(std::min(chainage_.back(),along_+std::clamp(1.5+speed*.6,2.,5.)));
        const double tx=target.x-p.x,tz=target.z-p.z;
        const double angle=std::atan2(heading.x*tz-heading.z*tx,heading.x*tx+heading.z*tz);
        // BR command positive = left; world +Z is right when heading +X.
        // This is a bounded heading-feedback input, not calibrated tire control.
        const char* reason=nullptr;
        if(remaining<=1.5)reason="destination";
        else if(best>1.5)reason="cross_track";
        else if(std::abs(angle)>1.2)reason="heading";
        return {reason?0.:std::clamp(-angle*.8,-.35,.35),along_,best,remaining,reason!=nullptr,angle,reason};
    }
};
}

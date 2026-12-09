// SPDX-License-Identifier: GPL-3.0-only
#include "tire_contact.hpp"
#include <algorithm>
#include <numbers>
namespace {
using br::Vec3;
Vec3 add(Vec3 a,Vec3 b){return {a.x+b.x,a.y+b.y,a.z+b.z};}
Vec3 sub(Vec3 a,Vec3 b){return {a.x-b.x,a.y-b.y,a.z-b.z};}
Vec3 scale(Vec3 a,double k){return {a.x*k,a.y*k,a.z*k};}
double dot(Vec3 a,Vec3 b){return a.x*b.x+a.y*b.y+a.z*b.z;}
Vec3 cross(Vec3 a,Vec3 b){return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}
double norm(Vec3 a){return std::hypot(a.x,a.y,a.z);}
Vec3 unit(Vec3 a){const double n=norm(a);if(!a.finite()||!std::isfinite(n)||n<1e-10)throw std::invalid_argument("invalid contact direction");return scale(a,1/n);}
void require_unit(Vec3 a){if(!a.finite()||std::abs(norm(a)-1)>1e-6)throw std::invalid_argument("nonunit contact axis");}
bool positive(double x){return std::isfinite(x)&&x>0;}
bool nonnegative(double x){return std::isfinite(x)&&x>=0;}
double energy(Vec3 x,double stiffness){return .5*stiffness*dot(x,x);}
}
namespace br {
void TireParameters::validate() const{
    if(!positive(outer_radius_m)||!positive(crown_radius_m)||crown_radius_m>=outer_radius_m||
       !positive(normal_stiffness_n_m)||!nonnegative(normal_damping_ns_m)||
       !positive(max_deflection_m)||max_deflection_m>=crown_radius_m||
       !positive(reference_load_n)||!positive(max_load_n)||max_load_n<reference_load_n||
       !positive(mu_longitudinal)||!positive(mu_lateral)||!nonnegative(load_sensitivity)||load_sensitivity>=1||
       !positive(longitudinal_stiffness_n)||!positive(cornering_stiffness_n_rad)||!nonnegative(camber_stiffness_n_rad)||
       !positive(tangential_stiffness_n_m)||!positive(regularization_speed_m_s))
        throw std::invalid_argument("invalid or incomplete tire parameters");
}
TireProjection project_tread(const TireParameters& p,const TireKinematics& k,Vec3 plane_point,Vec3 n){
    p.validate();
    require_unit(n);require_unit(k.axle);
    if(!k.center.finite()||!plane_point.finite())throw std::invalid_argument("invalid tread projection");
    const auto radial=sub(n,scale(k.axle,dot(k.axle,n)));
    const double factor=norm(radial);
    if(factor<.1)throw std::domain_error("tread projection outside rolling geometry");
    const auto arm=add(scale(unit(radial),-(p.outer_radius_m-p.crown_radius_m)),scale(n,-p.crown_radius_m));
    const auto support=add(k.center,arm);
    const auto compression=dot(sub(plane_point,support),n);
    const auto point=add(support,scale(n,compression));
    if(!std::isfinite(compression)||!point.finite())throw std::runtime_error("nonfinite tire projection");
    return {arm,point,compression,factor};
}
TireResult evaluate_tire(const TireParameters& p,const TireKinematics& k,
                         const std::optional<TirePlane>& surface,const TireMemory& previous,double dt){
    p.validate();
    if(!positive(dt)||dt>.02||!k.center.finite()||!k.linear_velocity.finite()||!k.angular_velocity.finite()||
       !previous.bristle_world.finite())
        throw std::invalid_argument("invalid tire step");
    require_unit(k.axle);
    TireResult out;
    const auto old=previous.attached?previous.bristle_world:Vec3{};
    const double stiffness=p.tangential_stiffness_n_m;
    const double old_energy=energy(old,stiffness);
    if(!std::isfinite(old_energy))throw std::invalid_argument("invalid bristle energy");
    // Contact loss discards the elastic state; account for this loss explicitly.
    const auto detach=[&](){
        TireResult lost;
        lost.tangential_energy_change_j=-old_energy;
        lost.tangential_dissipation_j=old_energy;
        return lost;
    };
    if(!surface)return detach();
    const auto& s=*surface;
    require_unit(s.normal);
    if(!s.point.finite()||!s.velocity.finite()||!positive(s.grip_scale))
        throw std::invalid_argument("invalid contact plane");
    const double lean=std::clamp(dot(k.axle,s.normal),-1.,1.);
    const auto radial=sub(s.normal,scale(k.axle,lean));
    // A toroidal tread has no unique rolling axis when axle is normal to
    // ground. Sidewall/body impact must be handled by another contact owner.
    if(norm(radial)<.1)throw std::domain_error("tread contact outside rolling geometry");
    const Vec3 n=s.normal;
    const Vec3 f=unit(cross(n,k.axle));
    const Vec3 r=unit(cross(f,n));
    const auto projection=project_tread(p,k,s.point,n);
    const auto undeformed_arm=projection.undeformed_arm;
    const auto compression=projection.compression_m;
    if(compression<=0)return detach();
    if(compression>p.max_deflection_m)throw std::domain_error("tire deflection exceeds model envelope");
    const auto contact=projection.point;
    const Vec3 lever=sub(contact,k.center);
    const Vec3 relative_center=sub(k.linear_velocity,s.velocity);
    const Vec3 relative_contact=add(relative_center,cross(k.angular_velocity,lever));
    const double compression_rate=-dot(add(relative_center,cross(k.angular_velocity,undeformed_arm)),n);
    const double load=std::max(0.,p.normal_stiffness_n_m*compression+p.normal_damping_ns_m*compression_rate);
    if(!std::isfinite(load)||load>p.max_load_n)throw std::domain_error("tire load exceeds model envelope");
    if(load==0)return detach();
    out.contact=true;out.point=contact;out.normal=n;out.forward=f;out.right=r;
    out.deflection_m=compression;out.deflection_rate_m_s=compression_rate;out.normal_load_n=load;
    out.source_key=s.source_key;out.material=s.material;
    out.camber_rad=std::asin(lean);
    const double vx=dot(relative_center,f),vy=dot(relative_center,r);
    const double sx=dot(relative_contact,f),sy=dot(relative_contact,r);
    const double rolling=vx-sx;
    const double denominator=std::max({std::abs(vx),std::abs(rolling),p.regularization_speed_m_s});
    out.longitudinal_speed_m_s=vx;out.lateral_speed_m_s=vy;out.rolling_speed_m_s=rolling;
    // Positive driving slip produces forward force; rightward slip negative demand.
    out.slip_ratio=-sx/denominator;
    out.slip_angle_rad=std::atan2(sy,denominator);
    // The speed floor is only for diagnostic slip and camber fade; it
    // must not erase the static elastic state at zero rolling speed.
    const double transport_speed=std::max(std::abs(vx),std::abs(rolling));
    const double ratio=load/p.reference_load_n;
    // Explicit load sensitivity; not an empirical tire curve.
    const double mu_factor=std::pow(ratio,-p.load_sensitivity)*s.grip_scale;
    out.mu_x=p.mu_longitudinal*mu_factor;out.mu_y=p.mu_lateral*mu_factor;
    const double limit_x=out.mu_x*load,limit_y=out.mu_y*load;
    if(!positive(limit_x)||!positive(limit_y))throw std::runtime_error("invalid friction limits");
    // Single elastic tangential state at every speed. Orthogonal projection
    // into the new tangent plane cannot increase energy (isotropic stiffness).
    const double ox=dot(old,f),oy=dot(old,r);
    const double transport_loss=.5*stiffness*dot(old,n)*dot(old,n);
    // At nominal rolling speed the small-slip steady force reproduces the
    // specified load-scaled longitudinal/lateral stiffness. At rest lambda=0.
    const double lx=stiffness*transport_speed/(ratio*p.longitudinal_stiffness_n);
    const double ly=stiffness*transport_speed/(ratio*p.cornering_stiffness_n_rad);
    const double camber_blend=std::min(1.,std::abs(vx)/p.regularization_speed_m_s);
    const double camber_speed=transport_speed*(p.camber_stiffness_n_rad/p.cornering_stiffness_n_rad)*
                              out.camber_rad*camber_blend;
    const double dx=1+dt*lx,dy=1+dt*ly;
    // Backward Euler elastic trial, followed by one radial return to
    // the combined force ellipse. Plastic correction is dissipative.
    const double tx=(ox+dt*sx)/dx,ty=(oy+dt*(sy+camber_speed))/dy;
    const double demand=std::hypot(stiffness*tx/limit_x,stiffness*ty/limit_y);
    if(!std::isfinite(demand)||!std::isfinite(dx)||!std::isfinite(dy))
        throw std::runtime_error("nonfinite tire demand");
    const double factor=demand>1?1/demand:1;
    const double zx=tx*factor,zy=ty*factor;
    const double fx=-stiffness*zx,fy=-stiffness*zy;
    out.sliding=demand>1;
    out.bristle_world=add(scale(f,zx),scale(r,zy));
    out.next={true,out.bristle_world};
    // Force-equivalent slip telemetry; no longer the old relaxed-angle state.
    out.relaxed_longitudinal=fx/(ratio*p.longitudinal_stiffness_n);
    out.relaxed_lateral=fy/(ratio*p.cornering_stiffness_n_rad);
    out.tangential_elastic_energy_j=energy(out.bristle_world,stiffness);
    out.tangential_energy_change_j=out.tangential_elastic_energy_j-old_energy;
    out.tangential_work_j=dt*(fx*sx+fy*sy);
    // Camber is an empirical constitutive source, not a resolved carcass
    // moment. Report its energy input separately; do not claim passivity.
    out.camber_input_work_j=dt*stiffness*zy*camber_speed;
    const double be_loss=.5*stiffness*((zx-ox)*(zx-ox)+(zy-oy)*(zy-oy));
    const double rolling_loss=dt*stiffness*(lx*zx*zx+ly*zy*zy);
    const double plastic_loss=stiffness*(zx*dx*(tx-zx)+zy*dy*(ty-zy));
    out.tangential_dissipation_j=transport_loss+be_loss+rolling_loss+plastic_loss;
    out.tangential_energy_residual_j=out.tangential_energy_change_j+
        out.tangential_work_j+out.tangential_dissipation_j-out.camber_input_work_j;
    out.longitudinal_force_n=fx;out.lateral_force_n=fy;
    out.friction_utilization=std::hypot(fx/limit_x,fy/limit_y);
    out.force=add(scale(n,load),add(scale(f,fx),scale(r,fy)));
    out.torque_about_center=cross(lever,out.force);
    out.normal_elastic_energy_j=.5*p.normal_stiffness_n_m*compression*compression;
    // Signed work can return previously stored elastic energy. The
    // prescribed-kinematics energy audit is not a Jolt integration guarantee.
    out.tangential_power_w=fx*sx+fy*sy;
    for(double x:{out.deflection_rate_m_s,out.camber_rad,out.slip_ratio,out.slip_angle_rad,
        out.relaxed_longitudinal,out.relaxed_lateral,out.normal_elastic_energy_j,out.tangential_power_w,
        out.tangential_elastic_energy_j,out.tangential_energy_change_j,out.tangential_work_j,
        out.tangential_dissipation_j,out.camber_input_work_j,out.tangential_energy_residual_j})
        if(!std::isfinite(x))throw std::runtime_error("nonfinite tire telemetry");
    if(!out.force.finite()||!out.torque_about_center.finite()||!out.next.bristle_world.finite())
        throw std::runtime_error("nonfinite tire force");
    return out;
}
TireParameters synthetic_tire_parameters(){
    return {.outer_radius_m=.30,.crown_radius_m=.055,
        .normal_stiffness_n_m=150000,.normal_damping_ns_m=900,.max_deflection_m=.035,
        .reference_load_n=800,.max_load_n=6000,.mu_longitudinal=.90,.mu_lateral=.85,.load_sensitivity=.08,
        .longitudinal_stiffness_n=9000,.cornering_stiffness_n_rad=6500,.camber_stiffness_n_rad=1100,
        .tangential_stiffness_n_m=45000,.regularization_speed_m_s=.50};
}
}

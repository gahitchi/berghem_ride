// SPDX-License-Identifier: GPL-3.0-only
#include "tire_mesh_support.hpp"
#include <algorithm>
namespace {
double cross_xz(br::Vec3 a,br::Vec3 b,br::Vec3 p){
    return (b.x-a.x)*(p.z-a.z)-(b.z-a.z)*(p.x-a.x);
}
}
namespace br {
FlatTireSupport::FlatTireSupport(const WorldMesh& m){
    validate_diagnostic_mesh(m);
    if(m.version!=2||m.origin.east!=0||m.origin.north!=0||m.origin.height!=0)
        throw std::invalid_argument("flat support requires synthetic local mesh");
    for(std::size_t i=0;i<m.triangles.size();++i){
        const auto& t=m.triangles[i];
        if(t.source_key!=1)continue;
        if(t.material!=1)throw std::invalid_argument("unexpected straight material");
        Triangle tri{{},static_cast<std::uint32_t>(i),t.source_key,t.material};
        for(std::size_t j=0;j<3;++j){
            const auto v=m.vertices[t.indices[j]].position;
            if(v.y!=0||v.x<0||v.x>120||std::abs(v.z)>6)
                throw std::invalid_argument("flat support triangle outside station");
            tri.points[j]=v;
        }
        const auto& p=tri.points;
        if(cross_xz(p[0],p[1],p[2])>=0)throw std::invalid_argument("flat support winding");
        triangles_.push_back(tri);
        if(triangles_.size()>4096)throw std::invalid_argument("flat support triangle budget");
    }
    if(triangles_.empty())throw std::invalid_argument("flat station support missing");
}
MeshTireContact FlatTireSupport::select(const TireParameters& p,const TireKinematics& k) const{
    p.validate();
    if(!k.center.finite()||!k.axle.finite()||std::abs(std::hypot(k.axle.x,k.axle.y,k.axle.z)-1)>1e-6)
        throw std::invalid_argument("invalid wheel pose");
    // Match the rounded tread support geometry in evaluate_tire. The plane
    // projection changes only Y, so these XZ coordinates identify its finite
    // supporting triangle, even when the wheel is airborne.
    const double lean=k.axle.y;
    const double radial=std::sqrt(std::max(0.,1-lean*lean));
    if(radial<.35)throw std::domain_error("custom tread outside supported lean envelope");
    const double major=p.outer_radius_m-p.crown_radius_m;
    const Vec3 point{k.center.x+major*lean*k.axle.x/radial,0,
                     k.center.z+major*lean*k.axle.z/radial};
    // Keep an explicit margin from unsupported station boundaries. This is
    // not a collision force, only a stop condition for this experiment.
    if(point.x<.4||point.x>119.6||std::abs(point.z)>5.6)
        throw std::domain_error("custom tread left supported station");
    const Triangle* selected=nullptr;
    unsigned interiors=0;
    for(const auto& t:triangles_){
        const auto& a=t.points;
        const double e0=cross_xz(a[0],a[1],point),e1=cross_xz(a[1],a[2],point),e2=cross_xz(a[2],a[0],point);
        // No geometric tolerance that would extend a surface outside its
        // footprint. Equal plane/material on a shared edge: stable index.
        if(e0<=0&&e1<=0&&e2<=0){
            if(e0<0&&e1<0&&e2<0)++interiors;
            if(!selected||t.index<selected->index)selected=&t;
        }
    }
    if(!selected||interiors>1)throw std::domain_error("missing or overlapping finite tire support");
    if(k.center.y<0)throw std::domain_error("wheel center below ground");
    return {selected->index,{point,{0,1,0},{0,0,0},1.,selected->source,selected->material}};
}
}

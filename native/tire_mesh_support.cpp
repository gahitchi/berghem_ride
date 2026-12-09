// SPDX-License-Identifier: GPL-3.0-only
#include "tire_mesh_support.hpp"
#include <algorithm>
#include <map>
#include <limits>
namespace {
using br::Vec3;
Vec3 sub(Vec3 a,Vec3 b){return {a.x-b.x,a.y-b.y,a.z-b.z};}
Vec3 add(Vec3 a,Vec3 b){return {a.x+b.x,a.y+b.y,a.z+b.z};}
Vec3 scale(Vec3 a,double k){return {a.x*k,a.y*k,a.z*k};}
double dot(Vec3 a,Vec3 b){return a.x*b.x+a.y*b.y+a.z*b.z;}
Vec3 cross(Vec3 a,Vec3 b){return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}
double norm(Vec3 a){return std::hypot(a.x,a.y,a.z);}
double cross_xz(Vec3 a,Vec3 b,Vec3 p){return (b.x-a.x)*(p.z-a.z)-(b.z-a.z)*(p.x-a.x);}
double segment_distance(Vec3 p,Vec3 a,Vec3 b){
    const auto d=sub(b,a);
    const double t=std::clamp(dot(sub(p,a),d)/dot(d,d),0.,1.);
    return norm(sub(p,add(a,scale(d,t))));
}
// Signed distance to the undeformed toroidal tread at an edge point.
// Distance to the major circle is 1-Lipschitz; use interval subdivision
// to conservatively detect an edge penetration not explained by a face.
double ring_distance(Vec3 q,const br::TireKinematics& k,double major){
    const auto d=sub(q,k.center);
    const auto axial=dot(d,k.axle);
    return std::hypot(norm(sub(d,scale(k.axle,axial)))-major,axial);
}
bool edge_below_limit(Vec3 a,Vec3 b,const br::TireKinematics& k,double major,double threshold){
    if(threshold<=0)return true;
    const auto middle=scale(add(a,b),.5);
    const auto dm=ring_distance(middle,k,major);
    const auto half=norm(sub(b,a))*.5;
    if(dm-half>=threshold)return true;
    if(dm<threshold||half<.000125)return false;
    return edge_below_limit(a,middle,k,major,threshold)&&edge_below_limit(middle,b,k,major,threshold);
}
constexpr double edge_budget=.001; // numerical rejection budget, not physical accuracy
}
namespace br {
FiniteTireSupport::FiniteTireSupport(const WorldMesh& m,std::uint32_t station){
    validate_diagnostic_mesh(m);
    if(!tread_station(station)||m.version!=2||m.origin.east!=0||m.origin.north!=0||m.origin.height!=0)
        throw std::invalid_argument("unsupported synthetic contact station");
    struct Use{std::size_t triangle;std::uint32_t a,b;};
    std::map<std::pair<std::uint32_t,std::uint32_t>,std::vector<Use>> incidence;
    for(std::size_t i=0;i<m.triangles.size();++i){
        const auto& t=m.triangles[i];
        if(!station_contains(station,t.source_key))continue;
        if(t.material!=1&&t.material!=2)throw std::invalid_argument("unknown synthetic contact material");
        Triangle tri{};
        tri.index=static_cast<std::uint32_t>(i);tri.source=t.source_key;tri.material=t.material;
        for(std::size_t j=0;j<3;++j)tri.points[j]=m.vertices[t.indices[j]].position;
        const auto& p=tri.points;
        const auto n=cross(sub(p[1],p[0]),sub(p[2],p[0]));
        const auto len=norm(n);
        if(!std::isfinite(len)||len<=0||n.y/len<.85)
            throw std::invalid_argument("station has unsupported steep or inverted face");
        tri.normal=scale(n,1/len);
        tri.bounds_xz={std::min({p[0].x,p[1].x,p[2].x}),std::min({p[0].z,p[1].z,p[2].z}),
                       std::max({p[0].x,p[1].x,p[2].x}),std::max({p[0].z,p[1].z,p[2].z})};
        for(std::size_t j=0;j<3;++j){
            const auto a=t.indices[j],b=t.indices[(j+1)%3];
            incidence[{std::min(a,b),std::max(a,b)}].push_back({triangles_.size(),a,b});
        }
        triangles_.push_back(tri);
        if(triangles_.size()>4096)throw std::invalid_argument("support triangle budget");
    }
    if(triangles_.empty())throw std::invalid_argument("station support missing");
    for(const auto& [key,uses]:incidence){
        if(uses.size()>2||(uses.size()==2&&(uses[0].a!=uses[1].b||uses[0].b!=uses[1].a)))
            throw std::invalid_argument("nonmanifold or inconsistent station edge");
        const auto a=m.vertices[key.first].position,b=m.vertices[key.second].position;
        if(uses.size()==1)edges_.push_back({a,b,true});
        else if(norm(sub(triangles_[uses[0].triangle].normal,triangles_[uses[1].triangle].normal))>1e-8)
            edges_.push_back({a,b,false});
    }
}
MeshTireContact FiniteTireSupport::select(const TireParameters& p,const TireKinematics& k) const{
    p.validate();
    if(!k.center.finite()||!k.axle.finite()||std::abs(norm(k.axle)-1)>1e-6)
        throw std::invalid_argument("invalid wheel pose");
    // Bounded face-only contact. Retain the deepest supported candidate,
    // never add normal or friction forces from two faces.
    MeshTireContact selected{};
    bool found=false;
    double best=-std::numeric_limits<double>::infinity();
    std::uint32_t candidates=0,penetrating=0;
    for(const auto& t:triangles_){
        // Airborne support search limited to a local 2 m XZ neighborhood.
        const auto& b=t.bounds_xz;
        if(k.center.x<b[0]-2||k.center.z<b[1]-2||k.center.x>b[2]+2||k.center.z>b[3]+2)continue;
        const auto distance=dot(sub(k.center,t.points[0]),t.normal);
        if(distance>p.outer_radius_m+1.5)continue;
        const auto radial=norm(cross(k.axle,t.normal));
        if(radial<.35)continue;
        const auto pr=project_tread(p,k,t.points[0],t.normal);
        const auto q=pr.point;
        const auto& a=t.points;
        if(cross_xz(a[0],a[1],q)>0||cross_xz(a[1],a[2],q)>0||cross_xz(a[2],a[0],q)>0)continue;
        if(distance<0)throw std::domain_error("wheel center behind finite support");
        ++candidates;if(pr.compression_m>0)++penetrating;
        if(!found||pr.compression_m>best||(pr.compression_m==best&&t.index<selected.triangle_index)){
            found=true;best=pr.compression_m;
            // Synthetic material B deliberately lower grip. No real-world mapping.
            selected={t.index,{t.points[0],t.normal,{0,0,0},t.material==2?.55:1.,t.source,t.material},
                      pr.compression_m,0,0};
        }
    }
    if(!found)throw std::domain_error("no finite tread face support (edge, lean or airborne envelope)");
    // Refuse outer boundary contacts and unmodelled crease penetration.
    // The bounding sphere only rejects; it never produces a contact force.
    for(const auto& e:edges_){
        if(segment_distance(k.center,e.a,e.b)>p.outer_radius_m+edge_budget)continue;
        if(e.boundary)throw std::domain_error("unsupported station boundary contact");
        const auto threshold=p.crown_radius_m-std::max(0.,best)-edge_budget;
        if(!edge_below_limit(e.a,e.b,k,p.outer_radius_m-p.crown_radius_m,threshold))
            throw std::domain_error("edge penetration not resolved by selected face");
    }
    selected.candidate_count=candidates;selected.penetrating_candidates=penetrating;
    return selected;
}
}

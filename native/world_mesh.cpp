// SPDX-License-Identifier: GPL-3.0-only
#include "world_mesh.hpp"
#include <algorithm>
#include <bit>
#include <cstring>
#include <limits>
namespace br {
namespace {
class Reader {
    std::span<const std::uint8_t> bytes_;
    std::size_t cursor_{};
public:
    explicit Reader(std::span<const std::uint8_t> bytes):bytes_(bytes){}
    template<class UInt> UInt integer(){
        if(bytes_.size()-cursor_<sizeof(UInt))throw std::invalid_argument("truncated mesh");
        UInt n=0;
        for(std::size_t i=0;i<sizeof(UInt);++i)n|=static_cast<UInt>(bytes_[cursor_++])<<(8*i);
        return n;
    }
    std::uint32_t u32(){return integer<std::uint32_t>();}
    double f32(){return std::bit_cast<float>(u32());}
    double f64(){return std::bit_cast<double>(integer<std::uint64_t>());}
};
std::array<double,6> calculate_bounds(const WorldMesh& mesh){
    if(mesh.vertices.empty())return {};
    const auto p=mesh.vertices.front().position;
    std::array<double,6> result{p.x,p.y,p.z,p.x,p.y,p.z};
    for(const auto& v:mesh.vertices){
        const std::array<double,3> q{v.position.x,v.position.y,v.position.z};
        for(std::size_t i=0;i<3;++i){
            result[i]=std::min(result[i],q[i]);result[i+3]=std::max(result[i+3],q[i]);
        }
    }
    return result;
}
}
void validate_diagnostic_mesh(const WorldMesh& mesh){
    if(mesh.version!=1&&mesh.version!=2)throw std::invalid_argument("unsupported diagnostic version");
    const auto nv=mesh.vertices.size(),nt=mesh.triangles.size();
    if(nv>mesh_max_vertices||nt>mesh_max_triangles||(nv==0)!=(nt==0))
        throw std::invalid_argument("mesh counts rejected");
    if(!Vec3{mesh.origin.east,mesh.origin.north,mesh.origin.height}.finite())
        throw std::invalid_argument("nonfinite mesh origin");
    for(double b:mesh.bounds)if(!std::isfinite(b))throw std::invalid_argument("nonfinite bounds");
    for(const auto& v:mesh.vertices){
        if(!v.position.finite())throw std::invalid_argument("nonfinite vertex");
        // v1 is encoded float32; reject wider in-memory data at native boundary.
        for(double x:{v.position.x,v.position.y,v.position.z})
            if(std::abs(x)>std::numeric_limits<float>::max()||static_cast<double>(static_cast<float>(x))!=x)
                throw std::invalid_argument("vertex not canonical float32");
    }
    std::vector<bool> used(nv,false);
    for(const auto& t:mesh.triangles){
        auto [a,b,c]=t.indices;
        if(a>=nv||b>=nv||c>=nv||a==b||b==c||a==c||(mesh.version==1?t.material!=0:t.material>2))
            throw std::invalid_argument("invalid triangle indices/material");
        auto p=mesh.vertices[a].position,q=mesh.vertices[b].position,r=mesh.vertices[c].position;
        const Vec3 u{q.x-p.x,q.y-p.y,q.z-p.z},v{r.x-p.x,r.y-p.y,r.z-p.z};
        const Vec3 cross{u.y*v.z-u.z*v.y,u.z*v.x-u.x*v.z,u.x*v.y-u.y*v.x};
        if(!cross.finite()||(mesh.version==1?cross.y<=0:(cross.x==0&&cross.y==0&&cross.z==0)))
            throw std::invalid_argument("invalid triangle geometry for version");
        used[a]=used[b]=used[c]=true;
    }
    if(std::find(used.begin(),used.end(),false)!=used.end())throw std::invalid_argument("unused mesh vertex");
    if(calculate_bounds(mesh)!=mesh.bounds)throw std::invalid_argument("mesh bounds mismatch");
}
WorldMesh decode_diagnostic_mesh(std::span<const std::uint8_t> bytes){
    static_assert(sizeof(float)==4&&sizeof(double)==8&&std::numeric_limits<float>::is_iec559&&std::numeric_limits<double>::is_iec559);
    if(bytes.size()<mesh_header_bytes||bytes.size()>mesh_max_bytes||std::memcmp(bytes.data(),"BRMESH01",8)!=0)
        throw std::invalid_argument("mesh signature or length rejected");
    Reader r(bytes.subspan(8));
    const auto version=r.u32();
    if((version!=1&&version!=2)||r.u32()!=0)throw std::invalid_argument("unsupported version/admission");
    const auto nv=r.u32(),nt=r.u32();
    if(nv>mesh_max_vertices||nt>mesh_max_triangles||bytes.size()!=mesh_header_bytes+nv*mesh_vertex_bytes+nt*mesh_triangle_bytes)
        throw std::invalid_argument("mesh count/length mismatch");
    WorldMesh mesh;
    mesh.version=version;
    mesh.origin={r.f64(),r.f64(),r.f64()};
    for(auto& x:mesh.bounds)x=r.f64();
    mesh.vertices.reserve(nv);mesh.triangles.reserve(nt);
    for(std::uint32_t i=0;i<nv;++i)mesh.vertices.push_back({{r.f32(),r.f32(),r.f32()},r.u32()});
    for(std::uint32_t i=0;i<nt;++i)mesh.triangles.push_back({{r.u32(),r.u32(),r.u32()},r.u32(),r.u32()});
    validate_diagnostic_mesh(mesh);
    return mesh;
}
}

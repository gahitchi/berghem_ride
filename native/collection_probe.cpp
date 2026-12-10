// SPDX-License-Identifier: GPL-3.0-only
#include "collection_world.hpp"
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <locale>
#include <string>
namespace {
br::WorldMesh read(const std::filesystem::path& path){
    std::ifstream in(path,std::ios::binary|std::ios::ate);
    if(!in)throw std::runtime_error("cannot open mesh");
    const auto n=in.tellg();
    if(n<static_cast<std::streamoff>(br::mesh_header_bytes)||n>static_cast<std::streamoff>(br::mesh_max_bytes))
        throw std::invalid_argument("mesh byte budget");
    std::vector<std::uint8_t> bytes(static_cast<std::size_t>(n));
    in.seekg(0);
    if(!in.read(reinterpret_cast<char*>(bytes.data()),static_cast<std::streamsize>(bytes.size())))
        throw std::runtime_error("mesh read failed");
    return br::decode_diagnostic_mesh(bytes);
}
br::Vec3 minus(br::Vec3 a,br::Vec3 b){return {a.x-b.x,a.y-b.y,a.z-b.z};}
br::Vec3 cross(br::Vec3 a,br::Vec3 b){return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}
double dot(br::Vec3 a,br::Vec3 b){return a.x*b.x+a.y*b.y+a.z*b.z;}
}
int main(int argc,char** argv){
    try{
        if(argc<2||static_cast<std::size_t>(argc-1)>br::collection_max_parts)
            throw std::invalid_argument("usage: br_collection_probe PART_MESH...");
        std::vector<br::CollectionPart> parts;
        std::size_t total=0;
        for(int i=1;i<argc;++i){
            const std::filesystem::path path(argv[i]);
            auto mesh=read(path);
            total+=mesh.triangles.size();
            if(total>10000)throw std::invalid_argument("preview ray budget");
            parts.push_back({path.parent_path().filename().string(),std::move(mesh)});
        }
        br::DiagnosticCollectionWorld world(std::move(parts));
        std::size_t tested=0,failed=0,misses=0,wrong_identity=0;
        double max_height=0.,max_normal_error=0.;
        // The centroid is strictly interior in exact arithmetic. Compute its
        // expected height and normal independently of Jolt's triangle query.
        double high=-10000.,low=10000.;
        for(const auto& part:world.parts()){
            high=std::max(high,part.mesh.bounds[4]);
            low=std::min(low,part.mesh.bounds[1]);
        }
        for(std::size_t pi=0;pi<world.parts().size();++pi){
            const auto& mesh=world.parts()[pi].mesh;
            for(std::size_t ti=0;ti<mesh.triangles.size();++ti){
                const auto& t=mesh.triangles[ti];
                const auto a=mesh.vertices[t.indices[0]].position,b=mesh.vertices[t.indices[1]].position,c=mesh.vertices[t.indices[2]].position;
                const br::Vec3 p{(a.x+b.x+c.x)/3.,(a.y+b.y+c.y)/3.,(a.z+b.z+c.z)/3.};
                auto n=cross(minus(b,a),minus(c,a));
                const double length=std::sqrt(dot(n,n));
                n={n.x/length,n.y/length,n.z/length};
                auto h=world.raycast({p.x,high+1.,p.z},{0.,low-high-2.,0.});
                ++tested;
                if(!h){++failed;++misses;continue;}
                const auto& s=h->surface;
                const bool identity=h->part==pi&&s.triangle_index==ti&&s.source_key==t.source_key&&s.material==t.material;
                const double dy=std::abs(s.point.y-p.y);
                const double dn=1.-std::clamp(dot(n,s.normal),-1.,1.);
                max_height=std::max(max_height,dy);
                max_normal_error=std::max(max_normal_error,dn);
                if(!identity)++wrong_identity;
                if(!identity||!s.point.finite()||!s.normal.finite()||dy>0.001||dn>1e-4){
                    ++failed;
                    // Report indices, not geographic positions.
                    if(failed<=20)std::cerr<<"ray mismatch part="<<pi<<" triangle="<<ti<<" identity="<<identity<<" height_error="<<dy<<" normal_error="<<dn<<'\n';
                }
            }
        }
        std::cout.imbue(std::locale::classic());
        std::cout<<std::setprecision(17)<<std::boolalpha
            <<"{\"scope\":\"native_road_triangle_centroid_rays\",\"parts\":"<<world.parts().size()
            <<",\"triangles_tested\":"<<tested<<",\"failed\":"<<failed<<",\"misses\":"<<misses
            <<",\"wrong_identity\":"<<wrong_identity<<",\"max_height_error_m\":"<<max_height
            <<",\"max_normal_dot_error\":"<<max_normal_error
            <<",\"passed\":"<<(tested==total&&total>0&&failed==0)
            <<",\"gameplay_verified\":false}\n";
        return tested==total&&total>0&&failed==0?0:1;
    }catch(const std::exception& e){std::cerr<<"collection probe rejected: "<<e.what()<<'\n';return 1;}
}

// SPDX-License-Identifier: GPL-3.0-only
#include "godot_collection_bridge.hpp"
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/variant/utility_functions.hpp>
using namespace godot;
namespace br {
void BRDiagnosticCollection::_bind_methods(){
    ClassDB::bind_method(D_METHOD("load_parts","parts"),&BRDiagnosticCollection::load_parts);
    ClassDB::bind_method(D_METHOD("render_parts"),&BRDiagnosticCollection::render_parts);
    ClassDB::bind_method(D_METHOD("raycast","origin","displacement"),&BRDiagnosticCollection::raycast);
}
bool BRDiagnosticCollection::load_parts(const Array& parts){
    world_.reset();
    if(parts.size()<1||parts.size()>static_cast<int64_t>(collection_max_parts))return false;
    try{
        std::vector<CollectionPart> items;std::size_t bytes=0,nv=0,nt=0;
        for(int64_t i=0;i<parts.size();++i){
            if(parts[i].get_type()!=Variant::DICTIONARY)throw std::invalid_argument("invalid collection entry");
            Dictionary d=parts[i];
            if(!d.has("id")||!d.has("data")||!d.has("sha256"))throw std::invalid_argument("missing collection fields");
            String id=d["id"],sha=d["sha256"];PackedByteArray data=d["data"];
            bytes+=static_cast<std::size_t>(data.size());
            if(bytes>64*1024*1024)throw std::invalid_argument("collection payload budget");
            auto mesh=decode_checked_payload(data,sha);
            nv+=mesh.vertices.size();nt+=mesh.triangles.size();
            if(nv>collection_max_vertices||nt>collection_max_triangles)throw std::invalid_argument("collection mesh budget");
            items.push_back({id.utf8().get_data(),std::move(mesh)});
        }
        world_=std::make_unique<DiagnosticCollectionWorld>(std::move(items));
        return true;
    }catch(const std::exception& e){UtilityFunctions::push_error(String("Collection rejected: ")+String(e.what()));return false;}
}
Array BRDiagnosticCollection::render_parts() const{
    Array out;
    if(!world_)return out;
    for(const auto& p:world_->parts()){
        if(p.mesh.triangles.empty())continue;
        Dictionary row;row["id"]=String(p.id.c_str());row["mesh"]=build_render_mesh(p.mesh);out.append(row);
    }
    return out;
}
Dictionary BRDiagnosticCollection::raycast(Vector3 o,Vector3 d) const{
    Dictionary out;out["valid"]=false;out["hit"]=false;
    if(!world_)return out;
    try{
        auto hit=world_->raycast({o.x,o.y,o.z},{d.x,d.y,d.z});out["valid"]=true;
        if(hit){
            const auto& h=hit->surface;
            out["hit"]=true;out["part_id"]=String(world_->parts()[hit->part].id.c_str());
            out["point"]=Vector3(h.point.x,h.point.y,h.point.z);out["normal"]=Vector3(h.normal.x,h.normal.y,h.normal.z);
            out["triangle_index"]=static_cast<int64_t>(h.triangle_index);out["source_key"]=static_cast<int64_t>(h.source_key);
            out["material"]=static_cast<int64_t>(h.material);
        }
    }catch(const std::exception& e){UtilityFunctions::push_error(String("Collection ray rejected: ")+String(e.what()));}
    return out;
}
}

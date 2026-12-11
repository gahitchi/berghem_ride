// SPDX-License-Identifier: GPL-3.0-only
#include "godot_mesh_bridge.hpp"
#include <cmath>
#include <godot_cpp/classes/hashing_context.hpp>
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/variant/array.hpp>
#include <godot_cpp/variant/packed_vector3_array.hpp>
#include <godot_cpp/variant/packed_int32_array.hpp>
#include <godot_cpp/variant/packed_float64_array.hpp>
#include <godot_cpp/variant/utility_functions.hpp>
using namespace godot;
namespace br {
void BRDiagnosticMesh::_bind_methods(){
    ClassDB::bind_method(D_METHOD("load_payload","data","expected_sha256"),&BRDiagnosticMesh::load_payload);
    ClassDB::bind_method(D_METHOD("render_mesh"),&BRDiagnosticMesh::render_mesh);
    ClassDB::bind_method(D_METHOD("render_visual_payload","data","sha","origin"),&BRDiagnosticMesh::render_visual_payload);
    ClassDB::bind_method(D_METHOD("describe"),&BRDiagnosticMesh::describe);
    ClassDB::bind_method(D_METHOD("raycast","origin","displacement"),&BRDiagnosticMesh::raycast);
}
WorldMesh decode_checked_payload(const PackedByteArray& data,const String& expected_sha256){
    if(data.size()<static_cast<int64_t>(mesh_header_bytes)||data.size()>static_cast<int64_t>(mesh_max_bytes)||expected_sha256.length()!=64)
        throw std::invalid_argument("payload length or checksum declaration rejected");
    Ref<HashingContext> hash;hash.instantiate();
    if(hash->start(HashingContext::HASH_SHA256)!=OK||hash->update(data)!=OK||hash->finish().hex_encode()!=expected_sha256)
        throw std::invalid_argument("payload checksum rejected");
    return decode_diagnostic_mesh(std::span<const std::uint8_t>(data.ptr(),static_cast<std::size_t>(data.size())));
}
bool BRDiagnosticMesh::load_payload(const PackedByteArray& data,const String& expected_sha256){
    world_.reset();
    try{
        world_=std::make_unique<DiagnosticMeshWorld>(decode_checked_payload(data,expected_sha256));
        return true;
    }catch(const std::exception& e){UtilityFunctions::push_error(String("Diagnostic mesh rejected: ")+String(e.what()));return false;}
}
Ref<ArrayMesh> BRDiagnosticMesh::render_mesh() const{
    return world_?build_render_mesh(world_->mesh()):Ref<ArrayMesh>();
}
Ref<ArrayMesh> BRDiagnosticMesh::render_visual_payload(const PackedByteArray& data,const String& sha,const PackedFloat64Array& origin) const{
    try{
        const auto q=decode_checked_payload(data,sha);
        if(origin.size()!=3||q.origin.east!=origin[0]||q.origin.north!=origin[1]||q.origin.height!=origin[2]||
           q.version!=2||q.triangles.empty())
            throw std::invalid_argument("visual payload frame/version mismatch");
        for(double b:q.bounds)if(std::abs(b)>10000.)throw std::invalid_argument("visual extent budget");
        return build_render_mesh(q);
    }catch(const std::exception& e){UtilityFunctions::push_error(String("Visual payload rejected: ")+String(e.what()));return {};}
}
Ref<ArrayMesh> build_render_mesh(const WorldMesh& mesh){
    PackedVector3Array positions,normals;PackedInt32Array indices;
    positions.resize(mesh.vertices.size());normals.resize(mesh.vertices.size());
    indices.resize(mesh.triangles.size()*3);
    for(std::size_t i=0;i<mesh.vertices.size();++i){
        const auto p=mesh.vertices[i].position;
        positions.set(i,Vector3(p.x,p.y,p.z));normals.set(i,Vector3());
    }
    for(std::size_t i=0;i<mesh.triangles.size();++i){
        const auto [a,b,c]=mesh.triangles[i].indices;
        // Jolt uses CCW outward winding; Godot front faces are clockwise.
        // Reverse index order only: same triangle vertices and plane.
        indices.set(i*3,a);indices.set(i*3+1,c);indices.set(i*3+2,b);
        const auto n=(positions[b]-positions[a]).cross(positions[c]-positions[a]);
        for(auto j:{a,b,c})normals.set(j,normals[j]+n);
    }
    for(std::size_t i=0;i<mesh.vertices.size();++i)normals.set(i,normals[i].normalized());
    Array arrays;arrays.resize(godot::Mesh::ARRAY_MAX);
    arrays[godot::Mesh::ARRAY_VERTEX]=positions;arrays[godot::Mesh::ARRAY_NORMAL]=normals;arrays[godot::Mesh::ARRAY_INDEX]=indices;
    Ref<ArrayMesh> out;out.instantiate();out->add_surface_from_arrays(godot::Mesh::PRIMITIVE_TRIANGLES,arrays);
    return out;
}
Dictionary BRDiagnosticMesh::describe() const{
    Dictionary out;out["loaded"]=bool(world_);out["production_admitted"]=false;
    if(!world_)return out;
    const auto& m=world_->mesh();
    PackedFloat64Array origin,bounds;
    for(double x:{m.origin.east,m.origin.north,m.origin.height})origin.append(x);
    for(double x:m.bounds)bounds.append(x);
    out["origin_east_north_height"]=origin;out["local_bounds"]=bounds;
    out["mesh_version"]=static_cast<int64_t>(m.version);
    out["vertices"]=static_cast<int64_t>(m.vertices.size());
    out["triangles"]=static_cast<int64_t>(m.triangles.size());
    return out;
}
Dictionary BRDiagnosticMesh::raycast(Vector3 o,Vector3 d) const{
    Dictionary out;out["valid"]=false;out["hit"]=false;
    if(!world_)return out;
    try{
        auto hit=world_->raycast({o.x,o.y,o.z},{d.x,d.y,d.z});
        out["valid"]=true;
        if(hit){
            out["hit"]=true;
            out["point"]=Vector3(hit->point.x,hit->point.y,hit->point.z);
            out["normal"]=Vector3(hit->normal.x,hit->normal.y,hit->normal.z);
            out["fraction"]=hit->fraction;
            out["triangle_index"]=static_cast<int64_t>(hit->triangle_index);
            out["source_key"]=static_cast<int64_t>(hit->source_key);
            out["material"]=static_cast<int64_t>(hit->material);
        }
    }catch(const std::exception& e){UtilityFunctions::push_error(String("Diagnostic ray rejected: ")+String(e.what()));}
    return out;
}
}

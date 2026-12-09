// SPDX-License-Identifier: GPL-3.0-only
#include <Jolt/Jolt.h>
#include <Jolt/Physics/PhysicsSystem.h>
#include <Jolt/Physics/Body/BodyCreationSettings.h>
#include <Jolt/Physics/Body/BodyLock.h>
#include <Jolt/Physics/Collision/NarrowPhaseQuery.h>
#include <Jolt/Physics/Collision/RayCast.h>
#include <Jolt/Physics/Collision/CastResult.h>
#include "jolt_mesh_shape.hpp"
#include "jolt_runtime.hpp"
#include "collection_world.hpp"
#include <set>
#include <algorithm>
namespace {
class Broad final:public JPH::BroadPhaseLayerInterface{
public:
    JPH::uint GetNumBroadPhaseLayers() const override{return 1;}
    JPH::BroadPhaseLayer GetBroadPhaseLayer(JPH::ObjectLayer) const override{return JPH::BroadPhaseLayer(0);}
#if defined(JPH_EXTERNAL_PROFILE) || defined(JPH_PROFILE_ENABLED)
    const char* GetBroadPhaseLayerName(JPH::BroadPhaseLayer) const override{return "collection";}
#endif
};
class Pair final:public JPH::ObjectLayerPairFilter{
public:bool ShouldCollide(JPH::ObjectLayer,JPH::ObjectLayer) const override{return false;}
};
class ObjectBroad final:public JPH::ObjectVsBroadPhaseLayerFilter{
public:bool ShouldCollide(JPH::ObjectLayer,JPH::BroadPhaseLayer) const override{return true;}
};
}
namespace br {
struct DiagnosticCollectionWorld::Impl{
    std::vector<CollectionPart> parts;
    Broad broad;Pair pair;ObjectBroad object_broad;
    JPH::PhysicsSystem system;
    std::vector<JPH::BodyID> bodies;
    explicit Impl(std::vector<CollectionPart> p):parts(std::move(p)){
        if(parts.empty()||parts.size()>collection_max_parts)throw std::invalid_argument("collection part budget");
        std::size_t nv=0,nt=0;
        std::set<std::string> ids;
        const auto origin=parts.front().mesh.origin;
        for(const auto& part:parts){
            const auto& m=part.mesh;
            validate_diagnostic_mesh(m);
            if(part.id.empty()||part.id.size()>100||!ids.insert(part.id).second||m.version!=1||
                m.origin.east!=origin.east||m.origin.north!=origin.north||m.origin.height!=origin.height)
                throw std::invalid_argument("collection identity or common origin mismatch");
            for(double x:m.bounds)if(std::abs(x)>10000.)throw std::invalid_argument("collection extent budget");
            nv+=m.vertices.size();nt+=m.triangles.size();
            if(nv>collection_max_vertices||nt>collection_max_triangles)throw std::invalid_argument("collection geometry budget");
        }
        if(nt==0)throw std::invalid_argument("empty collection");
        bodies.resize(parts.size());
        system.Init(256,0,512,512,broad,object_broad,pair);
        auto& bi=system.GetBodyInterface();
        try{
            for(std::size_t i=0;i<parts.size();++i){
                if(parts[i].mesh.triangles.empty())continue;
                const auto shape=make_canonical_static_shape(parts[i].mesh);
                JPH::BodyCreationSettings b(shape.GetPtr(),JPH::RVec3::sZero(),JPH::Quat::sIdentity(),JPH::EMotionType::Static,0);
                b.mFriction=0;
                bodies[i]=bi.CreateAndAddBody(b,JPH::EActivation::DontActivate);
                if(bodies[i].IsInvalid())throw std::runtime_error("collection body allocation failed");
            }
            system.OptimizeBroadPhase();
        }catch(...){clear();throw;}
    }
    void clear(){
        auto& bi=system.GetBodyInterface();
        for(auto id:bodies)if(!id.IsInvalid()){bi.RemoveBody(id);bi.DestroyBody(id);}
        bodies.clear();
    }
    ~Impl(){clear();}
};
DiagnosticCollectionWorld::DiagnosticCollectionWorld(std::vector<CollectionPart> parts){
    ensure_jolt_runtime();p_=std::make_unique<Impl>(std::move(parts));
}
DiagnosticCollectionWorld::~DiagnosticCollectionWorld()=default;
const std::vector<CollectionPart>& DiagnosticCollectionWorld::parts() const{return p_->parts;}
std::optional<CollectionHit> DiagnosticCollectionWorld::raycast(Vec3 o,Vec3 d) const{
    if(!o.finite()||!d.finite())throw std::invalid_argument("invalid collection ray");
    for(double x:{o.x,o.y,o.z,d.x,d.y,d.z})if(std::abs(x)>50000.)throw std::invalid_argument("collection ray budget");
    if(d.x*d.x+d.y*d.y+d.z*d.z<1e-12)throw std::invalid_argument("zero ray");
    JPH::RRayCast ray(JPH::RVec3(o.x,o.y,o.z),JPH::Vec3(static_cast<float>(d.x),static_cast<float>(d.y),static_cast<float>(d.z)));
    JPH::RayCastResult result;
    if(!p_->system.GetNarrowPhaseQuery().CastRay(ray,result))return std::nullopt;
    auto it=std::find(p_->bodies.begin(),p_->bodies.end(),result.mBodyID);
    if(it==p_->bodies.end()||result.mBodyID.IsInvalid()||!std::isfinite(result.mFraction)||result.mFraction<0||result.mFraction>1)
        throw std::runtime_error("unexpected collection ray result");
    const auto part=static_cast<std::size_t>(it-p_->bodies.begin());
    JPH::BodyLockRead lock(p_->system.GetBodyLockInterface(),result.mBodyID);
    if(!lock.Succeeded())throw std::runtime_error("collection lock failed");
    const auto& body=lock.GetBody();
    const auto point=ray.GetPointOnRay(result.mFraction);
    const auto normal=body.GetWorldSpaceSurfaceNormal(result.mSubShapeID2,point);
    const auto i=static_cast<const JPH::MeshShape*>(body.GetShape())->GetTriangleUserData(result.mSubShapeID2);
    const auto& triangles=p_->parts[part].mesh.triangles;
    if(i>=triangles.size())throw std::runtime_error("collection triangle mapping failed");
    const auto& t=triangles[i];
    return CollectionHit{part,{{point.GetX(),point.GetY(),point.GetZ()},{normal.GetX(),normal.GetY(),normal.GetZ()},result.mFraction,i,t.source_key,t.material}};
}
}

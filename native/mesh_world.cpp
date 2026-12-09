// SPDX-License-Identifier: GPL-3.0-only
#include <Jolt/Jolt.h>
#include <Jolt/Physics/PhysicsSystem.h>
#include <Jolt/Physics/Body/BodyCreationSettings.h>
#include <Jolt/Physics/Body/BodyLock.h>
#include <Jolt/Physics/Collision/Shape/MeshShape.h>
#include <Jolt/Physics/Collision/RayCast.h>
#include <Jolt/Physics/Collision/CastResult.h>
#include "jolt_runtime.hpp"
#include "mesh_world.hpp"
#include <cmath>
namespace {
class Broad final:public JPH::BroadPhaseLayerInterface {
public:
    JPH::uint GetNumBroadPhaseLayers() const override{return 1;}
    JPH::BroadPhaseLayer GetBroadPhaseLayer(JPH::ObjectLayer) const override{return JPH::BroadPhaseLayer(0);}
#if defined(JPH_EXTERNAL_PROFILE) || defined(JPH_PROFILE_ENABLED)
    const char* GetBroadPhaseLayerName(JPH::BroadPhaseLayer) const override{return "diagnostic";}
#endif
};
class Pair final:public JPH::ObjectLayerPairFilter {
public:bool ShouldCollide(JPH::ObjectLayer,JPH::ObjectLayer) const override{return false;}
};
class ObjectBroad final:public JPH::ObjectVsBroadPhaseLayerFilter{
public:bool ShouldCollide(JPH::ObjectLayer,JPH::BroadPhaseLayer) const override{return true;}
};
}
namespace br {
struct DiagnosticMeshWorld::Impl {
    WorldMesh mesh;
    Broad broad;
    Pair pair;
    ObjectBroad object_broad;
    JPH::PhysicsSystem system;
    JPH::BodyID surface;
    explicit Impl(WorldMesh m):mesh(std::move(m)){
        validate_diagnostic_mesh(mesh);
        if(mesh.triangles.empty())throw std::invalid_argument("empty diagnostic surface");
        // Limit local extents for the prototype, not a geographical admission.
        for(double x:mesh.bounds)if(std::abs(x)>100000.)throw std::invalid_argument("diagnostic local extent exceeds budget");
        system.Init(16,0,32,32,broad,object_broad,pair);
        JPH::VertexList vertices;
        JPH::IndexedTriangleList triangles;
        vertices.reserve(mesh.vertices.size());triangles.reserve(mesh.triangles.size());
        for(const auto& v:mesh.vertices)vertices.emplace_back(static_cast<float>(v.position.x),static_cast<float>(v.position.y),static_cast<float>(v.position.z));
        for(std::uint32_t i=0;i<mesh.triangles.size();++i){
            const auto& t=mesh.triangles[i];
            triangles.emplace_back(t.indices[0],t.indices[1],t.indices[2],0,i);
        }
        JPH::MeshShapeSettings settings(std::move(vertices),std::move(triangles));
        settings.mPerTriangleUserData=true;
        const auto shape=settings.Create();
        if(shape.HasError())throw std::runtime_error("Jolt diagnostic mesh creation failed");
        JPH::BodyCreationSettings body(shape.Get().GetPtr(),JPH::RVec3::sZero(),JPH::Quat::sIdentity(),JPH::EMotionType::Static,0);
        // No material/grip assumption is exposed to gameplay.
        body.mFriction=0;
        surface=system.GetBodyInterface().CreateAndAddBody(body,JPH::EActivation::DontActivate);
        if(surface.IsInvalid())throw std::runtime_error("diagnostic body allocation failed");
        system.OptimizeBroadPhase();
    }
    ~Impl(){
        if(!surface.IsInvalid()){
            auto& bi=system.GetBodyInterface();bi.RemoveBody(surface);bi.DestroyBody(surface);
        }
    }
};
DiagnosticMeshWorld::DiagnosticMeshWorld(WorldMesh mesh){
    ensure_jolt_runtime();
    p_=std::make_unique<Impl>(std::move(mesh));
}
DiagnosticMeshWorld::~DiagnosticMeshWorld()=default;
const WorldMesh& DiagnosticMeshWorld::mesh() const{return p_->mesh;}
std::optional<MeshHit> DiagnosticMeshWorld::raycast(Vec3 o,Vec3 d) const{
    if(!o.finite()||!d.finite())throw std::invalid_argument("nonfinite ray");
    for(double x:{o.x,o.y,o.z,d.x,d.y,d.z})if(std::abs(x)>200000.)throw std::invalid_argument("ray exceeds diagnostic budget");
    if(d.x*d.x+d.y*d.y+d.z*d.z<1e-12)throw std::invalid_argument("zero ray");
    JPH::RRayCast ray(JPH::RVec3(o.x,o.y,o.z),JPH::Vec3(static_cast<float>(d.x),static_cast<float>(d.y),static_cast<float>(d.z)));
    JPH::RayCastResult result;
    if(!p_->system.GetNarrowPhaseQuery().CastRay(ray,result))return std::nullopt;
    if(result.mBodyID!=p_->surface||!std::isfinite(result.mFraction)||result.mFraction<0||result.mFraction>1)
        throw std::runtime_error("unexpected diagnostic ray result");
    JPH::BodyLockRead lock(p_->system.GetBodyLockInterface(),result.mBodyID);
    if(!lock.Succeeded())throw std::runtime_error("diagnostic body lock failed");
    const auto& body=lock.GetBody();
    const auto point=ray.GetPointOnRay(result.mFraction);
    const auto normal=body.GetWorldSpaceSurfaceNormal(result.mSubShapeID2,point);
    const auto* shape=static_cast<const JPH::MeshShape*>(body.GetShape());
    const auto i=shape->GetTriangleUserData(result.mSubShapeID2);
    if(i>=p_->mesh.triangles.size())throw std::runtime_error("source triangle mapping failed");
    const auto& t=p_->mesh.triangles[i];
    return MeshHit{{point.GetX(),point.GetY(),point.GetZ()},{normal.GetX(),normal.GetY(),normal.GetZ()},result.mFraction,i,t.source_key,t.material};
}
}

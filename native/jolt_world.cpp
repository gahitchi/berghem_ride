// SPDX-License-Identifier: GPL-3.0-only
#include <Jolt/Jolt.h>
#include <Jolt/RegisterTypes.h>
#include <Jolt/Core/Factory.h>
#include <Jolt/Core/TempAllocator.h>
#include <Jolt/Core/JobSystemThreadPool.h>
#include <Jolt/Physics/PhysicsSettings.h>
#include <Jolt/Physics/PhysicsSystem.h>
#include <Jolt/Physics/Body/BodyCreationSettings.h>
#include <Jolt/Physics/Collision/Shape/BoxShape.h>
#include <Jolt/Physics/Collision/Shape/SphereShape.h>
#include "jolt_world.hpp"
#include "fixture_geometry.hpp"
namespace {
using namespace JPH;
struct Runtime {
    Runtime(){RegisterDefaultAllocator(); Factory::sInstance=new Factory(); RegisterTypes();}
    ~Runtime(){UnregisterTypes();delete Factory::sInstance;Factory::sInstance=nullptr;}
};
Runtime& runtime(){static Runtime instance;return instance;}
constexpr ObjectLayer ground=0, moving=1;
constexpr BroadPhaseLayer bp_ground(0),bp_moving(1);
class Broad final:public BroadPhaseLayerInterface {
public:
    uint GetNumBroadPhaseLayers() const override{return 2;}
    BroadPhaseLayer GetBroadPhaseLayer(ObjectLayer l) const override{return l==ground?bp_ground:bp_moving;}
#if defined(JPH_EXTERNAL_PROFILE) || defined(JPH_PROFILE_ENABLED)
    const char* GetBroadPhaseLayerName(BroadPhaseLayer l) const override{return l==bp_ground?"ground":"moving";}
#endif
};
class Pair final:public ObjectLayerPairFilter {
public: bool ShouldCollide(ObjectLayer a,ObjectLayer b) const override{return a==moving||b==moving;}
};
class ObjectBroad final:public ObjectVsBroadPhaseLayerFilter{
public: bool ShouldCollide(ObjectLayer a,BroadPhaseLayer b) const override{return a==moving||b==bp_moving;}
};
}
namespace br {
struct JoltWorld::Impl {
    Clock clock;
    Runtime& rt;
    Broad broad;
    Pair pair;
    ObjectBroad object_broad;
    JPH::TempAllocatorImpl temp{8*1024*1024};
    JPH::JobSystemThreadPool jobs{JPH::cMaxPhysicsJobs,JPH::cMaxPhysicsBarriers,1};
    JPH::PhysicsSystem system;
    JPH::BodyID floor,body;
    explicit Impl(unsigned hz):clock(hz),rt(runtime()){
        using namespace JPH;
        system.Init(64,0,128,128,broad,object_broad,pair);
        system.SetGravity(JPH::Vec3(0,-9.81f,0));
        auto& bi=system.GetBodyInterface();
        BodyCreationSettings f(new BoxShape(JPH::Vec3(fixture::floor_half_extent.x,fixture::floor_half_extent.y,fixture::floor_half_extent.z)),RVec3(fixture::floor_center.x,fixture::floor_center.y,fixture::floor_center.z),Quat::sIdentity(),EMotionType::Static,ground);
        floor=bi.CreateAndAddBody(f,EActivation::DontActivate);
        if(floor.IsInvalid())throw std::runtime_error("floor allocation failed");
        BodyCreationSettings b(new SphereShape(static_cast<float>(fixture::sphere_radius)),RVec3(fixture::sphere_initial.x,fixture::sphere_initial.y,fixture::sphere_initial.z),Quat::sIdentity(),EMotionType::Dynamic,moving);
        b.mLinearDamping=0; b.mAngularDamping=0; b.mRestitution=0;
        body=bi.CreateAndAddBody(b,EActivation::Activate);
        if(body.IsInvalid()){bi.RemoveBody(floor);bi.DestroyBody(floor);throw std::runtime_error("body allocation failed");}
        system.OptimizeBroadPhase();
    }
    ~Impl(){
        auto& bi=system.GetBodyInterface();
        bi.RemoveBody(body);bi.DestroyBody(body);
        bi.RemoveBody(floor);bi.DestroyBody(floor);
    }
};
JoltWorld::JoltWorld(unsigned hz):p_(std::make_unique<Impl>(hz)){}
JoltWorld::~JoltWorld()=default;
void JoltWorld::step(const InputFrame& in){
    in.validate();
    if(in.tick!=p_->clock.tick())throw std::invalid_argument("out-of-order input");
    if(in.steer!=0||in.throttle!=0||in.front_brake!=0||in.rear_brake!=0||in.clutch!=0||in.shift!=0)
        throw std::invalid_argument("fixture has no motorcycle actuator");
    const auto error=p_->system.Update(static_cast<float>(p_->clock.dt()),1,&p_->temp,&p_->jobs);
    if(error!=JPH::EPhysicsUpdateError::None)throw std::runtime_error("Jolt update failed");
    p_->clock.advance();
}
Snapshot JoltWorld::snapshot() const{
    const auto& bi=p_->system.GetBodyInterface();
    const auto x=bi.GetPosition(p_->body);
    const auto v=bi.GetLinearVelocity(p_->body);
    return {p_->clock.tick(),{}, {x.GetX(),x.GetY(),x.GetZ()}, {v.GetX(),v.GetY(),v.GetZ()}};
}
}

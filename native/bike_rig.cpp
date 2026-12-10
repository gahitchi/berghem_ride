// SPDX-License-Identifier: GPL-3.0-only
#include <Jolt/Jolt.h>
#include <Jolt/Core/TempAllocator.h>
#include <Jolt/Core/JobSystemThreadPool.h>
#include <Jolt/Physics/PhysicsSystem.h>
#include <Jolt/Physics/Body/BodyCreationSettings.h>
#include <Jolt/Physics/Body/Body.h>
#include <Jolt/Physics/Collision/NarrowPhaseQuery.h>
#include <Jolt/Physics/Collision/Shape/BoxShape.h>
#include <Jolt/Physics/Collision/Shape/CylinderShape.h>
#include <Jolt/Physics/Constraints/HingeConstraint.h>
#include <Jolt/Physics/Constraints/SliderConstraint.h>
#include <Jolt/Physics/Collision/RayCast.h>
#include <Jolt/Physics/Collision/CastResult.h>
#include <Jolt/Physics/Collision/ContactListener.h>
#include <atomic>
#include "jolt_runtime.hpp"
#include "jolt_mesh_shape.hpp"
#include "bike_rig.hpp"
#include "tire_mesh_support.hpp"
#include <algorithm>
#include <numbers>
namespace {
using namespace JPH;
constexpr ObjectLayer ground_layer=0,rig_layer=1,custom_wheel_layer=2;
constexpr std::array<float,br::rig_max_body_count> masses{120,8,7,9,10,12,25,50,1,6,2,1,1,6,2,1};
constexpr float wheel_radius=static_cast<float>(br::rig_wheel_radius),wheel_half_width=static_cast<float>(br::rig_wheel_half_width);
constexpr float rake=25.f*std::numbers::pi_v<float>/180.f;
constexpr float steer_limit=35.f*std::numbers::pi_v<float>/180.f;
constexpr float swing_limit=.22f;
constexpr float gravity=9.81f;
constexpr float friction=.65f; // synthetic primitive contact, NOT measured tire grip
constexpr std::size_t id(br::RigPart p){return static_cast<std::size_t>(p);}
class Broad final:public BroadPhaseLayerInterface{
public:
    uint GetNumBroadPhaseLayers() const override{return 3;}
    BroadPhaseLayer GetBroadPhaseLayer(ObjectLayer l) const override{return BroadPhaseLayer(static_cast<uint8>(l));}
#if defined(JPH_EXTERNAL_PROFILE) || defined(JPH_PROFILE_ENABLED)
    const char* GetBroadPhaseLayerName(BroadPhaseLayer l) const override{return l==BroadPhaseLayer(0)?"ground":l==BroadPhaseLayer(1)?"rig":"custom_wheel";}
#endif
};
class Pair final:public ObjectLayerPairFilter{
public:bool ShouldCollide(ObjectLayer a,ObjectLayer b) const override{return (a==ground_layer&&b==rig_layer)||(a==rig_layer&&b==ground_layer);}
};
class ObjectBroad final:public ObjectVsBroadPhaseLayerFilter{
public:bool ShouldCollide(ObjectLayer a,BroadPhaseLayer b) const override{return (a==ground_layer&&b==BroadPhaseLayer(1))||(a==rig_layer&&b==BroadPhaseLayer(0));}
};
br::Vec3 vector(Vec3Arg v){return {v.GetX(),v.GetY(),v.GetZ()};}
br::Vec3 position(RVec3Arg v){return {v.GetX(),v.GetY(),v.GetZ()};}
// Record solver contact candidates during Update only. Speculative contacts
// and zero-impulse manifolds may be reported; this is not a load measurement.
class BootContacts final:public ContactListener{
public:
    BodyID ground;
    std::array<BodyID,2> boots{};
    std::array<std::atomic<bool>,2> found{};
    void reset(){for(auto& x:found)x.store(false,std::memory_order_relaxed);}
    void note(const Body& a,const Body& b){
        for(std::size_t i=0;i<boots.size();++i)
            if((a.GetID()==ground&&b.GetID()==boots[i])||(b.GetID()==ground&&a.GetID()==boots[i]))
                found[i].store(true,std::memory_order_relaxed);
    }
    void OnContactAdded(const Body& a,const Body& b,const ContactManifold&,ContactSettings&) override{note(a,b);}
    void OnContactPersisted(const Body& a,const Body& b,const ContactManifold&,ContactSettings&) override{note(a,b);}
};
struct Spring{
    BodyID a,b;
    Vec3 local_a,local_b;
    float rest,k,c;
};
}
namespace br {
struct SyntheticBikeRig::Impl{
    WorldMesh ground;
    Clock clock{240};
    Broad broad;
    Pair pair;
    ObjectBroad object_broad;
    JPH::TempAllocatorImpl temp{16*1024*1024};
    JPH::JobSystemThreadPool jobs{JPH::cMaxPhysicsJobs,JPH::cMaxPhysicsBarriers,1};
    BootContacts boot_contacts;
    JPH::PhysicsSystem system;
    std::vector<JPH::BodyID> owned;
    std::array<JPH::Body*,rig_max_body_count> bodies{};
    std::size_t body_count{rig_body_count};
    std::vector<JPH::Ref<JPH::Constraint>> joints;
    JPH::HingeConstraint* steering{};
    JPH::SliderConstraint* fork{};
    JPH::HingeConstraint* swing{};
    JPH::HingeConstraint* front_hinge{};
    JPH::HingeConstraint* rear_hinge{};
    bool rider_body_enabled{},posture_evaluated{};
    RiderPosture posture_last;
    bool rider_feet_enabled{},feet_evaluated{};
    std::array<FootState,2> feet_last{};
    struct LegJoint {RigPart parent{},child{};JPH::Vec3 axis_local,ref_parent,ref_child;double initial{};};
    std::array<std::array<LegJoint,4>,2> leg_joints{};
    float part_mass(std::size_t i) const{
        if(rider_feet_enabled&&i==id(RigPart::pelvis))return 15;
        if(rider_feet_enabled&&i==id(RigPart::torso))return 40;
        return masses[i];
    }
    RigActuation actuation{};
    bool balance_enabled{},balance_evaluated{};
    BalanceParameters balance_parameters;
    BalanceResult balance_last;
    bool drivetrain_enabled{},drivetrain_evaluated{};
    DriveParameters drivetrain_parameters;
    DriveState drivetrain_state;
    DriveResult drivetrain_last;
    RigContactMode mode;
    std::uint32_t station;
    std::unique_ptr<FiniteTireSupport> tire_support;
    TireParameters tire_parameters{};
    std::array<TireMemory,2> tire_memory{};
    std::array<RigTireTelemetry,2> tires{};
    Spring front{},rear{};
    bool faulted{};
    explicit Impl(WorldMesh m,RigInit init):ground(std::move(m)),mode(init.contact_mode),station(init.station){
        drivetrain_enabled=init.drivetrain_enabled;
        balance_enabled=init.rider_balance;
        rider_body_enabled=init.rider_body;
        rider_feet_enabled=init.rider_feet;
        if(rider_feet_enabled&&!rider_body_enabled)throw std::invalid_argument("feet require rider body");
        body_count=rider_feet_enabled?rig_max_body_count:(rider_body_enabled?rig_rider_body_count:rig_body_count);
        if(balance_enabled&&mode!=RigContactMode::rounded_tread)
            throw std::invalid_argument("rider balance requires rounded tread contact telemetry");
        if(init.cold_start&&!drivetrain_enabled)throw std::invalid_argument("cold start requires drivetrain");
        drivetrain_state.engine_rad_s=init.cold_start?0:drivetrain_parameters.idle_rad_s;
        drivetrain_state.firing=!init.cold_start;
        using namespace JPH;
        validate_diagnostic_mesh(ground);
        if(ground.version!=2||ground.origin.east!=0||ground.origin.north!=0||ground.origin.height!=0)
            throw std::invalid_argument("synthetic v2 local ground required");
        // Flat station accepts the existing reference; all other station poses
        // are fixed explicitly below, never inferred from geographic data.
        if(!init.ground_reference.finite()||init.ground_reference.x<2||init.ground_reference.x>110||
           init.ground_reference.y!=0||std::abs(init.ground_reference.z)>4||
           !std::isfinite(init.initial_speed_m_s)||init.initial_speed_m_s<0||init.initial_speed_m_s>20)
            throw std::invalid_argument("invalid rig spawn/speed");
        if(!tread_station(station)||(station!=1&&mode!=RigContactMode::rounded_tread))
            throw std::invalid_argument("station requires supported rounded tread mode");
        if(station!=1&&(init.ground_reference.x!=10||init.ground_reference.y!=0||init.ground_reference.z!=0))
            throw std::invalid_argument("nonflat station uses its fixed spawn");
        if(mode!=RigContactMode::primitive&&mode!=RigContactMode::rounded_tread)
            throw std::invalid_argument("invalid contact ownership mode");
        if(mode==RigContactMode::rounded_tread){
            tire_parameters=synthetic_tire_parameters();
            tire_support=std::make_unique<FiniteTireSupport>(ground,station);
        }
        owned.reserve(body_count+1);joints.reserve(rider_feet_enabled?15:(rider_body_enabled?7:5));
        system.Init(64,0,512,512,broad,object_broad,pair);
        system.SetGravity(JPH::Vec3(0,-gravity,0));
        auto& bi=system.GetBodyInterface();
        try{
            auto shape=make_canonical_static_shape(ground);
            BodyCreationSettings surface(shape.GetPtr(),RVec3::sZero(),Quat::sIdentity(),EMotionType::Static,ground_layer);
            surface.mFriction=friction;surface.mRestitution=0;
            const auto gid=bi.CreateAndAddBody(surface,EActivation::DontActivate);
            if(gid.IsInvalid())throw std::runtime_error("ground body allocation failed");
            owned.push_back(gid);
            system.OptimizeBroadPhase();
            // Explicit spawn frame: x along surface, y surface normal, z right.
            // Fixed slope spawns lie on constant-grade interior, not a kink.
            RVec3 offset(init.ground_reference.x,0,init.ground_reference.z);
            Quat frame=Quat::sIdentity();
            if(station==2)offset=RVec3(35,0,20);
            else if(station>=3&&station<=5){
                const double grade=.05*(station-2);
                offset=RVec3(20,10*grade,90+14*(station-3));
                frame=Quat::sRotation(JPH::Vec3::sAxisZ(),static_cast<float>(std::atan(grade)));
            }else if(station==6){
                offset=RVec3(10,0,140);
                frame=Quat::sRotation(JPH::Vec3::sAxisX(),-10.f*std::numbers::pi_v<float>/180.f);
            }else if(station==7)offset=RVec3(10,0,158);
            else if(station==10)offset=RVec3(10,0,194);
            const auto wp=[&](double x,double y,double z=0.){
                return offset+RVec3(frame*JPH::Vec3(static_cast<float>(x),static_cast<float>(y),static_cast<float>(z)));
            };
            const auto up=frame*JPH::Vec3::sAxisY();
            const auto right=frame*JPH::Vec3::sAxisZ();
            const auto forward=frame*JPH::Vec3::sAxisX();
            for(double dx:{0.,1.4}){
                const auto reference=wp(dx,0);
                RRayCast ray(reference+RVec3(up),-2.f*up);
                RayCastResult hit;
                if(!system.GetNarrowPhaseQuery().CastRay(ray,hit)||hit.mBodyID!=gid||
                   (ray.GetPointOnRay(hit.mFraction)-reference).Length()>.001)
                    throw std::invalid_argument("station support missing at spawn");
                const auto source_triangle=static_cast<const MeshShape*>(shape.GetPtr())->GetTriangleUserData(hit.mSubShapeID2);
                if(source_triangle>=ground.triangles.size()||!station_contains(station,ground.triangles[source_triangle].source_key))
                    throw std::invalid_argument("spawn not on designated station");
            }
            const JPH::Vec3 axis=frame*JPH::Vec3(-std::sin(rake),std::cos(rake),0);
            const JPH::Vec3 normal=frame*JPH::Vec3(std::cos(rake),std::sin(rake),0);
            const auto front_axle=wp(1.4,.31),rear_axle=wp(0,.31);
            const auto head=front_axle+RVec3(axis*.82f);
            const auto arm_pivot=wp(.44,.49);
            const auto upper_center=front_axle+RVec3(axis*.61f);
            const auto lower_center=front_axle+RVec3(axis*.22f);
            const auto arm_center=wp(.22,.40);
            const auto fork_q=frame*Quat::sRotation(JPH::Vec3::sAxisZ(),rake);
            const auto arm_q=frame*Quat::sRotation(JPH::Vec3::sAxisZ(),std::atan2(.18f,.44f));
            const auto wheel_q=frame*Quat::sRotation(JPH::Vec3::sAxisX(),std::numbers::pi_v<float>/2);
            const auto box_shape=[](RigPart part){
                const auto p=rig_box_half_extents[id(part)];
                return new BoxShape(JPH::Vec3(static_cast<float>(p.x),static_cast<float>(p.y),static_cast<float>(p.z)));
            };
            add(RigPart::chassis,box_shape(RigPart::chassis),wp(.70,.80),frame);
            add(RigPart::steering_head,box_shape(RigPart::steering_head),upper_center,fork_q);
            add(RigPart::fork_lower,box_shape(RigPart::fork_lower),lower_center,fork_q);
            add(RigPart::swingarm,box_shape(RigPart::swingarm),arm_center,arm_q);
            add(RigPart::front_wheel,new CylinderShape(wheel_half_width,wheel_radius,.015f),front_axle,wheel_q);
            add(RigPart::rear_wheel,new CylinderShape(wheel_half_width,wheel_radius,.015f),rear_axle,wheel_q);
            steering=hinge(RigPart::chassis,RigPart::steering_head,head,axis,normal,-steer_limit,steer_limit);
            SliderConstraintSettings fs;
            fs.mPoint1=fs.mPoint2=front_axle;
            fs.mSliderAxis1=fs.mSliderAxis2=axis;
            fs.mNormalAxis1=fs.mNormalAxis2=normal;
            fs.mLimitsMin=-.04f;fs.mLimitsMax=.10f;
            fork=static_cast<SliderConstraint*>(fs.Create(*bodies[id(RigPart::steering_head)],*bodies[id(RigPart::fork_lower)]));
            attach(fork);
            swing=hinge(RigPart::chassis,RigPart::swingarm,arm_pivot,right,up,-swing_limit,swing_limit);
            front_hinge=hinge(RigPart::fork_lower,RigPart::front_wheel,front_axle,right,up,-JPH_PI,JPH_PI);
            rear_hinge=hinge(RigPart::swingarm,RigPart::rear_wheel,rear_axle,right,up,-JPH_PI,JPH_PI);
            // Equal and opposite spring/damper forces at body-local anchors.
            // Rest lengths include explicit synthetic preload.
            front=make_spring(RigPart::steering_head,RigPart::fork_lower,
                front_axle+RVec3(axis*.62f),front_axle+RVec3(axis*.20f),.45f,17000.f,1400.f);
            rear=make_spring(RigPart::chassis,RigPart::swingarm,wp(.36,.79),wp(.16,.38),.49f,35000.f,1800.f);
            if(rider_body_enabled){
                const auto rider_shape=[](std::size_t i){
                    const auto p=rider_box_half_extents[i];
                    return new BoxShape(JPH::Vec3(static_cast<float>(p.x),static_cast<float>(p.y),static_cast<float>(p.z)));
                };
                add(RigPart::pelvis,rider_shape(0),wp(.62,1.04),frame);
                add(RigPart::torso,rider_shape(1),wp(.62,1.34),frame);
                // Positive roll = left lean (-X), positive pitch = forward (-Z).
                hinge(RigPart::chassis,RigPart::pelvis,wp(.62,.98),-forward,up,
                    -static_cast<float>(rider_roll_axis.joint_limit_rad),static_cast<float>(rider_roll_axis.joint_limit_rad));
                hinge(RigPart::pelvis,RigPart::torso,wp(.62,1.13),-right,up,
                    -static_cast<float>(rider_pitch_axis.joint_limit_rad),static_cast<float>(rider_pitch_axis.joint_limit_rad));
            }
            if(rider_feet_enabled){
                const bool down=init.initial_speed_m_s<=.1;
                for(std::size_t side=0;side<2;++side){
                    const auto first=id(RigPart::left_hip)+side*4;
                    const auto hip=static_cast<RigPart>(first),thigh=static_cast<RigPart>(first+1);
                    const auto shin=static_cast<RigPart>(first+2),boot=static_cast<RigPart>(first+3);
                    const auto initial=[&](std::size_t j){return static_cast<float>(down?foot_joint_specs[j].down:foot_joint_specs[j].stowed);};
                    const float outward=side==0?1.f:-1.f;
                    const auto roll_local=JPH::Vec3::sAxisX()*outward;
                    const auto pitch_local=JPH::Vec3::sAxisZ();
                    const auto hip_q=frame*Quat::sRotation(roll_local,initial(0));
                    const auto thigh_q=hip_q*Quat::sRotation(pitch_local,initial(1));
                    const auto shin_q=thigh_q*Quat::sRotation(pitch_local,initial(2));
                    const auto boot_q=shin_q*Quat::sRotation(pitch_local,initial(3));
                    const auto hip_p=wp(.62,1.015,side==0?-.16:.16);
                    const auto knee_p=hip_p+RVec3(thigh_q*JPH::Vec3(0,-.46f,0));
                    const auto ankle_p=knee_p+RVec3(shin_q*JPH::Vec3(0,-.48f,0));
                    const auto shape_leg=[](std::size_t j){
                        const auto e=leg_box_half_extents[j];
                        return new BoxShape(JPH::Vec3(static_cast<float>(e.x),static_cast<float>(e.y),static_cast<float>(e.z)));
                    };
                    add(hip,shape_leg(0),hip_p,hip_q);
                    add(thigh,shape_leg(1),hip_p+RVec3(thigh_q*JPH::Vec3(0,-.23f,0)),thigh_q);
                    add(shin,shape_leg(2),knee_p+RVec3(shin_q*JPH::Vec3(0,-.24f,0)),shin_q);
                    add(boot,shape_leg(3),ankle_p+RVec3(boot_q*JPH::Vec3(.055f,-.035f,0)),boot_q);
                    const auto link=[&](std::size_t j,RigPart parent,RigPart child,RVec3Arg pivot,Vec3Arg axis,Vec3Arg normal){
                        const auto& spec=foot_joint_specs[j];
                        const double init_angle=initial(j);
                        hinge(parent,child,pivot,axis,normal,static_cast<float>(spec.minimum-init_angle),static_cast<float>(spec.maximum-init_angle));
                        const auto qp=bi.GetRotation(bodies[id(parent)]->GetID()),qc=bi.GetRotation(bodies[id(child)]->GetID());
                        leg_joints[side][j]={parent,child,qp.Conjugated()*axis,qp.Conjugated()*normal,qc.Conjugated()*normal,init_angle};
                    };
                    link(0,RigPart::pelvis,hip,hip_p,frame*roll_local,up);
                    link(1,hip,thigh,hip_p,hip_q*pitch_local,hip_q*JPH::Vec3::sAxisY());
                    link(2,thigh,shin,knee_p,thigh_q*pitch_local,thigh_q*JPH::Vec3::sAxisY());
                    link(3,shin,boot,ankle_p,shin_q*pitch_local,shin_q*JPH::Vec3::sAxisY());
                    feet_last[side].gate.deployment=down?1.:0.;
                    boot_contacts.boots[side]=bodies[id(boot)]->GetID();
                }
                boot_contacts.ground=gid;
                boot_contacts.reset();
                system.SetContactListener(&boot_contacts);
            }
            for(std::size_t i=0;i<body_count;++i){
                const bool wheel=i==id(RigPart::front_wheel)||i==id(RigPart::rear_wheel);
                bi.SetLinearAndAngularVelocity(bodies[i]->GetID(),forward*static_cast<float>(init.initial_speed_m_s),
                    right*(wheel?-static_cast<float>(init.initial_speed_m_s)/wheel_radius:0.f));
            }
            system.OptimizeBroadPhase();
        }catch(...){clear();throw;}
    }
    ~Impl(){clear();}
    void clear(){
        if(rider_feet_enabled)system.SetContactListener(nullptr);
        for(auto it=joints.rbegin();it!=joints.rend();++it)system.RemoveConstraint(it->GetPtr());
        joints.clear();
        auto& bi=system.GetBodyInterface();
        for(auto it=owned.rbegin();it!=owned.rend();++it){bi.RemoveBody(*it);bi.DestroyBody(*it);}
        owned.clear();
    }
    void add(RigPart part,JPH::Shape* shape,JPH::RVec3Arg p,JPH::QuatArg q){
        using namespace JPH;
        const auto i=id(part);
        const JPH::Ref<JPH::Shape> owned_shape(shape);
        const bool wheel=part==RigPart::front_wheel||part==RigPart::rear_wheel;
        const auto layer=wheel&&mode==RigContactMode::rounded_tread?custom_wheel_layer:rig_layer;
        BodyCreationSettings settings(owned_shape.GetPtr(),p,q,EMotionType::Dynamic,layer);
        settings.mOverrideMassProperties=EOverrideMassProperties::CalculateInertia;
        settings.mMassPropertiesOverride.mMass=part_mass(i);
        settings.mLinearDamping=0;settings.mAngularDamping=0;
        settings.mFriction=layer==custom_wheel_layer?0:friction;settings.mRestitution=0;
        settings.mMotionQuality=EMotionQuality::LinearCast;
        settings.mAllowSleeping=false;
        auto& bi=system.GetBodyInterface();
        auto* body=bi.CreateBody(settings);
        if(!body)throw std::runtime_error("rig body allocation failed");
        bi.AddBody(body->GetID(),EActivation::Activate);
        owned.push_back(body->GetID());bodies[i]=body;
    }
    void attach(JPH::Constraint* c){
        if(!c)throw std::runtime_error("joint allocation failed");
        joints.emplace_back(c);
        system.AddConstraint(c);
    }
    JPH::HingeConstraint* hinge(RigPart a,RigPart b,JPH::RVec3Arg p,JPH::Vec3Arg axis,JPH::Vec3Arg normal,float lo,float hi){
        using namespace JPH;
        HingeConstraintSettings h;
        h.mPoint1=h.mPoint2=p;h.mHingeAxis1=h.mHingeAxis2=axis;
        h.mNormalAxis1=h.mNormalAxis2=normal;h.mLimitsMin=lo;h.mLimitsMax=hi;
        auto* c=static_cast<HingeConstraint*>(h.Create(*bodies[id(a)],*bodies[id(b)]));
        attach(c);return c;
    }
    Spring make_spring(RigPart a,RigPart b,JPH::RVec3Arg pa,JPH::RVec3Arg pb,float rest,float k,float c){
        auto& bi=system.GetBodyInterface();
        auto ai=bodies[id(a)]->GetID(),bj=bodies[id(b)]->GetID();
        return {ai,bj,bi.GetRotation(ai).Conjugated()*JPH::Vec3(pa-bi.GetCenterOfMassPosition(ai)),
            bi.GetRotation(bj).Conjugated()*JPH::Vec3(pb-bi.GetCenterOfMassPosition(bj)),rest,k,c};
    }
    struct SpringEval{RigSpringState state;JPH::RVec3 a,b;JPH::Vec3 force_b;};
    SpringEval evaluate(const Spring& s) const{
        const auto& bi=system.GetBodyInterface();
        const auto a=bi.GetCenterOfMassPosition(s.a)+JPH::RVec3(bi.GetRotation(s.a)*s.local_a);
        const auto b=bi.GetCenterOfMassPosition(s.b)+JPH::RVec3(bi.GetRotation(s.b)*s.local_b);
        const JPH::Vec3 delta(b-a);
        const float length=delta.Length();
        if(!std::isfinite(length)||length<1e-5f)throw std::runtime_error("invalid suspension length");
        const auto axis=delta/length;
        const float rate=(bi.GetPointVelocity(s.b,b)-bi.GetPointVelocity(s.a,a)).Dot(axis);
        const float displacement=s.rest-length;
        const float force=s.k*displacement-s.c*rate;
        if(!std::isfinite(force)||std::abs(force)>100000.f)throw std::runtime_error("suspension force outside rig budget");
        return {{length,rate,force,.5*s.k*displacement*displacement},a,b,axis*force};
    }
    void apply(const Spring& s,const SpringEval& e){
        auto& bi=system.GetBodyInterface();
        bi.AddForce(s.a,-e.force_b,e.a);bi.AddForce(s.b,e.force_b,e.b);
    }
    BalanceResult rider_command(const RigControl& input,const std::array<RigTireTelemetry,2>& contact) const{
        const auto& bi=system.GetBodyInterface();
        const auto chassis=bodies[id(RigPart::chassis)]->GetID(),head=bodies[id(RigPart::steering_head)]->GetID();
        const auto q=bi.GetRotation(chassis),qh=bi.GetRotation(head);
        const auto forward=q*JPH::Vec3::sAxisX(),up=q*JPH::Vec3::sAxisY(),right=q*JPH::Vec3::sAxisZ();
        const auto axis=q*JPH::Vec3(-std::sin(rake),std::cos(rake),0);
        const auto neutral=q*JPH::Vec3(std::cos(rake),std::sin(rake),0);
        // Head local +X is the normal reference at zero steer. Compute
        // physical signed angle independently of the hinge reporting convention.
        const auto head_normal=qh*JPH::Vec3::sAxisX();
        const double angle=std::atan2(-head_normal.Dot(right),head_normal.Dot(neutral));
        const auto omega=bi.GetAngularVelocity(chassis);
        const auto velocity=bi.GetLinearVelocity(chassis);
        const double horizontal=std::hypot(forward.GetX(),forward.GetZ());
        BalanceInput observation;
        observation.turn=input.steer;
        observation.speed_m_s=horizontal>.1?(velocity.GetX()*forward.GetX()+velocity.GetZ()*forward.GetZ())/horizontal:0;
        observation.lean_rad=std::atan2(right.GetY(),up.GetY());
        observation.roll_rate_rad_s=-omega.Dot(forward);
        observation.steer_rad=angle;
        observation.steer_rate_rad_s=(bi.GetAngularVelocity(head)-omega).Dot(axis);
        observation.upright_frame=horizontal>.5&&up.GetY()>0;
        observation.both_loaded=contact[0].evaluated&&contact[1].evaluated&&contact[0].result.contact&&contact[1].result.contact;
        return evaluate_balance(balance_parameters,observation);
    }
    struct PostureCommand {RiderPosture telemetry;JPH::Vec3 roll_axis,pitch_axis;};
    PostureCommand observe_posture(const RigControl& input) const{
        const auto& bi=system.GetBodyInterface();
        const auto chassis=bodies[id(RigPart::chassis)]->GetID();
        const auto pelvis=bodies[id(RigPart::pelvis)]->GetID();
        const auto torso=bodies[id(RigPart::torso)]->GetID();
        const auto qc=bi.GetRotation(chassis),qp=bi.GetRotation(pelvis),qt=bi.GetRotation(torso);
        const auto up_c=qc*JPH::Vec3::sAxisY(),up_p=qp*JPH::Vec3::sAxisY(),up_t=qt*JPH::Vec3::sAxisY();
        const auto roll_axis=-(qc*JPH::Vec3::sAxisX()),pitch_axis=-(qp*JPH::Vec3::sAxisZ());
        const double roll=std::atan2(-up_p.Dot(qc*JPH::Vec3::sAxisZ()),up_p.Dot(up_c));
        const double pitch=std::atan2(up_t.Dot(qp*JPH::Vec3::sAxisX()),up_t.Dot(up_p));
        const double roll_rate=(bi.GetAngularVelocity(pelvis)-bi.GetAngularVelocity(chassis)).Dot(roll_axis);
        const double pitch_rate=(bi.GetAngularVelocity(torso)-bi.GetAngularVelocity(pelvis)).Dot(pitch_axis);
        return {{evaluate_posture(rider_roll_axis,input.rider_left,roll,roll_rate),
                 evaluate_posture(rider_pitch_axis,input.rider_forward,pitch,pitch_rate)},roll_axis,pitch_axis};
    }
    void apply_posture(const PostureCommand& p){
        auto& bi=system.GetBodyInterface();
        const auto chassis=bodies[id(RigPart::chassis)]->GetID();
        const auto pelvis=bodies[id(RigPart::pelvis)]->GetID();
        const auto torso=bodies[id(RigPart::torso)]->GetID();
        const auto roll=p.roll_axis*static_cast<float>(p.telemetry.roll.torque_nm);
        const auto pitch=p.pitch_axis*static_cast<float>(p.telemetry.pitch.torque_nm);
        // Internal joint couples only; no external upright torque.
        bi.AddTorque(chassis,-roll);bi.AddTorque(pelvis,roll-pitch);bi.AddTorque(torso,pitch);
    }
    struct FeetCommand{
        std::array<FootState,2> telemetry{};
        std::array<std::array<JPH::Vec3,4>,2> axes{};
    };
    FeetCommand observe_feet(const RigControl& input) const{
        const auto& bi=system.GetBodyInterface();
        const auto chassis=bodies[id(RigPart::chassis)]->GetID();
        const auto q=bi.GetRotation(chassis);
        const auto v=bi.GetLinearVelocity(chassis);
        const double speed=v.Length();
        const bool upright=(q*JPH::Vec3::sAxisY()).GetY()>.65f;
        FeetCommand out;
        for(std::size_t side=0;side<2;++side){
            auto& foot=out.telemetry[side];
            foot.gate=advance_foot(feet_last[side].gate.deployment,(input.foot_mask&(1u<<side))!=0,speed,upright,clock.dt());
            for(std::size_t j=0;j<4;++j){
                const auto& link=leg_joints[side][j];
                const auto a=bodies[id(link.parent)]->GetID(),b=bodies[id(link.child)]->GetID();
                const auto qa=bi.GetRotation(a),qb=bi.GetRotation(b);
                const auto axis=qa*link.axis_local,ref_a=qa*link.ref_parent,ref_b=qb*link.ref_child;
                const double angle=link.initial+std::atan2(axis.Dot(ref_a.Cross(ref_b)),ref_a.Dot(ref_b));
                const double rate=(bi.GetAngularVelocity(b)-bi.GetAngularVelocity(a)).Dot(axis);
                foot.joints[j]=evaluate_foot_joint(foot_joint_specs[j],foot.gate.deployment,angle,rate);
                out.axes[side][j]=axis;
            }
        }
        return out;
    }
    void apply_feet(const FeetCommand& cmd){
        auto& bi=system.GetBodyInterface();
        for(std::size_t side=0;side<2;++side)for(std::size_t j=0;j<4;++j){
            const auto& link=leg_joints[side][j];
            const auto torque=cmd.axes[side][j]*static_cast<float>(cmd.telemetry[side].joints[j].torque_nm);
            bi.AddTorque(bodies[id(link.parent)]->GetID(),-torque);
            bi.AddTorque(bodies[id(link.child)]->GetID(),torque);
        }
    }
    void actuate(const RigControl& input,double drive_nm,double steer_nm){
        using namespace JPH;
        auto& bi=system.GetBodyInterface();
        const auto chassis=bodies[id(RigPart::chassis)]->GetID();
        const auto head=bodies[id(RigPart::steering_head)]->GetID();
        const auto rear_id=bodies[id(RigPart::rear_wheel)]->GetID();
        const auto arm=bodies[id(RigPart::swingarm)]->GetID();
        const auto steer_axis=bi.GetRotation(chassis)*JPH::Vec3(-std::sin(rake),std::cos(rake),0);
        const auto axle=bi.GetRotation(rear_id)*JPH::Vec3::sAxisY();
        actuation={};
        actuation.steer_torque_nm=steer_nm;
        actuation.drive_torque_nm=drive_nm;
        actuation.front_brake_limit_nm=input.front_brake*rig_max_front_brake_nm;
        actuation.rear_brake_limit_nm=input.rear_brake*rig_max_rear_brake_nm;
        const auto steer_torque=steer_axis*static_cast<float>(actuation.steer_torque_nm);
        // Equal/opposite reaction on chassis; positive steer rotates +X toward -Z.
        bi.AddTorque(head,steer_torque);bi.AddTorque(chassis,-steer_torque);
        // One rear axle torque owner: direct diagnostic or optional drivetrain.
        const auto drive_torque=axle*(-static_cast<float>(actuation.drive_torque_nm));
        bi.AddTorque(rear_id,drive_torque);bi.AddTorque(arm,-drive_torque);
        const auto brake=[](HingeConstraint* h,double limit){
            h->GetMotorSettings().SetTorqueLimit(static_cast<float>(limit));
            h->SetTargetAngularVelocity(0);
            h->SetMotorState(limit>0?EMotorState::Velocity:EMotorState::Off);
        };
        brake(front_hinge,actuation.front_brake_limit_nm);
        brake(rear_hinge,actuation.rear_brake_limit_nm);
    }
    std::array<RigTireTelemetry,2> evaluate_tires() const{
        std::array<RigTireTelemetry,2> next{};
        if(mode!=RigContactMode::rounded_tread)return next;
        const auto& bi=system.GetBodyInterface();
        for(std::size_t i=0;i<2;++i){
            const auto body=bodies[id(i==0?RigPart::front_wheel:RigPart::rear_wheel)]->GetID();
            const auto axle=(bi.GetRotation(body)*JPH::Vec3::sAxisY()).Normalized();
            const TireKinematics k{position(bi.GetCenterOfMassPosition(body)),vector(axle),
                vector(bi.GetLinearVelocity(body)),vector(bi.GetAngularVelocity(body))};
            const auto support=tire_support->select(tire_parameters,k);
            next[i]={true,clock.tick(),support.triangle_index,
                evaluate_tire(tire_parameters,k,support.plane,tire_memory[i],clock.dt()),
                support.candidate_count,support.penetrating_candidates,support.plane.source_key,support.plane.material,
                support.plane.normal,support.compression_m,support.plane.grip_scale};
        }
        return next;
    }
    void apply_tires(const std::array<RigTireTelemetry,2>& next){
        auto& bi=system.GetBodyInterface();
        for(std::size_t i=0;i<2;++i){
            const auto& r=next[i].result;
            if(!next[i].evaluated||!r.contact)continue;
            const auto body=bodies[id(i==0?RigPart::front_wheel:RigPart::rear_wheel)]->GetID();
            // AddForce at world contact supplies both force and moment. Do not
            // also apply the reported torque. Jolt wheel collision is excluded.
            bi.AddForce(body,JPH::Vec3(static_cast<float>(r.force.x),static_cast<float>(r.force.y),static_cast<float>(r.force.z)),
                JPH::RVec3(r.point.x,r.point.y,r.point.z));
        }
    }
    void step(const RigControl& input){
        if(faulted)throw std::runtime_error("rig faulted; recreate world");
        input.validate();
        if(input.tick!=clock.tick())throw std::invalid_argument("out-of-order rig control");
        if(!rider_body_enabled&&(input.rider_left!=0||input.rider_forward!=0))
            throw std::invalid_argument("posture commands require rider body");
        if(!rider_feet_enabled&&input.foot_mask!=0)throw std::invalid_argument("foot command requires articulated legs");
        try{
            const auto f=evaluate(front),r=evaluate(rear);
            const auto next_tires=evaluate_tires();
            double drive_nm=input.rear_brake>0?0:input.drive*rig_max_drive_torque_nm;
            DriveResult next_drive;
            if(drivetrain_enabled){
                const auto& bi=system.GetBodyInterface();
                const auto wheel=bodies[id(RigPart::rear_wheel)]->GetID(),arm=bodies[id(RigPart::swingarm)]->GetID();
                const auto axis=bi.GetRotation(wheel)*JPH::Vec3::sAxisY();
                const double forward_spin=-(bi.GetAngularVelocity(wheel)-bi.GetAngularVelocity(arm)).Dot(axis);
                next_drive=evaluate_drive(drivetrain_parameters,drivetrain_state,
                    {input.drive,input.clutch_engagement,forward_spin,input.gear,input.ignition,input.starter},clock.dt());
                drive_nm=next_drive.wheel_nm;
            }else if(input.gear!=0||input.clutch_engagement!=0||!input.ignition||input.starter){
                throw std::invalid_argument("gear/clutch requires drivetrain mode");
            }
            BalanceResult next_balance;
            double steer_nm=input.steer*rig_max_steer_torque_nm;
            if(balance_enabled){next_balance=rider_command(input,next_tires);steer_nm=next_balance.torque_nm;}
            PostureCommand next_posture{};
            if(rider_body_enabled)next_posture=observe_posture(input);
            FeetCommand next_feet{};
            if(rider_feet_enabled)next_feet=observe_feet(input);
            actuate(input,drive_nm,steer_nm);
            if(rider_feet_enabled){apply_feet(next_feet);boot_contacts.reset();}
            if(rider_body_enabled)apply_posture(next_posture);
            apply(front,f);apply(rear,r);apply_tires(next_tires);
            const auto error=system.Update(static_cast<float>(clock.dt()),1,&temp,&jobs);
            if(error!=JPH::EPhysicsUpdateError::None)throw std::runtime_error("rig update failed");
            actuation.front_brake_impulse_nms=input.front_brake>0?front_hinge->GetTotalLambdaMotor():0;
            actuation.rear_brake_impulse_nms=input.rear_brake>0?rear_hinge->GetTotalLambdaMotor():0;
            if(!std::isfinite(actuation.front_brake_impulse_nms)||!std::isfinite(actuation.rear_brake_impulse_nms))
                throw std::runtime_error("nonfinite brake impulse");
            if(drivetrain_enabled){drivetrain_state=next_drive.next;drivetrain_last=next_drive;drivetrain_evaluated=true;}
            if(balance_enabled){balance_last=next_balance;balance_evaluated=true;}
            if(rider_body_enabled){posture_last=next_posture.telemetry;posture_evaluated=true;}
            if(rider_feet_enabled){
                feet_last=next_feet.telemetry;feet_evaluated=true;
                for(std::size_t side=0;side<2;++side)
                    feet_last[side].ground_contact_candidate=boot_contacts.found[side].load(std::memory_order_relaxed);
            }
            tires=next_tires;
            for(std::size_t i=0;i<2;++i)tire_memory[i]=tires[i].result.next;
            clock.advance();
            // Read every body after step, so nonfinite states cannot advance silently.
            (void)snapshot();
        }catch(...){faulted=true;throw;}
    }
    RigSnapshot snapshot() const{
        const auto& bi=system.GetBodyInterface();
        RigSnapshot s;s.tick=clock.tick();s.actuation=actuation;s.contact_mode=mode;s.station=station;s.tires=tires;
        s.balance_enabled=balance_enabled;s.balance_evaluated=balance_evaluated;s.balance=balance_last;
        s.drivetrain_enabled=drivetrain_enabled;s.drivetrain_evaluated=drivetrain_evaluated;
        s.drivetrain_state=drivetrain_state;s.drivetrain_last=drivetrain_last;
        s.rider_body_enabled=rider_body_enabled;s.posture_evaluated=posture_evaluated;s.posture=posture_last;
        s.rider_feet_enabled=rider_feet_enabled;s.feet_evaluated=feet_evaluated;s.feet=feet_last;
        s.bodies.resize(body_count);
        for(std::size_t i=0;i<body_count;++i){
            const auto body=bodies[i]->GetID();
            auto& out=s.bodies[i];
            out.position=position(bi.GetPosition(body));
            out.linear_velocity=vector(bi.GetLinearVelocity(body));
            out.angular_velocity=vector(bi.GetAngularVelocity(body));
            const auto q=bi.GetRotation(body);
            out.rotation_xyzw={q.GetX(),q.GetY(),q.GetZ(),q.GetW()};
            out.mass_kg=part_mass(i);
            if(!out.position.finite()||!out.linear_velocity.finite()||!out.angular_velocity.finite())
                throw std::runtime_error("nonfinite rig state");
            for(double x:out.rotation_xyzw)if(!std::isfinite(x))throw std::runtime_error("nonfinite rig rotation");
            const auto com=position(bi.GetCenterOfMassPosition(body));
            if(!com.finite())throw std::runtime_error("nonfinite center of mass");
            const auto v=out.linear_velocity;
            s.center_of_mass.x+=out.mass_kg*com.x;s.center_of_mass.y+=out.mass_kg*com.y;s.center_of_mass.z+=out.mass_kg*com.z;
            s.total_mass_kg+=out.mass_kg;
            if(i>=rig_body_count){
                s.rider_center_of_mass.x+=out.mass_kg*com.x;s.rider_center_of_mass.y+=out.mass_kg*com.y;
                s.rider_center_of_mass.z+=out.mass_kg*com.z;s.rider_mass_kg+=out.mass_kg;
            }
            s.translational_kinetic_j+=.5*out.mass_kg*(v.x*v.x+v.y*v.y+v.z*v.z);
            s.gravitational_potential_j+=out.mass_kg*gravity*com.y;
        }
        s.center_of_mass.x/=s.total_mass_kg;s.center_of_mass.y/=s.total_mass_kg;s.center_of_mass.z/=s.total_mass_kg;
        if(s.rider_mass_kg>0){
            s.rider_center_of_mass.x/=s.rider_mass_kg;s.rider_center_of_mass.y/=s.rider_mass_kg;s.rider_center_of_mass.z/=s.rider_mass_kg;
        }
        const auto chassis=bodies[id(RigPart::chassis)]->GetID();
        const auto com=bi.GetCenterOfMassPosition(chassis);
        const auto rel=JPH::Vec3(static_cast<float>(s.center_of_mass.x-com.GetX()),
            static_cast<float>(s.center_of_mass.y-com.GetY()),static_cast<float>(s.center_of_mass.z-com.GetZ()));
        s.combined_com_chassis_local=vector(bi.GetRotation(chassis).Conjugated()*rel);
        if(!s.combined_com_chassis_local.finite()||!s.rider_center_of_mass.finite())
            throw std::runtime_error("nonfinite rider mass telemetry");
        s.front=evaluate(front).state;s.rear=evaluate(rear).state;
        s.steering_rad=steering->GetCurrentAngle();s.fork_displacement_m=fork->GetCurrentPosition();s.swingarm_rad=swing->GetCurrentAngle();
        const auto spin=[&](RigPart wheel,RigPart support){
            const auto w=bodies[id(wheel)]->GetID(),p=bodies[id(support)]->GetID();
            const auto axis=bi.GetRotation(w)*JPH::Vec3::sAxisY(); // cylinder local Y = axle
            return (bi.GetAngularVelocity(w)-bi.GetAngularVelocity(p)).Dot(axis);
        };
        s.front_spin_rad_s=spin(RigPart::front_wheel,RigPart::fork_lower);
        s.rear_spin_rad_s=spin(RigPart::rear_wheel,RigPart::swingarm);
        for(double x:{s.steering_rad,s.fork_displacement_m,s.swingarm_rad,s.front_spin_rad_s,s.rear_spin_rad_s,
                      s.translational_kinetic_j,s.gravitational_potential_j})
            if(!std::isfinite(x))throw std::runtime_error("nonfinite rig telemetry");
        return s;
    }
};
SyntheticBikeRig::SyntheticBikeRig(WorldMesh ground,RigInit init){
    ensure_jolt_runtime();
    p_=std::make_unique<Impl>(std::move(ground),init);
}
SyntheticBikeRig::~SyntheticBikeRig()=default;
void SyntheticBikeRig::step(){p_->step({.tick=p_->clock.tick()});}
void SyntheticBikeRig::step(const RigControl& control){p_->step(control);}
RigSnapshot SyntheticBikeRig::snapshot() const{return p_->snapshot();}
const WorldMesh& SyntheticBikeRig::ground() const{return p_->ground;}
}

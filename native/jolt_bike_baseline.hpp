// SPDX-License-Identifier: GPL-3.0-only
#pragma once
// Adapter to pinned Jolt MIT vehicle API. No upstream implementation copied.
// See docs/C02-jolt-bike-baseline.md and upstream/reference-lock.json.
#include <Jolt/Jolt.h>
#include <Jolt/Core/TempAllocator.h>
#include <Jolt/Core/JobSystemThreadPool.h>
#include <Jolt/Physics/PhysicsSystem.h>
#include <Jolt/Physics/Body/BodyCreationSettings.h>
#include <Jolt/Physics/Body/Body.h>
#include <Jolt/Physics/Body/BodyLock.h>
#include <Jolt/Physics/Body/BodyFilter.h>
#include <Jolt/Physics/Collision/Shape/BoxShape.h>
#include <Jolt/Physics/Collision/RayCast.h>
#include <Jolt/Physics/Collision/CastResult.h>
#include <Jolt/Physics/Collision/NarrowPhaseQuery.h>
#include <Jolt/Physics/Vehicle/VehicleConstraint.h>
#include <Jolt/Physics/Vehicle/VehicleCollisionTester.h>
#include <Jolt/Physics/Vehicle/MotorcycleController.h>
#include "jolt_runtime.hpp"
#include "structure01.hpp"
#include <memory>
#include "jolt_mesh_shape.hpp"
#include "tire_mesh_support.hpp"
#include "drivetrain.hpp"
#include "zontes_powertrain_candidate.hpp"
#include "zontes_thermal_candidate.hpp"
#include "zontes_ignition_candidate.hpp"
#include "zontes_electrical_candidate.hpp"
#include "zontes_chassis_candidate.hpp"
#include "zontes_road_load_candidate.hpp"
#include "zontes_foot_support.hpp"
#include "road_rider.hpp"
#include "road_response.hpp"
#include "contact_tyre.hpp"
#include <algorithm>
#include <cmath>
#include <array>
#include <cstdint>
#include <limits>
#include <stdexcept>
#include <string>
namespace br_baseline {
using namespace JPH;
constexpr ObjectLayer ground_layer=0,bike_layer=1,facade_layer=2;
constexpr float dt=1.f/240.f, mass=241.f, wheelbase=1.4f, radius=.30f, rake=25.f*JPH_PI/180.f;
// Italian manual p44 documentary nominal; tyre radii derived from size codes,
// not measured loaded rolling radii. Rider mass is the existing rig assumption.
constexpr float zontes_running_mass=150.f,zontes_rider_mass=75.f;
constexpr float zontes_wheelbase=1.355f;
constexpr float zontes_front_width=.110f,zontes_rear_width=.130f;
constexpr float zontes_rim_radius=17.f*.0254f/2.f;
constexpr float zontes_front_radius=zontes_rim_radius+.70f*zontes_front_width;
constexpr float zontes_rear_radius=zontes_rim_radius+.70f*zontes_rear_width;
class Broad final:public BroadPhaseLayerInterface {
public:
    uint GetNumBroadPhaseLayers() const override{return 2;}
    BroadPhaseLayer GetBroadPhaseLayer(ObjectLayer l) const override{return BroadPhaseLayer(static_cast<uint8>(l==bike_layer||l==structure01::rim?1:0));}
#if defined(JPH_EXTERNAL_PROFILE) || defined(JPH_PROFILE_ENABLED)
    const char* GetBroadPhaseLayerName(BroadPhaseLayer l) const override{return l==BroadPhaseLayer(0)?"ground":"bike";}
#endif
};
class Pair final:public ObjectLayerPairFilter {
public:bool ShouldCollide(ObjectLayer a,ObjectLayer b) const override{if(a==structure01::rim||b==structure01::rim)return a!=ground_layer&&b!=ground_layer;
        return a==bike_layer||b==bike_layer;}
};
class ObjectBroad final:public ObjectVsBroadPhaseLayerFilter {
public:bool ShouldCollide(ObjectLayer a,BroadPhaseLayer b) const override{return ((a==ground_layer||a==facade_layer)&&b==BroadPhaseLayer(1))||a==bike_layer||a==structure01::rim;}
};
struct Control {
    double steer{},throttle{},front{},rear{},clutch{};
    unsigned gear{};
    bool powered{true},kill_enabled{true},starter{},stand_down{};
    unsigned lamps{},feet{};
    void validate() const{
        const auto unit=[](double x){return std::isfinite(x)&&x>=0&&x<=1;};
        if(!std::isfinite(steer)||std::abs(steer)>1||!unit(throttle)||!unit(front)||!unit(rear)||!unit(clutch)||gear>6||(lamps&~br::zontes_candidate::lamp_mask)||feet>3)
            throw std::invalid_argument("invalid baseline controls");
    }
};
struct Pose {br::Vec3 position;std::array<double,4> rotation{};};
struct WheelState {
    Pose pose;bool contact{},evaluated{};
    double spin{},steer{},suspension{},normal_lambda{},longitudinal_lambda{},lateral_lambda{};
    double longitudinal_slip{},slip_angle{};
    br::Vec3 point,normal;
    unsigned contact_surface{}; // 0 none, 1 road/fixture, 2 pedestrian, 3 terrain
    std::uint32_t contact_triangle{}; // canonical triangle index within that surface
};
struct Snapshot {
    std::uint64_t tick{};
    bool assist{};
    Pose chassis;
    br::Vec3 velocity,angular_velocity;
    double lean{},rpm{},clutch{};
    double requested_lean{},rider_offset{},lateral_acceleration{},steering_torque{};
    br::CrankMotion crank;
    int gear{};
    Control command;
    std::array<WheelState,2> wheels{};
};
template<class V> inline br::Vec3 vector(const V& v){
    br::Vec3 p{v.GetX(),v.GetY(),v.GetZ()};
    if(!p.finite())throw std::runtime_error("nonfinite baseline vector");
    return p;
}
inline std::array<double,4> rotation(QuatArg q){
    std::array<double,4> out{q.GetX(),q.GetY(),q.GetZ(),q.GetW()};
    for(double x:out)if(!std::isfinite(x))throw std::runtime_error("nonfinite baseline rotation");
    return out;
}
struct RoadSpawn {
    double rear_x{},rear_z{},forward_x{},forward_z{};
};
class Baseline {
    Broad broad;
    Pair pair;
    ObjectBroad object_broad;
    TempAllocatorImpl temp{16*1024*1024};
    JobSystemThreadPool jobs{cMaxPhysicsJobs,cMaxPhysicsBarriers,1};
    PhysicsSystem system;
    BodyID ground, bike, support, facades;
    std::array<BodyID,16> terrain_bodies{};
    std::size_t terrain_count{},terrain_triangles{};
    bool is_terrain(BodyID id) const {
        return !id.IsInvalid()&&std::find(terrain_bodies.begin(),terrain_bodies.begin()+terrain_count,id)!=terrain_bodies.begin()+terrain_count;
    }
    SpecifiedObjectLayerFilter support_filter{ground_layer};
    Ref<VehicleConstraint> constraint;
    std::unique_ptr<structure01::Assembly> structure;
    float dt=br_baseline::dt,previous_dt=br_baseline::dt;
    std::array<Vec3,2> impulses;
    bool started() const{return tick||(structure&&structure->steps>1);}
    bool attached{},listening{},lean_assist{},candidate_powertrain{},road_rider{},road_dynamics{},response02{},physics03{};
    std::array<br::contact::Tyre,2> tyres{};
    std::array<double,2> lock_hold{};
    std::array<br::response::Damper,2> dampers{};
    std::array<br::response::BrakeLine,2> lines{};
    double road_weight{},bank{},surface_grip{1.};
    std::uint64_t tick{};
    double steer_command{},throttle_command{},front_command{},rear_command{},clutch_command{};
    unsigned gear_command{};
    br::zontes_candidate::ThermalState thermal;
    br::zontes_candidate::IgnitionState ignition;
    br::zontes_candidate::ElectricalState electrical;
    std::array<br::zontes_candidate::RoadFootState,2> feet_support{};
    br::zontes_candidate::ChassisSetup chassis_setup{};
    br::zontes_candidate::AbsController abs_controller;
    bool abs_enabled{};
    double aero_force_n{};
    std::array<double,2> rolling_torque_nm{};
    std::array<br::zontes_candidate::GripBudget,2> grip_limits{};
    MotorcycleController* controller(){return static_cast<MotorcycleController*>(constraint->GetController());}
    void update_feet(const Control& in){
        auto& bi=system.GetBodyInterface();
        const auto q=bi.GetRotation(bike);
        const auto pos=bi.GetPosition(bike);
        const auto v=bi.GetLinearVelocity(bike);
        const double speed=std::hypot(v.GetX(),v.GetZ());
        const bool upright=(q*Vec3::sAxisY()).GetY()>.65f&&(!structure||(structure->connected(structure01::Front)&&structure->connected(structure01::Rear)));
        // Auto feet can steady a stop. A rider setting off retracts them.
        const bool resting=!road_rider||(in.throttle<.025&&in.clutch<.15);
        for(unsigned i=0;i<feet_support.size();++i){
            auto& f=feet_support[i];
            const bool requested=(in.feet&(1u<<i))!=0 || (lean_assist&&resting&&speed<br::foot_deploy_speed_m_s);
            const auto gate=br::advance_foot(f.gate.deployment,requested,speed,upright,dt);
            f={};f.gate=gate;
            const double side=i==0?1.:-1.;
            const double a=gate.deployment;
            f.sole_local={side*(.15+.18*a),-.35-.48*a,-.095};
            if(a<=0.||!upright||speed>=br::foot_retract_speed_m_s)continue;
            const RVec3 sole=pos+q*Vec3(static_cast<float>(f.sole_local[0]),
                static_cast<float>(f.sole_local[1]),static_cast<float>(f.sole_local[2]));
            const RRayCast ray(sole+RVec3(0,.25,0),Vec3(0,-.35f,0));
            RayCastResult hit;
            const IgnoreSingleBodyFilter ignore_bike(bike);
            if(!system.GetNarrowPhaseQuery().CastRay(ray,hit,{},support_filter,ignore_bike)||
               (hit.mBodyID!=ground&&hit.mBodyID!=support&&!is_terrain(hit.mBodyID)))continue;
            const RVec3 point=ray.GetPointOnRay(hit.mFraction);
            Vec3 normal;
            {
                BodyLockRead lock(system.GetBodyLockInterface(),hit.mBodyID);
                if(!lock.Succeeded())continue;
                normal=lock.GetBody().GetWorldSpaceSurfaceNormal(hit.mSubShapeID2,point);
            }
            if(normal.GetY()<.65f)continue;
            f.surface_hit=true;
            f.compression_m=std::max(0.,static_cast<double>(Vec3(point-sole).Dot(normal)));
            const Vec3 velocity=bi.GetPointVelocity(bike,point);
            const float vn=velocity.Dot(normal);
            const Vec3 tangent=velocity-vn*normal;
            const double ts=tangent.Length();
            const auto load=br::zontes_candidate::foot_contact(f.compression_m,vn,ts,a);
            f.normal_n=load.normal_n;f.tangent_n=load.tangent_n;
            Vec3 force=normal*static_cast<float>(load.normal_n);
            if(ts>1.e-6)force-=tangent*static_cast<float>(load.tangent_n/ts);
            if(load.normal_n>0.){bi.AddForce(bike,force,point);if(structure)structure->foot(force,point);}
        }
    }
    void clear(){
        structure.reset();
        if(listening)system.RemoveStepListener(constraint.GetPtr());
        if(attached)system.RemoveConstraint(constraint.GetPtr());
        constraint=nullptr;
        auto& bi=system.GetBodyInterface();
        for(const auto body:{bike,facades,support,ground})if(!body.IsInvalid()){bi.RemoveBody(body);bi.DestroyBody(body);}
        for(std::size_t i=0;i<terrain_count;++i){bi.RemoveBody(terrain_bodies[i]);bi.DestroyBody(terrain_bodies[i]);}
        terrain_count=0;terrain_triangles=0;
    }
public:
    Baseline(const br::WorldMesh& mesh,double speed,bool assist,const RoadSpawn* road=nullptr,bool powertrain_candidate=false,double rear_preload_m=.010,bool use_abs=true,bool require_all_triangles=false,bool rider_steering=false,bool dynamics=false,bool response=false,bool physical=false,int damage=0):lean_assist(assist),candidate_powertrain(powertrain_candidate),road_rider(rider_steering),road_dynamics(dynamics),response02(response),physics03(physical),abs_enabled(powertrain_candidate&&use_abs){
        if(damage<0||damage>6)throw std::invalid_argument("Damage mode");
        if(candidate_powertrain&&!road)throw std::invalid_argument("candidate powertrain requires road preview");
        if(physics03&&!response02)throw std::invalid_argument("contact tyres require road response 02");
        if(response02&&(!road_dynamics||!candidate_powertrain))throw std::invalid_argument("response 02 requires road dynamics");
        if(road_dynamics&&!road_rider)throw std::invalid_argument("road dynamics requires rider steering");
        if(road_rider&&!candidate_powertrain)throw std::invalid_argument("rider steering requires candidate bike");
        if(!std::isfinite(speed)||speed<0||speed>20)throw std::invalid_argument("invalid initial speed");
        br::validate_diagnostic_mesh(mesh);
        if(road){
            const bool c04_retaining_ground=require_all_triangles&&mesh.version==2&&
                mesh.origin.east==551120.&&mesh.origin.north==5061740.&&mesh.origin.height==360.;
            if((mesh.version!=1&&!c04_retaining_ground)||mesh.triangles.empty())
                throw std::invalid_argument("road preview mesh version or coordinate frame");
            if(c04_retaining_ground){
                for(const auto& t:mesh.triangles){
                    const auto [a,b,c]=t.indices;
                    const auto p=mesh.vertices[a].position,q=mesh.vertices[b].position,r=mesh.vertices[c].position;
                    if(t.material!=0||(q.z-p.z)*(r.x-p.x)-(q.x-p.x)*(r.z-p.z)<0.)
                        throw std::invalid_argument("invalid C04 surface winding or material");
                }
            }
            const auto length=std::hypot(road->forward_x,road->forward_z);
            if(!std::isfinite(road->rear_x)||!std::isfinite(road->rear_z)||!std::isfinite(length)||std::abs(length-1.)>1e-5)
                throw std::invalid_argument("invalid road spawn");
            for(auto b:mesh.bounds)if(std::abs(b)>10000.)throw std::invalid_argument("road preview extent budget");
        }else if(mesh.version!=2||mesh.origin.east!=0||mesh.origin.north!=0||mesh.origin.height!=0)
            throw std::invalid_argument("synthetic v2 local mesh required");
        if(candidate_powertrain)chassis_setup=br::zontes_candidate::chassis_setup(zontes_running_mass+zontes_rider_mass,zontes_front_radius,zontes_rear_radius,rear_preload_m);
        const float model_wheelbase=candidate_powertrain?zontes_wheelbase:wheelbase;
        const float front_radius=candidate_powertrain?zontes_front_radius:radius;
        const float rear_radius=candidate_powertrain?zontes_rear_radius:radius;
        system.Init(64,0,512,512,broad,object_broad,pair);
        if(damage){
            // Default 20 mm speculation/slop exceeds some yield lengths.
            auto rules=system.GetPhysicsSettings();
            rules.mPenetrationSlop=.001f;
            rules.mSpeculativeContactDistance=.002f;
            rules.mBodyPairCacheMaxDeltaPositionSq=1.e-8f;
            rules.mContactPointPreserveLambdaMaxDistSq=1.e-6f;
            rules.mManifoldTolerance=.0001f;
            rules.mNumVelocitySteps=16;
            system.SetPhysicsSettings(rules);
        }
        system.SetGravity(Vec3(0,-9.81f,0));
        auto& bi=system.GetBodyInterface();
        try{
            const auto shape=br::make_canonical_static_shape(mesh,require_all_triangles);
            BodyCreationSettings gs(shape.GetPtr(),RVec3::sZero(),Quat::sIdentity(),EMotionType::Static,ground_layer);
            gs.mFriction=.65f;gs.mRestitution=0;
            ground=bi.CreateAndAddBody(gs,EActivation::DontActivate);
            if(ground.IsInvalid())throw std::runtime_error("ground allocation failed");
            system.OptimizeBroadPhase();
            double dx=1.,dz=0.,cx=10.7,cy=.80,cz=0.;
            float pitch=0.f;
            if(road){
                dx=road->forward_x;dz=road->forward_z;
                const auto height=[&](double x,double z){
                    const RRayCast ray(RVec3(x,mesh.bounds[4]+1.,z),Vec3(0,static_cast<float>(mesh.bounds[1]-mesh.bounds[4]-2.),0));
                    RayCastResult hit;
                    if(!system.GetNarrowPhaseQuery().CastRay(ray,hit)||hit.mBodyID!=ground)
                        throw std::invalid_argument("road spawn wheel support missing");
                    return static_cast<double>(ray.GetPointOnRay(hit.mFraction).GetY());
                };
                const auto yr=height(road->rear_x,road->rear_z);
                const auto yf=height(road->rear_x+model_wheelbase*dx,road->rear_z+model_wheelbase*dz);
                const auto grade=(yf-yr)/model_wheelbase;
                if(!std::isfinite(grade)||std::abs(grade)>.25)throw std::invalid_argument("road spawn longitudinal grade exceeds diagnostic bound");
                pitch=static_cast<float>(std::atan(grade));
                cx=road->rear_x+.5*model_wheelbase*dx;cz=road->rear_z+.5*model_wheelbase*dz;
                cy=(yr+yf)*.5+.80;
            }else{
            // The same flat station wheel reference positions as br_rig_runner.
            for(double x:{10.,11.4}){
                const RVec3 p(x,0,0);
                const RRayCast ray(p+RVec3(0,1,0),Vec3(0,-2,0));
                RayCastResult hit;
                if(!system.GetNarrowPhaseQuery().CastRay(ray,hit)||hit.mBodyID!=ground||
                   (ray.GetPointOnRay(hit.mFraction)-p).Length()>.001)
                    throw std::invalid_argument("flat station support missing");
                const auto triangle=static_cast<const MeshShape*>(shape.GetPtr())->GetTriangleUserData(hit.mSubShapeID2);
                if(triangle>=mesh.triangles.size()||!br::station_contains(1,mesh.triangles[triangle].source_key))
                    throw std::invalid_argument("spawn outside flat station");
            }
            }
            // Jolt vehicle local +Z forward; slope pitch is about local X.
            const auto yaw=road?static_cast<float>(std::atan2(dx,dz)):JPH_PI/2;
            const auto orientation=Quat::sRotation(Vec3::sAxisY(),yaw)*Quat::sRotation(Vec3::sAxisX(),-pitch);
            BodyCreationSettings bs(new BoxShape(Vec3(.15f,.19f,.38f)),RVec3(cx,cy,cz),orientation,EMotionType::Dynamic,bike_layer);
            bs.mOverrideMassProperties=EOverrideMassProperties::CalculateInertia;
            bs.mMassPropertiesOverride.mMass=candidate_powertrain?zontes_running_mass+zontes_rider_mass:mass;
            if(road_dynamics){
                // Local X pitch, Y yaw, Z roll. The collision hull is too
                // small to represent the mass distribution of bike and rider.
                bs.mOverrideMassProperties=EOverrideMassProperties::MassAndInertiaProvided;
                bs.mMassPropertiesOverride.mInertia=Mat44::sScale(Vec3(47.f,43.f,16.f));
            }
            if(damage){
                if(!physical)throw std::invalid_argument("Damage 01 needs Physics 03");
                const auto& p=structure01::parts[0];
                bs.SetShape(new BoxShape(p.box));
                bs.mMassPropertiesOverride.mMass=p.mass;
                bs.mMassPropertiesOverride.mInertia=Mat44::sScale(p.inertia);
                bs.mMaxAngularVelocity=500.f;
                bs.mApplyGyroscopicForce=true;
            }
            bs.mLinearDamping=0;bs.mAngularDamping=0;
            bs.mFriction=.65f;bs.mRestitution=0;bs.mAllowSleeping=false;
            bs.mMotionQuality=EMotionQuality::LinearCast;
            auto* body=bi.CreateBody(bs);
            if(!body)throw std::runtime_error("bike allocation failed");
            bike=body->GetID();bi.AddBody(bike,EActivation::Activate);
            VehicleConstraintSettings vs;
            // Deliberately disable hard pitch/roll cone limit. Lean assist
            // remains explicitly selectable, as does its steering limit.
            vs.mMaxPitchRollAngle=JPH_PI;
            auto* front=new WheelSettingsWV;
            auto* rear=new WheelSettingsWV;
            vs.mWheels={front,rear};
            const auto setup=[&](WheelSettingsWV* w,bool is_front){
                constexpr float nominal=.40f;
                w->mRadius=is_front?front_radius:rear_radius;
                w->mWidth=candidate_powertrain?(is_front?zontes_front_width:zontes_rear_width):.11f;
                w->mSuspensionDirection=is_front?Vec3(0,-std::cos(rake),std::sin(rake)):Vec3(0,-1,0);
                w->mSteeringAxis=-w->mSuspensionDirection;
                // Keep the old 10 mm nominal spawn gap, adjusting axle heights
                // for unequal unloaded tyre radii. Suspension tuning is unchanged.
                w->mPosition=Vec3(0,-.49f+(w->mRadius-radius),is_front?model_wheelbase/2:-model_wheelbase/2)-nominal*w->mSuspensionDirection;
                w->mSuspensionMinLength=.30f;w->mSuspensionMaxLength=.50f;
                w->mSuspensionSpring.mFrequency=is_front?1.5f:2.f;
                w->mSuspensionSpring.mDamping=.5f;
                w->mMaxSteerAngle=is_front?35.f*JPH_PI/180.f:0.f;
                w->mMaxBrakeTorque=is_front?100.f:0.f;
                w->mMaxHandBrakeTorque=is_front?0.f:60.f;
                if(candidate_powertrain){
                    const auto& s=is_front?chassis_setup.front:chassis_setup.rear;
                    w->mSuspensionMinLength=static_cast<float>(s.min_m);
                    w->mSuspensionMaxLength=static_cast<float>(s.max_m);
                    w->mSuspensionPreloadLength=static_cast<float>(s.preload_m);
                    w->mSuspensionSpring=SpringSettings(ESpringMode::StiffnessAndDamping,
                        static_cast<float>(s.rate_n_m),static_cast<float>(s.damping_ns_m));
                    w->mMaxBrakeTorque=is_front?static_cast<float>(chassis_setup.front_brake_nm):0.f;
                    w->mMaxHandBrakeTorque=is_front?0.f:static_cast<float>(chassis_setup.rear_brake_nm);
                }
                w->mInertia=.5f*(is_front?10.f:12.f)*w->mRadius*w->mRadius;
                w->mAngularDamping=0;
            };
            setup(front,true);setup(rear,false);
            MotorcycleControllerSettings* cs=road_rider?br::make_road_rider_settings(road_dynamics,response02,damage!=0):new MotorcycleControllerSettings;
            vs.mController=cs;
            const br::DriveParameters p=candidate_powertrain?br::zontes_candidate::parameters():br::DriveParameters{};
            cs->mMaxLeanAngle=road_dynamics?.70f:.48f;
            if(road_dynamics){
                cs->mLeanSpringConstant=3700.f;
                cs->mLeanSpringDamping=720.f;
            }
            cs->mEngine.mMaxTorque=static_cast<float>(p.peak_torque_nm);
            cs->mEngine.mMinRPM=candidate_powertrain?0.f:static_cast<float>(p.idle_rad_s*VehicleEngine::cAngularVelocityToRPM);
            cs->mEngine.mMaxRPM=static_cast<float>(p.redline_rad_s*VehicleEngine::cAngularVelocityToRPM);
            if(road_dynamics)cs->mEngine.mMaxRPM=br::road_crank_safety_rpm;
            if(candidate_powertrain){
                // Pinned Jolt GetTorque samples X=currentRPM/maxRPM, despite
                // the settings comment referring to a min-to-max interval.
                auto& curve=cs->mEngine.mNormalizedTorque;
                curve.Clear();
                const double limit=cs->mEngine.mMaxRPM;
                // 25 RPM sample grid: bounded piecewise interpolation of the
                // candidate map, not a measured high-resolution dyno trace.
                const double taper=road_dynamics?br::road_crank_map_end_rpm:limit;
                for(double rpm=0.;rpm<taper;rpm+=25.)
                    curve.AddPoint(static_cast<float>(rpm/limit),static_cast<float>(
                        br::zontes_candidate::candidate_torque_nm(rpm,taper)/p.peak_torque_nm));
                if(taper<limit)curve.AddPoint(static_cast<float>(taper/limit),0.f);
                curve.AddPoint(1.f,0.f);
            }
            cs->mEngine.mInertia=road_dynamics?br::road_crank_inertia:static_cast<float>(p.inertia_kg_m2);
            cs->mEngine.mAngularDamping=road_dynamics?0.f:static_cast<float>(p.viscous_drag_nm_s/p.inertia_kg_m2);
            cs->mTransmission.mMode=ETransmissionMode::Manual;
            cs->mTransmission.mGearRatios.clear();
            // Jolt has no separate primary stage in its transmission settings.
            // Fold it into the gearbox ratios here, leaving the chain ratio
            // in the rear differential exactly once.
            for(unsigned gear=1;gear<=p.gear_ratios.size();++gear)
                cs->mTransmission.mGearRatios.push_back(static_cast<float>(p.crank_to_gearbox_output(gear)));
            cs->mTransmission.mReverseGearRatios.clear();
            cs->mTransmission.mClutchStrength=static_cast<float>(p.clutch_damping_nm_s);
            cs->mDifferentials.resize(1);
            cs->mDifferentials[0].mLeftWheel=-1;cs->mDifferentials[0].mRightWheel=1;
            cs->mDifferentials[0].mDifferentialRatio=static_cast<float>(p.final_ratio);
            constraint=new VehicleConstraint(*body,vs);
            auto* tester=new VehicleCollisionTesterCastCylinder(bike_layer,1.f);
            tester->SetObjectLayerFilter(&support_filter);
            constraint->SetVehicleCollisionTester(tester);
            if(physics03){
                tyres[0].setup(false,front->mRadius,front->mWidth);
                tyres[1].setup(true,rear->mRadius,rear->mWidth);
                constraint->SetPreStepCallback([this,front,rear](VehicleConstraint&,const PhysicsStepListenerContext&){
                    for(unsigned i=0;i<2;++i)
                        (i==0?front:rear)->mRadius=static_cast<float>(structure?tyres[i].radius:tyres[i].cast_radius(dt));
                });
                constraint->SetPostStepCallback([this](VehicleConstraint& vehicle,const PhysicsStepListenerContext&){
                    // This callback follows drivetrain integration and precedes
                    // the friction solve. For a locked wheel moving over the road,
                    // use the sliding tyre ceiling instead of capping the reaction
                    // at leftover caliper torque. Jolt still applies it only once.
                    lock_hold={};
                    for(unsigned i=0;i<2;++i){
                        auto* w=static_cast<WheelWV*>(vehicle.GetWheel(i));
                        if(!w->HasContact()||w->mBrakeImpulse<=0.f)continue;
                        const auto rel=structure01::Ports::body(vehicle,w)->GetPointVelocity(w->GetContactPosition())-w->GetContactPointVelocity();
                        if(std::abs(rel.Dot(w->GetContactLongitudinal()))<2.7f)continue;
                        lock_hold[i]=w->mBrakeImpulse;
                        w->mBrakeImpulse=std::numeric_limits<float>::max();
                    }
                });
            }
            if(response02){
                // Settings are unique to this constraint. The callback runs
                // after the casts and before Jolt builds the spring constraints.
                constraint->SetPostCollideCallback([this,front,rear](VehicleConstraint& vehicle,const PhysicsStepListenerContext&){
                    for(unsigned i=0;i<2;++i){
                        const auto* wheel=vehicle.GetWheel(i);
                        const auto& setup=i==0?chassis_setup.front:chassis_setup.rear;
                        auto* settings=i==0?front:rear;
                        if(physics03){
                            // The cast used the loaded casing. The drivetrain and
                            // rolling constraints now use the belt speed radius.
                            const auto axle=vehicle.GetWheelWorldTransform(i,Vec3::sAxisY(),Vec3::sAxisZ()).GetAxisY();
                            tyres[i].contact_angle(wheel->HasContact()?axle.Dot(wheel->GetContactNormal()):0.);
                            settings->mRadius=static_cast<float>(tyres[i].rolling_radius);
                            if(structure){
                                double d=std::clamp(.04-double(wheel->GetSuspensionLength()),0.,.020);
                                tyres[i].deflection=d;
                                double rate=(i?178000.:154000.)*(.30+.70*tyres[i].pressure_kpa/250.);
                                settings->mSuspensionSpring.mStiffness=float(rate+2.2e6*d);
                                settings->mSuspensionSpring.mDamping=i?2500.f:2200.f;
                                continue;
                            }
                            // Progressive bump rubber in the final 22% of travel.
                            const double travel=(setup.max_m-wheel->GetSuspensionLength())/(setup.max_m-setup.min_m);
                            const double stop=std::clamp((travel-.78)/.22,0.,1.);
                            settings->mSuspensionSpring.mStiffness=static_cast<float>(setup.rate_n_m*(1.+.65*stop*stop));
                        }
                        settings->mSuspensionSpring.mDamping=static_cast<float>(
                            dampers[i].update(setup.damping_ns_m,wheel->GetSuspensionLength(),wheel->HasContact(),dt,road_weight));
                    }
                });
                const auto combine=constraint->GetCombineFriction();
                constraint->SetCombineFriction([this,combine](uint i,float& x,float& y,const Body& surface,const SubShapeID& id){
                    // Allow static adhesion even when the previous slip sample
                    // was zero. Keep the upstream sliding falloff and material mix.
                    if(physics03){
                        // CombineFunction takes the geometric mean with the
                        // actual surface. Apply the state multiplier once.
                        const float peak=static_cast<float>(1.45*tyres[i].grip*tyres[i].grip);
                        x=std::lerp(x,peak,static_cast<float>(road_weight));
                        y=std::lerp(y,peak,static_cast<float>(road_weight));
                        combine(i,x,y,surface,id);
                        x*=static_cast<float>(surface_grip);
                        y*=static_cast<float>(surface_grip);
                        return;
                    }
                    const auto* w=static_cast<const WheelWV*>(constraint->GetWheel(i));
                    x=br::response::adhesion(x,w->mLongitudinalSlip,.06f,.20f,road_weight);
                    y=br::response::adhesion(y,w->mLateralSlip,DegreesToRadians(3.f),DegreesToRadians(20.f),road_weight);
                    combine(i,x,y,surface,id);
                });
            }
            if(candidate_powertrain){
                // Pinned upstream callback limits native constraints rather than
                // applying another tyre force alongside the Jolt solver.
                controller()->SetTireMaxImpulseCallback([this](uint axle,float& x,float& y,float normal,float mux,float muy,float sx,float sy,float step){
                    auto budget=br::zontes_candidate::grip_budget(normal,mux,muy,sx,sy,step);
                    if(response02&&road_weight>0.){
                        const auto* w=static_cast<const WheelWV*>(constraint->GetWheel(axle));
                        const auto* s=w->GetSettings();
                        const auto rel=structure01::Ports::body(*constraint,w)->GetPointVelocity(w->GetContactPosition())-w->GetContactPointVelocity();
                        const float slip=w->GetAngularVelocity()-rel.Dot(w->GetContactLongitudinal())/s->mRadius;
                        const float demand=w->mBrakeImpulse>0.f?w->mBrakeImpulse:
                            w->GetLongitudinalLambda()+slip*s->mInertia/s->mRadius;
                        budget=br::response::allocate(budget,normal,mux,muy,sx,demand,bank,road_weight);
                        if(physics03){
                            // The casing takes finite travel to build cornering
                            // support. Reserve immediate static grip at low slip.
                            const auto& tyre=tyres[axle];
                            const double shear=std::abs(tyre.slip_y)/.095;
                            const double rise=br::chrono_reference::characteristic(std::min(1.,shear),{3.,1.,1.,3.2,.76});
                            const double lateral=normal*muy*budget.load_factor*(.32+.68*rise);
                            budget.lateral=std::lerp(budget.lateral,std::min(budget.lateral,lateral),road_weight);
                        }
                    }
                    if(axle<grip_limits.size())grip_limits[axle]=budget;
                    x=static_cast<float>(budget.longitudinal);
                    y=static_cast<float>(budget.lateral);
                });
            }
            controller()->EnableLeanController(assist);
            controller()->EnableLeanSteeringLimit(assist&&!road_dynamics);
            system.AddConstraint(constraint.GetPtr());attached=true;
            system.AddStepListener(constraint.GetPtr());listening=true;
            bi.SetLinearAndAngularVelocity(bike,road?orientation*Vec3(0,0,static_cast<float>(speed)):Vec3(static_cast<float>(speed),0,0),Vec3::sZero());
            for(unsigned i=0;i<2;++i)constraint->GetWheel(i)->SetAngularVelocity(static_cast<float>(speed)/(i==0?front_radius:rear_radius));
            if(damage)structure=std::make_unique<structure01::Assembly>(system,*constraint,front,rear,chassis_setup,damage);
            controller()->GetEngine().SetCurrentRPM(cs->mEngine.mMinRPM);
            controller()->GetTransmission().Set(0,0);
            system.OptimizeBroadPhase();
        }catch(...){clear();throw;}
    }
    // Only at initialization, never mutate the world during a simulation step.
    void add_pedestrian_support(const br::WorldMesh& mesh){
        if(!candidate_powertrain||tick!=0||!support.IsInvalid()||mesh.version!=2||mesh.triangles.empty())
            throw std::invalid_argument("support requires a fresh road candidate");
        br::validate_diagnostic_mesh(mesh);
        for(double x:mesh.bounds)if(std::abs(x)>10000.)throw std::invalid_argument("support extent");
        for(const auto& t:mesh.triangles){
            const auto& a=mesh.vertices[t.indices[0]].position;
            const auto& b=mesh.vertices[t.indices[1]].position;
            const auto& c=mesh.vertices[t.indices[2]].position;
            const double ux=b.x-a.x,uy=b.y-a.y,uz=b.z-a.z;
            const double vx=c.x-a.x,vy=c.y-a.y,vz=c.z-a.z;
            const double x=uy*vz-uz*vy,y=uz*vx-ux*vz,z=ux*vy-uy*vx;
            if(t.material!=0||y<=0||std::hypot(x,z)>.50*y)
                throw std::invalid_argument("support slope or material rejected");
        }
        const auto shape=br::make_canonical_static_shape(mesh);
        BodyCreationSettings settings(shape.GetPtr(),RVec3::sZero(),Quat::sIdentity(),EMotionType::Static,ground_layer);
        settings.mFriction=.65f;settings.mRestitution=0;
        support=system.GetBodyInterface().CreateAndAddBody(settings,EActivation::DontActivate);
        if(support.IsInvalid())throw std::runtime_error("support allocation failed");
        system.OptimizeBroadPhase();
    }
    bool has_pedestrian_support() const{return !support.IsInvalid();}
    // Exact visual mesh, separate from the unchanged road. Steep terrain
    // remains solid; unknown friction is a diagnostic engineering choice.
    void add_terrain_support(const br::WorldMesh& mesh,bool corridor_part=false){
        if(!candidate_powertrain||tick!=0||terrain_count>=terrain_bodies.size()||
           mesh.version!=2||mesh.triangles.empty()||terrain_triangles+mesh.triangles.size()>500000)
            throw std::invalid_argument("terrain requires fresh bounded road candidate");
        br::validate_diagnostic_mesh(mesh);
        for(double x:mesh.bounds)if(std::abs(x)>10000.)throw std::invalid_argument("terrain extent");
        if(corridor_part&&(mesh.origin.east!=551120.||mesh.origin.north!=5061740.||mesh.origin.height!=360.))
            throw std::invalid_argument("corridor terrain coordinate frame");
        for(const auto& t:mesh.triangles){
            const auto& a=mesh.vertices[t.indices[0]].position;
            const auto& b=mesh.vertices[t.indices[1]].position;
            const auto& c=mesh.vertices[t.indices[2]].position;
            const double y=(b.z-a.z)*(c.x-a.x)-(b.x-a.x)*(c.z-a.z);
            if(t.material!=0||y<0||(!corridor_part&&y==0))
                throw std::invalid_argument("terrain winding or material rejected");
        }
        const auto shape=br::make_canonical_static_shape(mesh,corridor_part);
        BodyCreationSettings settings(shape.GetPtr(),RVec3::sZero(),Quat::sIdentity(),EMotionType::Static,ground_layer);
        settings.mFriction=.65f;settings.mRestitution=0;
        const auto id=system.GetBodyInterface().CreateAndAddBody(settings,EActivation::DontActivate);
        if(id.IsInvalid())throw std::runtime_error("terrain allocation failed");
        terrain_bodies[terrain_count++]=id;
        terrain_triangles+=mesh.triangles.size();
        system.OptimizeBroadPhase();
    }
    std::size_t terrain_support_count() const{return terrain_count;}
    unsigned support_below(br::Vec3 p,double distance) const {
        if(!std::isfinite(p.x)||!std::isfinite(p.y)||!std::isfinite(p.z)||
           !std::isfinite(distance)||distance<=0||distance>10)return 0;
        const RRayCast ray(RVec3(p.x,p.y,p.z),Vec3(0,-static_cast<float>(distance),0));
        RayCastResult hit;
        const IgnoreSingleBodyFilter ignore_bike(bike);
        if(!system.GetNarrowPhaseQuery().CastRay(ray,hit,{},support_filter,ignore_bike))return 0;
        return hit.mBodyID==ground?1u:hit.mBodyID==support?2u:is_terrain(hit.mBodyID)?3u:0u;
    }
    void add_facade_collision(const br::WorldMesh& mesh){
        if(!candidate_powertrain||tick!=0||!facades.IsInvalid()||mesh.version!=2||mesh.triangles.empty())
            throw std::invalid_argument("facades require a fresh road candidate");
        br::validate_diagnostic_mesh(mesh);
        for(double x:mesh.bounds)if(std::abs(x)>10000.)throw std::invalid_argument("facade extent");
        for(const auto& t:mesh.triangles){
            const auto& a=mesh.vertices[t.indices[0]].position;
            const auto& b=mesh.vertices[t.indices[1]].position;
            const auto& c=mesh.vertices[t.indices[2]].position;
            if(t.material!=0||(b.z-a.z)*(c.x-a.x)-(b.x-a.x)*(c.z-a.z)!=0.)
                throw std::invalid_argument("nonvertical facade or material");
        }
        const auto shape=br::make_canonical_static_shape(mesh);
        BodyCreationSettings settings(shape.GetPtr(),RVec3::sZero(),Quat::sIdentity(),EMotionType::Static,facade_layer);
        settings.mFriction=.65f;settings.mRestitution=0;
        facades=system.GetBodyInterface().CreateAndAddBody(settings,EActivation::DontActivate);
        if(facades.IsInvalid())throw std::runtime_error("facade allocation failed");
        system.OptimizeBroadPhase();
    }
    bool has_facade_collision() const{return !facades.IsInvalid();}
    ~Baseline(){clear();}
    Baseline(const Baseline&)=delete;
    Baseline& operator=(const Baseline&)=delete;
    const structure01::Assembly* assembly() const{return structure.get();}
    void step(const Control& in){
        if(!structure) advance(in);
        else {
            structure->steps=0;
            structure->max_gap=structure->max_angle=0;
            structure->log.peak_load=structure->log.peak_yield=0;
            impulses.fill(Vec3::sZero());
            float left=br_baseline::dt;
            while(left>0){
                if(++structure->steps>2048)throw std::runtime_error("Unresolved structural mode");
                dt=left/std::ceil(left/structure->limit());
                // Match Jolt's default 20% position correction per pass
                // over a 240 Hz tick, independent of the structural partition.
                auto rules=system.GetPhysicsSettings();
                rules.mBaumgarte=-std::expm1(std::log(.8f)*dt/br_baseline::dt);
                system.SetPhysicsSettings(rules);
                structure->facade=facades;
                for(int i=0;i<2;i++)structure->pressure[i]=tyres[i].pressure_kpa;
                structure->begin(dt,br::road_rider_motion(*controller()).torso_offset);
                advance(in);
                structure->end(dt);
                previous_dt=dt;
                left-=dt;
                for(int i=0;i<2;i++){
                    auto* w=constraint->GetWheel(i);
                    if(w->HasContact())impulses[i]+=Vec3(w->GetSuspensionLambda(),w->GetLongitudinalLambda(),w->GetLateralLambda());
                }
            }
        }
        ++tick;
    }
private:
    void advance(const Control& in){
        in.validate();
        if(tick==std::numeric_limits<std::uint64_t>::max())throw std::overflow_error("baseline tick overflow");
        // Positive BergamoRide command = left; Jolt input is named right.
        // Confirm sign on the common ground before admission.
        auto& engine=controller()->GetEngine();
        double acceleration=in.throttle,shaft_w=0.;
        bool burned_fuel=false;
        br::zontes_candidate::IgnitionAction action;
        const bool wired=!structure||(structure->connected(structure01::Motor)&&structure->connected(structure01::Bars));
        const double twist=wired?in.throttle:0.;
        const br::zontes_candidate::IgnitionInput command{in.powered&&wired,in.kill_enabled&&wired,in.starter&&wired,in.stand_down,in.gear,in.clutch,twist,thermal.fuel_l};
        const auto params=br::zontes_candidate::parameters();
        if(candidate_powertrain){
            action=br::zontes_candidate::ignition_before(ignition,command,params,engine.GetAngularVelocity(),engine.GetTorque(1.f));
            const br::zontes_candidate::ElectricalInput loads{
                in.powered&&wired,ignition.starter_active,in.front>0.||in.rear>0.,thermal.fan,in.lamps,engine.GetAngularVelocity()};
            electrical=br::zontes_candidate::electrical_step(electrical,loads,params,dt);
            ignition.starter_active=ignition.starter_active&&electrical.starter_a>0.01;
            if(electrical.brownout){
                ignition.firing=false;ignition.cutoff=true;
                action.enabled=false;action.acceleration=0.;
            }
            acceleration=action.acceleration;
            burned_fuel=ignition.firing;
            double shaft_nm=engine.GetTorque(static_cast<float>(acceleration));
            double shaft_omega=engine.GetAngularVelocity();
            // One crank: electrical starter torque and alternator drag are
            // applied to Jolt, replacing the former ideal starter torque.
            const double electrical_nm=electrical.starter_nm-electrical.generator_nm;
            if(road_dynamics){
                shaft_nm=br::prepare_road_crank(*controller(),twist,ignition.firing,electrical_nm,dt);
                burned_fuel=ignition.firing&&!br::road_crank_motion(*controller()).limiter;
                shaft_omega=engine.GetAngularVelocity();
                acceleration=0.;
            }else if(electrical_nm!=0.)engine.ApplyTorque(static_cast<float>(electrical_nm),dt);
            shaft_w=std::clamp(shaft_nm*shaft_omega,0.,br::zontes_candidate::max_crank_power_w);
        }
        double front=in.front,rear=in.rear;
        if(candidate_powertrain){
            const auto v=system.GetBodyInterface().GetLinearVelocity(bike);
            abs_controller.arm(in.powered,abs_enabled,std::hypot(v.GetX(),v.GetZ()));
            double demands[2]={front,rear};
            if(response02){
                const auto q=system.GetBodyInterface().GetRotation(bike);
                const double speed=v.Dot(q*Vec3::sAxisZ());
                road_weight=br::response::road_weight(speed);
                bank=std::atan2(-(q*Vec3::sAxisX()).GetY(),(q*Vec3::sAxisY()).GetY());
                const double weight=br::response::braking_weight(speed);
                double force=0.;
                for(unsigned i=0;i<2;++i){
                    const auto* w=constraint->GetWheel(i);
                    const double load=started()&&w->HasContact()?std::max(0.f,w->GetSuspensionLambda()/previous_dt):0.;
                    const double capacity=i==0?chassis_setup.front_brake_nm:chassis_setup.rear_brake_nm;
                    const double r=w->GetSettings()->mRadius;
                    demands[i]=lines[i].update(demands[i],load,r,capacity,bank,weight,abs_controller.armed,dt);
                    if(physics03){
                        if(demands[i]<.001 && (i==0?in.front:in.rear)==0.)
                            demands[i]=lines[i].pressure=0.;
                        demands[i]*=tyres[i].brake_factor();
                    }
                    force+=demands[i]*capacity/r;
                }
                if(abs_controller.armed){
                    // Keep the total limit through standstill. Fading the limit
                    // at ABS cut-out produces a second pitch impulse.
                    const double scale=br::response::lift_scale(force,zontes_running_mass+zontes_rider_mass,
                        zontes_wheelbase,.80);
                    for(auto& d:demands)d*=scale;
                }
            }
            for(unsigned i=0;i<2;++i){
                const auto* w=constraint->GetWheel(i);
                const bool contact=started()&&w->HasContact();
                double speed_at_wheel=0.;
                if(contact){
                    const auto rel=structure01::Ports::body(*constraint,w)->GetPointVelocity(w->GetContactPosition())-w->GetContactPointVelocity();
                    speed_at_wheel=rel.Dot(w->GetContactLongitudinal());
                }
                const double wheel_speed=w->GetAngularVelocity()*w->GetSettings()->mRadius;
                const auto applied=abs_controller.modulate(i,contact,speed_at_wheel,wheel_speed,demands[i],dt);
                if(i==0)front=applied;else rear=applied;
            }
        }
        if(candidate_powertrain){
            update_feet(in);
            grip_limits={};
            const auto v=system.GetBodyInterface().GetLinearVelocity(bike);
            const float airspeed=v.Length();
            aero_force_n=br::zontes_candidate::drag_force(airspeed);
            if(airspeed>1.e-5f)system.GetBodyInterface().AddForce(bike,-v*(static_cast<float>(aero_force_n)/airspeed));
            for(unsigned axle=0;axle<2;++axle){
                auto* w=static_cast<WheelWV*>(constraint->GetWheel(axle));
                const auto* settings=w->GetSettings();
                // Previous-step support impulse is a load estimate, not a sensor.
                const double load=started()&&w->HasContact()?std::max(0.,static_cast<double>(w->GetSuspensionLambda())/previous_dt):0.;
                rolling_torque_nm[axle]=br::zontes_candidate::rolling_torque(w->GetAngularVelocity(),load,settings->mRadius,settings->mInertia,dt);
                if(physics03){
                    const double stop=std::abs(w->GetAngularVelocity())*settings->mInertia/dt;
                    rolling_torque_nm[axle]=std::clamp(rolling_torque_nm[axle]*tyres[axle].rolling_scale,-stop,stop);
                }
                w->ApplyTorque(static_cast<float>(rolling_torque_nm[axle]),dt);
            }
        }
        if(structure){
            if(!structure->connected(structure01::Front)||!structure->connected(structure01::Bars))front=0;
            if(!structure->connected(structure01::Rear)||!structure->pivot_path)rear=0;
        }
        // Jolt alone owns tyre contact forces, brake impulses and load transfer.
        controller()->SetDriverInput(static_cast<float>(acceleration),static_cast<float>(-in.steer),
            static_cast<float>(front),static_cast<float>(rear));
        if(road_rider)br::set_road_rider_turn(*controller(),static_cast<float>(in.steer),
            static_cast<float>((in.front*chassis_setup.front_brake_nm/zontes_front_radius+
                in.rear*chassis_setup.rear_brake_nm/zontes_rear_radius)/((zontes_running_mass+zontes_rider_mass)*9.81)));
        controller()->GetTransmission().Set(static_cast<int>(in.gear),structure&&!structure->drive()?0.f:static_cast<float>(in.clutch));
        const std::array<float,2> spins{constraint->GetWheel(0)->GetAngularVelocity(),
                                        constraint->GetWheel(1)->GetAngularVelocity()};
        if(structure){
            auto crank=br::road_crank_motion(*controller());
            structure->power(dt,crank.combustion_nm-crank.losses_nm+electrical.starter_nm-electrical.generator_nm,rolling_torque_nm,front,rear,aero_force_n);
        }
        const auto e=system.Update(dt,1,&temp,&jobs);
        if(e!=EPhysicsUpdateError::None)throw std::runtime_error("baseline Jolt update failed");
        if(physics03){
            for(unsigned i=0;i<2;++i){
                auto& tyre=tyres[i];
                auto* w=static_cast<WheelWV*>(constraint->GetWheel(i));
                double vx=0.,vy=0.,load=0.,fx=0.,fy=0.;
                if(w->HasContact()){
                    const auto rel=structure01::Ports::body(*constraint,w)->GetPointVelocity(w->GetContactPosition())-w->GetContactPointVelocity();
                    vx=rel.Dot(w->GetContactLongitudinal());
                    vy=rel.Dot(w->GetContactLateral());
                    load=w->GetSuspensionLambda()/dt;
                    fx=w->GetLongitudinalLambda()/dt;
                    fy=w->GetLateralLambda()/dt;
                    if(lock_hold[i]>0.){
                        const auto* settings=w->GetSettings();
                        const double impulse=br::contact::unlock_impulse(w->GetLongitudinalLambda(),lock_hold[i],
                            settings->mRadius,settings->mInertia,vx);
                        w->ApplyTorque(static_cast<float>(impulse/dt),dt);
                        w->mBrakeImpulse=static_cast<float>(lock_hold[i]);
                    }
                    const double scaled=load*grip_limits[i].load_factor;
                    const double mx=w->mCombinedLongitudinalFriction,my=w->mCombinedLateralFriction;
                    tyre.utilization=scaled>.01&&mx>0.&&my>0.?std::hypot(fx/mx,fy/my)/scaled:0.;
                }
                const double brake=i==0?front*chassis_setup.front_brake_nm:rear*chassis_setup.rear_brake_nm;
                tyre.advance(load,vx,vy,w->GetAngularVelocity(),fx,fy,rolling_torque_nm[i],brake,spins[i],dt);
            }
        }
        if(candidate_powertrain){
            const auto v=system.GetBodyInterface().GetLinearVelocity(bike);
            const auto q=system.GetBodyInterface().GetRotation(bike);
            const bool forward=v.Dot(q*Vec3::sAxisZ())>0.f&&constraint->GetWheel(1)->GetAngularVelocity()>0.f;
            br::zontes_candidate::ignition_after(ignition,command,action,params,engine.GetAngularVelocity(),forward);
            thermal=br::zontes_candidate::thermal_step(thermal,shaft_w,std::hypot(v.GetX(),v.GetZ()),dt,burned_fuel);
            if(thermal.fuel_l<=0.)ignition.firing=false;
        }
        steer_command=in.steer;throttle_command=in.throttle;front_command=in.front;rear_command=in.rear;
        gear_command=in.gear;clutch_command=in.clutch;
    }
public:
    std::uint64_t current_tick() const{return tick;}
    bool uses_candidate_powertrain() const{return candidate_powertrain;}
    // Simulation experiments only. Conditions are immutable after launch.
    bool configure_contact(double front_kpa,double rear_kpa,double grip){
        if(!physics03||tick!=0||!(front_kpa>=150.&&front_kpa<=330.&&rear_kpa>=150.&&rear_kpa<=330.
                                 &&grip>=.3&&grip<=1.2))return false;
        tyres[0].setup(false,zontes_front_radius,zontes_front_width,front_kpa);
        tyres[1].setup(true,zontes_rear_radius,zontes_rear_width,rear_kpa);
        surface_grip=grip;
        return true;
    }
    double surface_scale() const{return surface_grip;}
    bool uses_physics03() const{return physics03;}
    const br::contact::Tyre& tyre(unsigned i) const{return tyres.at(i);}
    bool uses_response02() const{return response02;}
    double damping(unsigned axle) const{return structure?structure->damper(axle):constraint->GetWheel(axle)->GetSettings()->mSuspensionSpring.mDamping;}
    bool uses_road_dynamics() const{return road_dynamics;}
    const br::zontes_candidate::ThermalState& thermal_state() const{return thermal;}
    const br::zontes_candidate::IgnitionState& ignition_state() const{return ignition;}
    const br::zontes_candidate::ElectricalState& electrical_state() const{return electrical;}
    const auto& foot_support_state() const{return feet_support;}
    const br::zontes_candidate::ChassisSetup& suspension_setup() const{return chassis_setup;}
    const br::zontes_candidate::AbsController& abs_state() const{return abs_controller;}
    bool candidate_abs_enabled() const{return abs_enabled;}
    double candidate_aero_force() const{return aero_force_n;}
    const auto& candidate_rolling_torque() const{return rolling_torque_nm;}
    const auto& candidate_grip_limits() const{return grip_limits;}
    Snapshot snapshot(){
        const auto& bi=system.GetBodyInterface();
        const auto q=bi.GetRotation(bike);
        const auto up=q*Vec3::sAxisY(),left=q*Vec3::sAxisX();
        Snapshot s;
        s.tick=tick;s.assist=lean_assist;s.chassis={vector(bi.GetPosition(bike)),rotation(q)};
        s.velocity=vector(bi.GetLinearVelocity(bike));s.angular_velocity=vector(bi.GetAngularVelocity(bike));
        s.lean=std::atan2(-left.GetY(),up.GetY());
        if(road_rider){
            const auto rider=br::road_rider_motion(*controller());
            s.requested_lean=rider.lean_request;
            s.rider_offset=rider.torso_offset;
            s.lateral_acceleration=rider.lateral_acceleration;
            s.steering_torque=rider.steering_torque;
            if(road_dynamics){
                s.crank=br::road_crank_motion(*controller());
                if(s.crank.ratio!=0.)
                    s.crank.clutch_slip_rad_s=controller()->GetEngine().GetAngularVelocity()-
                        s.crank.ratio*constraint->GetWheel(1)->GetAngularVelocity();
            }
        }
        s.rpm=controller()->GetEngine().GetCurrentRPM();
        s.gear=controller()->GetTransmission().GetCurrentGear();
        s.clutch=controller()->GetTransmission().GetClutchFriction();
        s.command={steer_command,throttle_command,front_command,rear_command,clutch_command,gear_command};
        for(double x:{s.lean,s.rpm,s.clutch})if(!std::isfinite(x))throw std::runtime_error("nonfinite baseline state");
        for(unsigned i=0;i<2;++i){
            const auto* w=constraint->GetWheel(i);
            auto& out=s.wheels[i];
            // Godot cylinder has its axle along local Y; use local Z as
            // the reference up direction for Jolt's wheel-model transform.
            const auto transform=constraint->GetWheelWorldTransform(i,Vec3::sAxisY(),Vec3::sAxisZ());
            out.pose={vector(transform.GetTranslation()),rotation(transform.GetQuaternion())};
            out.evaluated=tick>0;out.contact=out.evaluated&&w->HasContact();
            out.spin=w->GetAngularVelocity();out.steer=w->GetSteerAngle();out.suspension=w->GetSuspensionLength();
            if(structure){
                out.steer=i?0.f:structure->steer();
                out.suspension=structure->travel(i);
                auto& hub=structure->state[i?structure01::Rear:structure01::Front];
                out.pose.position=vector(hub.p);
                if(!structure->rolling(i)){
                    out.contact=false;
                    out.pose.rotation=rotation(hub.q*Quat::sRotation(Vec3::sAxisX(),w->GetRotationAngle())*
                        Quat::sRotation(Vec3::sAxisZ(),JPH_PI/2));
                }
            }
            if(out.contact){
                out.normal_lambda=w->GetSuspensionLambda();out.longitudinal_lambda=w->GetLongitudinalLambda();out.lateral_lambda=w->GetLateralLambda();
                if(structure){
                    out.normal_lambda=impulses[i].GetX();
                    out.longitudinal_lambda=impulses[i].GetY();
                    out.lateral_lambda=impulses[i].GetZ();
                }
                out.point=vector(w->GetContactPosition());out.normal=vector(w->GetContactNormal());
                const auto relative=structure01::Ports::body(*constraint,w)->GetPointVelocity(w->GetContactPosition())-w->GetContactPointVelocity();
                const double longitudinal=relative.Dot(w->GetContactLongitudinal());
                out.longitudinal_slip=(out.spin*w->GetSettings()->mRadius-longitudinal)/std::max(1.,std::abs(longitudinal));
                out.slip_angle=std::atan2(relative.Dot(w->GetContactLateral()),std::max(.25,std::abs(longitudinal)));
                const auto id=w->GetContactBodyID();
                out.contact_surface=id==ground?1u:id==support?2u:is_terrain(id)?3u:0u;
                if(out.contact_surface==0)throw std::runtime_error("unexpected native wheel contact body");
                BodyLockRead lock(system.GetBodyLockInterface(),id);
                if(!lock.Succeeded())throw std::runtime_error("native wheel contact body unavailable");
                // All support bodies are created exclusively by
                // make_canonical_static_shape, with per-triangle user data.
                const auto* shape=static_cast<const MeshShape*>(lock.GetBody().GetShape());
                out.contact_triangle=shape->GetTriangleUserData(w->GetContactSubShapeID());
            }
            for(double x:{out.spin,out.steer,out.suspension,out.normal_lambda,out.longitudinal_lambda,out.lateral_lambda})
                if(!std::isfinite(x))throw std::runtime_error("nonfinite baseline wheel state");
        }
        return s;
    }
};
}

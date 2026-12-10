// SPDX-License-Identifier: GPL-3.0-only
// Adapter to pinned Jolt MIT vehicle API. No upstream implementation copied.
// See docs/C02-jolt-bike-baseline.md and upstream/reference-lock.json.
#include <Jolt/Jolt.h>
#include <Jolt/Core/TempAllocator.h>
#include <Jolt/Core/JobSystemThreadPool.h>
#include <Jolt/Physics/PhysicsSystem.h>
#include <Jolt/Physics/Body/BodyCreationSettings.h>
#include <Jolt/Physics/Body/Body.h>
#include <Jolt/Physics/Collision/Shape/BoxShape.h>
#include <Jolt/Physics/Collision/RayCast.h>
#include <Jolt/Physics/Collision/CastResult.h>
#include <Jolt/Physics/Collision/NarrowPhaseQuery.h>
#include <Jolt/Physics/Vehicle/VehicleConstraint.h>
#include <Jolt/Physics/Vehicle/VehicleCollisionTester.h>
#include <Jolt/Physics/Vehicle/MotorcycleController.h>
#include "jolt_runtime.hpp"
#include "jolt_mesh_shape.hpp"
#include "tire_mesh_support.hpp"
#include "drivetrain.hpp"
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <locale>
#include <stdexcept>
#include <string>
namespace {
using namespace JPH;
constexpr ObjectLayer ground_layer=0,bike_layer=1;
constexpr float dt=1.f/240.f, mass=241.f, wheelbase=1.4f, radius=.30f, rake=25.f*JPH_PI/180.f;
class Broad final:public BroadPhaseLayerInterface {
public:
    uint GetNumBroadPhaseLayers() const override{return 2;}
    BroadPhaseLayer GetBroadPhaseLayer(ObjectLayer l) const override{return BroadPhaseLayer(static_cast<uint8>(l));}
#if defined(JPH_EXTERNAL_PROFILE) || defined(JPH_PROFILE_ENABLED)
    const char* GetBroadPhaseLayerName(BroadPhaseLayer l) const override{return l==BroadPhaseLayer(0)?"ground":"bike";}
#endif
};
class Pair final:public ObjectLayerPairFilter {
public:bool ShouldCollide(ObjectLayer a,ObjectLayer b) const override{return a!=b;}
};
class ObjectBroad final:public ObjectVsBroadPhaseLayerFilter {
public:bool ShouldCollide(ObjectLayer a,BroadPhaseLayer b) const override{return (a==ground_layer&&b==BroadPhaseLayer(1))||(a==bike_layer&&b==BroadPhaseLayer(0));}
};
struct Control {
    double steer{},throttle{},front{},rear{},clutch{};
    unsigned gear{};
    void validate() const{
        const auto unit=[](double x){return std::isfinite(x)&&x>=0&&x<=1;};
        if(!std::isfinite(steer)||std::abs(steer)>1||!unit(throttle)||!unit(front)||!unit(rear)||!unit(clutch)||gear>6)
            throw std::invalid_argument("invalid baseline controls");
    }
};
template<class V> void vec(const V& v){
    if(!std::isfinite(v.GetX())||!std::isfinite(v.GetY())||!std::isfinite(v.GetZ()))
        throw std::runtime_error("nonfinite baseline vector");
    std::cout<<'['<<v.GetX()<<','<<v.GetY()<<','<<v.GetZ()<<']';
}
class Baseline {
    Broad broad;
    Pair pair;
    ObjectBroad object_broad;
    TempAllocatorImpl temp{16*1024*1024};
    JobSystemThreadPool jobs{cMaxPhysicsJobs,cMaxPhysicsBarriers,1};
    PhysicsSystem system;
    BodyID ground, bike;
    Ref<VehicleConstraint> constraint;
    bool attached{},listening{},lean_assist{};
    unsigned tick{};
    double steer_command{},throttle_command{},front_command{},rear_command{},clutch_command{};
    unsigned gear_command{};
    MotorcycleController* controller(){return static_cast<MotorcycleController*>(constraint->GetController());}
    void clear(){
        if(listening)system.RemoveStepListener(constraint.GetPtr());
        if(attached)system.RemoveConstraint(constraint.GetPtr());
        constraint=nullptr;
        auto& bi=system.GetBodyInterface();
        for(const auto body:{bike,ground})if(!body.IsInvalid()){bi.RemoveBody(body);bi.DestroyBody(body);}
    }
public:
    Baseline(const br::WorldMesh& mesh,double speed,bool assist):lean_assist(assist){
        if(!std::isfinite(speed)||speed<0||speed>20)throw std::invalid_argument("invalid initial speed");
        br::validate_diagnostic_mesh(mesh);
        if(mesh.version!=2||mesh.origin.east!=0||mesh.origin.north!=0||mesh.origin.height!=0)
            throw std::invalid_argument("synthetic v2 local mesh required");
        system.Init(64,0,512,512,broad,object_broad,pair);
        system.SetGravity(Vec3(0,-9.81f,0));
        auto& bi=system.GetBodyInterface();
        try{
            const auto shape=br::make_canonical_static_shape(mesh);
            BodyCreationSettings gs(shape.GetPtr(),RVec3::sZero(),Quat::sIdentity(),EMotionType::Static,ground_layer);
            gs.mFriction=.65f;gs.mRestitution=0;
            ground=bi.CreateAndAddBody(gs,EActivation::DontActivate);
            if(ground.IsInvalid())throw std::runtime_error("ground allocation failed");
            system.OptimizeBroadPhase();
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
            // Jolt vehicle local +Z forward; yaw +90 maps forward to world +X.
            const auto orientation=Quat::sRotation(Vec3::sAxisY(),JPH_PI/2);
            BodyCreationSettings bs(new BoxShape(Vec3(.15f,.19f,.38f)),RVec3(10.7,.80,0),orientation,EMotionType::Dynamic,bike_layer);
            bs.mOverrideMassProperties=EOverrideMassProperties::CalculateInertia;
            bs.mMassPropertiesOverride.mMass=mass;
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
            const auto setup=[](WheelSettingsWV* w,bool is_front){
                constexpr float nominal=.40f;
                w->mRadius=radius;w->mWidth=.11f;
                w->mSuspensionDirection=is_front?Vec3(0,-std::cos(rake),std::sin(rake)):Vec3(0,-1,0);
                w->mSteeringAxis=-w->mSuspensionDirection;
                w->mPosition=Vec3(0,-.49f,is_front?wheelbase/2:-wheelbase/2)-nominal*w->mSuspensionDirection;
                w->mSuspensionMinLength=.30f;w->mSuspensionMaxLength=.50f;
                w->mSuspensionSpring.mFrequency=is_front?1.5f:2.f;
                w->mSuspensionSpring.mDamping=.5f;
                w->mMaxSteerAngle=is_front?35.f*JPH_PI/180.f:0.f;
                w->mMaxBrakeTorque=is_front?100.f:0.f;
                w->mMaxHandBrakeTorque=is_front?0.f:60.f;
                w->mInertia=.5f*(is_front?10.f:12.f)*radius*radius;
                w->mAngularDamping=0;
            };
            setup(front,true);setup(rear,false);
            auto* cs=new MotorcycleControllerSettings;
            vs.mController=cs;
            const br::DriveParameters p;
            cs->mMaxLeanAngle=.48f;
            cs->mEngine.mMaxTorque=static_cast<float>(p.peak_torque_nm);
            cs->mEngine.mMinRPM=static_cast<float>(p.idle_rad_s*VehicleEngine::cAngularVelocityToRPM);
            cs->mEngine.mMaxRPM=static_cast<float>(p.redline_rad_s*VehicleEngine::cAngularVelocityToRPM);
            cs->mEngine.mInertia=static_cast<float>(p.inertia_kg_m2);
            cs->mEngine.mAngularDamping=static_cast<float>(p.viscous_drag_nm_s/p.inertia_kg_m2);
            cs->mTransmission.mMode=ETransmissionMode::Manual;
            cs->mTransmission.mGearRatios.clear();
            for(const auto ratio:p.gear_ratios)cs->mTransmission.mGearRatios.push_back(static_cast<float>(ratio));
            cs->mTransmission.mReverseGearRatios.clear();
            cs->mTransmission.mClutchStrength=static_cast<float>(p.clutch_damping_nm_s);
            cs->mDifferentials.resize(1);
            cs->mDifferentials[0].mLeftWheel=-1;cs->mDifferentials[0].mRightWheel=1;
            cs->mDifferentials[0].mDifferentialRatio=static_cast<float>(p.final_ratio);
            constraint=new VehicleConstraint(*body,vs);
            constraint->SetVehicleCollisionTester(new VehicleCollisionTesterCastCylinder(bike_layer,1.f));
            controller()->EnableLeanController(assist);
            controller()->EnableLeanSteeringLimit(assist);
            system.AddConstraint(constraint.GetPtr());attached=true;
            system.AddStepListener(constraint.GetPtr());listening=true;
            bi.SetLinearAndAngularVelocity(bike,Vec3(static_cast<float>(speed),0,0),Vec3::sZero());
            for(auto* wheel:constraint->GetWheels())wheel->SetAngularVelocity(static_cast<float>(speed)/radius);
            controller()->GetEngine().SetCurrentRPM(cs->mEngine.mMinRPM);
            controller()->GetTransmission().Set(0,0);
            system.OptimizeBroadPhase();
        }catch(...){clear();throw;}
    }
    ~Baseline(){clear();}
    Baseline(const Baseline&)=delete;
    Baseline& operator=(const Baseline&)=delete;
    void step(const Control& in){
        in.validate();
        // Positive BergamoRide command = left; Jolt input is named right.
        // Confirm sign on the common ground before admission.
        controller()->SetDriverInput(static_cast<float>(in.throttle),static_cast<float>(-in.steer),
            static_cast<float>(in.front),static_cast<float>(in.rear));
        controller()->GetTransmission().Set(static_cast<int>(in.gear),static_cast<float>(in.clutch));
        const auto e=system.Update(dt,1,&temp,&jobs);
        if(e!=EPhysicsUpdateError::None)throw std::runtime_error("baseline Jolt update failed");
        ++tick;
        steer_command=in.steer;throttle_command=in.throttle;front_command=in.front;rear_command=in.rear;
        gear_command=in.gear;clutch_command=in.clutch;
    }
    void emit(){
        const auto& bi=system.GetBodyInterface();
        const auto q=bi.GetRotation(bike);
        const auto up=q*Vec3::sAxisY(),left=q*Vec3::sAxisX();
        const auto roll=std::atan2(-left.GetY(),up.GetY());
        const auto rpm=controller()->GetEngine().GetCurrentRPM();
        if(!std::isfinite(roll)||!std::isfinite(rpm)||!std::isfinite(q.GetX())||!std::isfinite(q.GetY())||
            !std::isfinite(q.GetZ())||!std::isfinite(q.GetW()))throw std::runtime_error("nonfinite baseline state");
        std::cout<<"{\"scope\":\"jolt_vehicle_comparison\",\"gameplay_verified\":false,\"zontes_admitted\":false"
            <<",\"tick\":"<<tick<<",\"station\":1,\"mass_kg\":"<<mass
            <<",\"lean_assist\":"<<(lean_assist?"true":"false")<<",\"pitch_roll_limit\":false"
            <<",\"position\":";vec(bi.GetPosition(bike));
        std::cout<<",\"linear_velocity\":";vec(bi.GetLinearVelocity(bike));
        std::cout<<",\"angular_velocity\":";vec(bi.GetAngularVelocity(bike));
        std::cout<<",\"rotation_xyzw\":["<<q.GetX()<<','<<q.GetY()<<','<<q.GetZ()<<','<<q.GetW()<<']'
            <<",\"lean_rad\":"<<roll<<",\"engine_rpm\":"<<rpm
            <<",\"gear\":"<<controller()->GetTransmission().GetCurrentGear()
            <<",\"clutch\":"<<controller()->GetTransmission().GetClutchFriction()
            <<",\"controls\":{\"steer\":"<<steer_command<<",\"throttle\":"<<throttle_command
            <<",\"front_brake\":"<<front_command<<",\"rear_brake\":"<<rear_command
            <<",\"gear\":"<<gear_command<<",\"clutch\":"<<clutch_command<<"},\"wheels\":[";
        for(unsigned i=0;i<2;++i){
            const auto* w=constraint->GetWheel(i);
            const auto contact=tick>0&&w->HasContact();
            for(double x:{w->GetAngularVelocity(),w->GetSteerAngle(),w->GetSuspensionLength(),
                w->GetSuspensionLambda(),w->GetLongitudinalLambda(),w->GetLateralLambda()})
                if(!std::isfinite(x))throw std::runtime_error("nonfinite baseline wheel state");
            if(i)std::cout<<',';
            std::cout<<"{\"contact\":"<<(contact?"true":"false")<<",\"evaluated\":"<<(tick?"true":"false")
                <<",\"spin_rad_s\":"<<w->GetAngularVelocity()<<",\"steer_rad\":"<<w->GetSteerAngle()
                <<",\"suspension_m\":"<<w->GetSuspensionLength()
                <<",\"suspension_lambda_nms\":"<<(contact?w->GetSuspensionLambda():0)
                <<",\"longitudinal_lambda_nms\":"<<(contact?w->GetLongitudinalLambda():0)
                <<",\"lateral_lambda_nms\":"<<(contact?w->GetLateralLambda():0);
            if(contact){std::cout<<",\"point\":";vec(w->GetContactPosition());std::cout<<",\"normal\":";vec(w->GetContactNormal());}
            std::cout<<'}';
        }
        std::cout<<"]}\n";
    }
};
double number(const char* x){
    std::size_t end=0;const auto value=std::stod(x,&end);
    if(end!=std::string(x).size()||!std::isfinite(value))throw std::invalid_argument("invalid numeric argument");
    return value;
}
}
int main(int argc,char** argv){
    try{
        bool assist=false;
        if(argc>1&&std::string(argv[argc-1])=="--lean-assist"){assist=true;--argc;}
        if(argc!=4&&argc!=10)throw std::invalid_argument("usage: br_jolt_bike_runner MESH TICKS SPEED [STEER THROTTLE FRONT_BRAKE REAR_BRAKE GEAR CLUTCH] [--lean-assist]");
        const double count=number(argv[2]),speed=number(argv[3]);
        if(count<0||count>2400||std::floor(count)!=count)throw std::invalid_argument("tick count outside budget");
        Control input;
        if(argc==10){
            const auto gear=number(argv[8]);
            if(gear<0||gear>6||std::floor(gear)!=gear)throw std::invalid_argument("invalid gear");
            input={number(argv[4]),number(argv[5]),number(argv[6]),number(argv[7]),number(argv[9]),static_cast<unsigned>(gear)};
        }
        input.validate();
        std::ifstream in(argv[1],std::ios::binary|std::ios::ate);
        if(!in)throw std::runtime_error("cannot open mesh");
        const auto n=in.tellg();
        if(n<static_cast<std::streamoff>(br::mesh_header_bytes)||n>static_cast<std::streamoff>(br::mesh_max_bytes))
            throw std::invalid_argument("mesh byte budget exceeded");
        std::vector<std::uint8_t> bytes(static_cast<std::size_t>(n));
        in.seekg(0);
        if(!in.read(reinterpret_cast<char*>(bytes.data()),static_cast<std::streamsize>(bytes.size())))
            throw std::runtime_error("mesh read failed");
        br::ensure_jolt_runtime();
        Baseline world(br::decode_diagnostic_mesh(bytes),speed,assist);
        std::cout.imbue(std::locale::classic());std::cout<<std::setprecision(17);
        world.emit();
        for(unsigned i=0;i<static_cast<unsigned>(count);++i){
            auto c=input;if(i==0)c.clutch=0;
            world.step(c);
            if((i+1)%24==0||i+1==static_cast<unsigned>(count))world.emit();
        }
    }catch(const std::exception& e){std::cerr<<"baseline rejected: "<<e.what()<<'\n';return 1;}
}

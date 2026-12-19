// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <Jolt/Jolt.h>
#include <Jolt/Physics/PhysicsSystem.h>
#include <Jolt/Physics/Body/BodyCreationSettings.h>
#include <Jolt/Physics/Collision/GroupFilterTable.h>
#include <Jolt/Physics/Collision/Shape/BoxShape.h>
#include <Jolt/Physics/Collision/Shape/CylinderShape.h>
#include <Jolt/Physics/Collision/Shape/RotatedTranslatedShape.h>
#include <Jolt/Physics/Constraints/HingeConstraint.h>
#include <Jolt/Physics/Vehicle/VehicleCollisionTester.h>
#include <Jolt/Physics/Vehicle/VehicleConstraint.h>
#include "axle_port.hpp"
#include <array>
#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <vector>

namespace structure01 {
using namespace JPH;
enum Part {Frame,Motor,Tank,Tail,Head,Yoke,Bars,Fork,Front,Pivot,Arm,Rear,Torso,N};
struct Station {const char* name; float mass; Vec3 p,inertia,box;};
// SI. Local datum as in Physics 03. Positions relative to the rear contact
// patch in the asset, translated to the frame datum here. Boxes are half sizes.
inline const Vec3 origin(0,.8f,.6775f);
inline const Station parts[N]={
 {"frame",69,origin,{6,5,3},{.105f,.10f,.14f}}, // 30 kg frame and services + 39 pelvis/legs
 {"engine",34,{0,.466f,.74f},{.93f,.81f,.72f},{.14f,.155f,.145f}},
 {"tank",18,{0,.78f,.915f},{.45f,.48f,.33f},{.115f,.09f,.12f}},
 {"tail",9,{0,.832f,.202f},{.56f,.54f,.11f},{.09f,.055f,.235f}},
 {"head",6,{0,.76f,1.10f},{.11f,.09f,.08f},{.05f,.075f,.05f}},
 {"yoke",5,{0,.807f,1.15f},{.105f,.085f,.097f},{.122f,.085f,.045f}},
 {"bars",3,{0,.994f,1.04f},{.045f,.16f,.16f},{.354f,.028f,.037f}},
 {"fork",7,{0,.564f,1.23f},{.29f,.112f,.285f},{.108f,.144f,.038f}},
 {"front",10,{0,.3029f,1.355f},{.429f,.225f,.225f},{.055f,.282f,.282f}},
 {"pivot",6,{0,.389f,.571f},{.105f,.122f,.118f},{.13f,.069f,.06f}},
 {"arm",10,{0,.355f,.31f},{.31f,.42f,.156f},{.135f,.04f,.16f}},
 {"rear",12,{0,.3169f,0},{.565f,.3f,.3f},{.065f,.296f,.296f}},
 {"torso",36,{0,1.126f,.63f},{1.72f,.81f,1.59f},{.145f,.19f,.104f}}
};
struct Section {
 float axial,shear,bend,twist,loss; // N/m, N/m, Nm/rad, Nm/rad, seconds
};
inline const Section rail{650000,390000,48000,32000,.00022f},
 weld{820000,530000,62000,41000,.00021f},
 bolt{480000,330000,23000,16000,.00025f},
 tube{570000,320000,30000,18000,.00021f},
 trim{190000,125000,7800,5200,.00032f};
struct State {
 RVec3 p; Quat q; Vec3 v,w;
 Vec3 velocity(RVec3Arg x)const{return v+w.Cross(Vec3(x-p));}
};
struct Wrench {Vec3 f,t; RVec3 at;};
struct Beam {
 Part a,b;
 Section s;
 Vec3 anchor,axis;
 Beam(Part i,Part j,Section k,Vec3 point,Vec3 direction):a(i),b(j),s(k),anchor(point),axis(direction.Normalized()){}
 // Both section ends extrapolate to one material interface. Evaluate
 // objective rates at the same spatial point, including rotational transport.
 Wrench evaluate(const State& x,const State& y)const{
  auto pa=x.p+RVec3(x.q*(anchor-parts[a].p));
  auto pb=y.p+RVec3(y.q*(anchor-parts[b].p));
  auto mid=(pa+pb)*.5;
  auto q=x.q.SLERP(y.q,.5f);
  Vec3 gap=q.Conjugated()*Vec3(pb-pa);
  auto rel=(y.q*x.q.Conjugated()).EnsureWPositive();
  float n=rel.GetXYZ().Length();
  Vec3 rot=q.Conjugated()*rel.GetXYZ()*(n>1.e-6f?2*std::atan2(n,rel.GetW())/n:2.f);
  auto stress=[&](Vec3 d,float k,float l){return q*(l*d+(k-l)*axis.Dot(d)*axis);};
  return {stress(gap+s.loss*(q.Conjugated()*(y.velocity(mid)-x.velocity(mid))),s.axial,s.shear),
          stress(rot+s.loss*(q.Conjugated()*(y.w-x.w)),s.twist,s.bend),mid};
 }
 float bound(Part i,float radius)const{
  const auto& p=parts[i];
  return 2*(std::max(s.axial,s.shear)*(1/p.mass+radius*radius/p.inertia.ReduceMin())+
            std::max(s.bend,s.twist)/p.inertia.ReduceMin());
 }
};
inline std::vector<Beam> assembly(){
 const auto X=Vec3::sAxisX(),Y=Vec3::sAxisY(),Z=Vec3::sAxisZ();
 const Vec3 rake(0,.906308f,-.422618f);
 std::vector<Beam> beams;
 auto add=[&](Part a,Part b,Section s,Vec3 point,Vec3 axis){beams.emplace_back(a,b,s,point,axis);};
 for(float side:{-.09f,.09f}){
  add(Frame,Head,rail,{side,.73f,.982f},Z);
  add(Frame,Pivot,rail,{side,.57f,.581f},Y);
  add(Frame,Tail,bolt,{side,.757f,.454f},X);
  add(Frame,Motor,bolt,{side,.6f,.811f},X);
  add(Pivot,Motor,bolt,{side,.44f,.614f},X);
  add(Yoke,Fork,tube,{side,.711f,1.16f},rake);
  add(Fork,Front,weld,{side,.358f,1.33f},X);
  add(Pivot,Arm,weld,{side,.389f,.571f},X);
  add(Arm,Rear,weld,{side,.325f,.081f},X);
 }
 add(Frame,Tank,trim,{0,.782f,.841f},Y);
 add(Head,Yoke,weld,{0,.733f,1.136f},rake);
 add(Head,Yoke,weld,{0,.928f,1.045f},rake);
 add(Yoke,Bars,trim,{0,.942f,1.06f},X);
 // Upper shock seat to lower clevis. Only the compliance of the mount
 // appears here. VehicleConstraint owns spring, damper and bump travel.
 add(Frame,Arm,bolt,{0,.55f,.421f},{0,.29f,.13f});
 return beams;
}
inline float safe_step(float omega2,float loss){
 // Rayleigh bound and conservative explicit dashpot limit.
 return std::min(.96f/std::sqrt(omega2),1.25f/(loss*omega2));
}
}
namespace structure01 {
constexpr ObjectLayer member=1,rim=3;
class Assembly {
 PhysicsSystem& sys;
 BodyInterface& bi;
 VehicleConstraint& vehicle;
 BodyID id[N];
 Ports ports;
 WheelSettings* wheels[2];
 Ref<HingeConstraint> hip;
 Ref<GroupFilterTable> filter=new GroupFilterTable(N);
 std::vector<Beam> beams=assembly();
 void exclude(){
  // Neighbours share section volume. Also suppress overlapping design
  // envelopes. Separated islands will regain collision.
  for(int i=0;i<N;i++)for(int j=0;j<i;j++){
   auto overlap=(parts[i].box+parts[j].box- (parts[i].p-parts[j].p).Abs()).ReduceMin();
   bool adjacent=std::any_of(beams.begin(),beams.end(),[&](auto& b){return (b.a==i&&b.b==j)||(b.b==i&&b.a==j);});
   if(adjacent||overlap>-.04f||(i==Torso&&(j==Tank||j==Tail||j==Frame)))filter->DisableCollision(i,j);
  }
 }
 public:
 State state[N];
 int steps{};
 float max_gap{},max_angle{};
 explicit Assembly(PhysicsSystem& sys_,VehicleConstraint& v,WheelSettings* f,WheelSettings* r)
 :sys(sys_),bi(sys.GetBodyInterface()),vehicle(v),wheels{f,r}{
  id[Frame]=v.GetVehicleBody()->GetID();
  exclude();
  bi.SetCollisionGroup(id[Frame],CollisionGroup(filter,1,Frame));
  auto base=bi.GetPosition(id[Frame]);
  auto rot=bi.GetRotation(id[Frame]);
  for(int i=1;i<N;i++){
   const auto& p=parts[i];
   bool wheel=i==Front||i==Rear;
   RefConst<Shape> shape;
   if(wheel)shape=new RotatedTranslatedShape(Vec3::sZero(),Quat::sRotation(Vec3::sAxisZ(),JPH_PI/2),
    new CylinderShape(p.box.GetX(),p.box.GetY(),.02f));
   else shape=new BoxShape(p.box,.01f);
   BodyCreationSettings s(shape,base+RVec3(rot*(p.p-origin)),rot,EMotionType::Dynamic,wheel?rim:member);
   s.mCollisionGroup=CollisionGroup(filter,1,i);
   s.mOverrideMassProperties=EOverrideMassProperties::MassAndInertiaProvided;
   s.mMassPropertiesOverride.mMass=p.mass;
   s.mMassPropertiesOverride.mInertia=Mat44::sScale(p.inertia);
   s.mAllowSleeping=false;
   s.mMotionQuality=EMotionQuality::LinearCast;
   s.mApplyGyroscopicForce=true;
   s.mLinearDamping=s.mAngularDamping=0;
   s.mLinearVelocity=bi.GetLinearVelocity(id[Frame]);
   id[i]=bi.CreateAndAddBody(s,EActivation::Activate);
   if(id[i].IsInvalid())throw std::runtime_error("Structural body allocation failed");
  }
  for(int i=0;i<2;i++){
   BodyLockWrite lock(sys.GetBodyLockInterface(),id[i?Rear:Front]);
   ports.axle[i]=&lock.GetBody();
  }
  vehicle.SetUserData(reinterpret_cast<uint64>(&ports));
  HingeConstraintSettings h;
  h.mPoint1=h.mPoint2=base+RVec3(rot*Vec3(0,.044f,-.155f));
  h.mHingeAxis1=h.mHingeAxis2=rot*Vec3::sAxisZ();
  h.mNormalAxis1=h.mNormalAxis2=rot*Vec3::sAxisX();
  h.mLimitsMin=-.36f; h.mLimitsMax=.36f;
  h.mMotorSettings=MotorSettings(5.f,.85f);
  h.mMotorSettings.SetTorqueLimit(180.f);
  hip=static_cast<HingeConstraint*>(bi.CreateConstraint(&h,id[Frame],id[Torso]));
  hip->SetMotorState(EMotorState::Position);
  sys.AddConstraint(hip);
  read();
 }
 ~Assembly(){
  vehicle.SetUserData(0);
  sys.RemoveConstraint(hip);
  for(int i=1;i<N;i++){bi.RemoveBody(id[i]);bi.DestroyBody(id[i]);}
 }
 void read(){
  for(int i=0;i<N;i++){
   auto& x=state[i];
   bi.GetPositionAndRotation(id[i],x.p,x.q);
   bi.GetLinearAndAngularVelocity(id[i],x.v,x.w);
   if(!std::isfinite(x.v.LengthSq()+x.w.LengthSq()+x.q.LengthSq()+x.p.LengthSq()))
    throw std::runtime_error("Structural divergence");
  }
 }
 float limit()const{
  float k[N]{},c[N]{},speed=0;
  for(auto& b:beams){
   auto point=(state[b.a].p+RVec3(state[b.a].q*(b.anchor-parts[b.a].p))+
               state[b.b].p+RVec3(state[b.b].q*(b.anchor-parts[b.b].p)))*.5;
   for(auto i:{b.a,b.b}){
    float w=b.bound(i,float((point-state[i].p).Length()));
    k[i]+=w;c[i]+=w*b.s.loss;
   }
  }
  for(int i=0;i<N;i++)speed=std::max(speed,state[i].v.Length()+state[i].w.Length()*parts[i].box.Length());
  // Casing tangent at 20 mm. Rigid contact is implicit with linear CCD.
  for(unsigned i=0;i<2;i++)if(vehicle.GetWheel(i)->HasContact()){
   Part a=i?Rear:Front;
   k[a]+=270000*(1/parts[a].mass+.1f/parts[a].inertia.ReduceMin());
  }
  float w=*std::max_element(k,k+N);
  return std::min(.012f/std::max(1.f,speed),safe_step(w,*std::max_element(c,c+N)/w));
 }
 void kick(float h){
  Vec3 force[N],moment[N];
  for(int i=0;i<N;i++)force[i]=moment[i]=Vec3::sZero();
  for(auto& b:beams){
   const auto& a=state[b.a]; const auto& y=state[b.b];
   auto [f,t,x]=b.evaluate(a,y);
   force[b.a]+=f;force[b.b]-=f;
   moment[b.a]+=t+Vec3(x-a.p).Cross(f);
   moment[b.b]-=t+Vec3(x-y.p).Cross(f);
   max_gap=std::max(max_gap,Vec3(y.p-a.p+y.q*(b.anchor-parts[b.b].p)-a.q*(b.anchor-parts[b.a].p)).Length());
   max_angle=std::max(max_angle,(y.q*a.q.Conjugated()).GetXYZ().Length()*2);
  }
  for(int i=0;i<N;i++){
   bi.AddImpulse(id[i],force[i]*h);
   bi.AddAngularImpulse(id[i],moment[i]*h);
  }
 }
 void begin(float h,float shift){
  max_gap=max_angle=0;
  hip->SetTargetAngle(-shift/.282f);
  const auto& base=state[Frame];
  for(int i=0;i<2;i++){
   auto& w=*wheels[i];
   auto& hub=state[i?Rear:Front];
   auto q=base.q.Conjugated()*hub.q;
   w.mWheelUp=q*Vec3::sAxisY();
   w.mWheelForward=q*Vec3::sAxisZ();
   w.mSuspensionDirection=(base.q.Conjugated()*state[i?Arm:Fork].q)*(i?Vec3(0,-1,0):Vec3(0,-.906308f,.422618f));
   w.mSteeringAxis=i?Vec3::sAxisY():(base.q.Conjugated()*state[Head].q)*Vec3(0,.906308f,-.422618f);
   w.mPosition=base.q.Conjugated()*Vec3(hub.p-base.p)-.4f*w.mSuspensionDirection;
  }
  kick(h*.5f);
 }
 void end(float h){
  read(); kick(h*.5f); read();
 }
};
}

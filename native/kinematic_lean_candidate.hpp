// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <Jolt/Jolt.h>
#include <Jolt/Physics/PhysicsSystem.h>
#include <Jolt/Physics/Body/Body.h>
#include <Jolt/Physics/Vehicle/VehicleConstraint.h>
#include <Jolt/Physics/Vehicle/MotorcycleController.h>
#include <algorithm>
#include <cmath>

namespace br_baseline {
// Experimental assisted balance target only. Reuse Jolt's steering limit,
// contact solver, and balance impulses. Do not prescribe a body transform.
// Same equilibrium relation as pinned MotorcycleController::PreCollide:
// tan(lean) = v^2 sin(steer) cos(caster) / (g * wheelbase).
class KinematicLeanController final : public JPH::MotorcycleController {
    float filtered_angle{}, target_angle{};
public:
    KinematicLeanController(const JPH::MotorcycleControllerSettings& settings,
                            JPH::VehicleConstraint& constraint)
        : JPH::MotorcycleController(settings,constraint){}
    float target_rad() const { return target_angle; }
protected:
    void PreCollide(float step,JPH::PhysicsSystem& system) override {
        JPH::MotorcycleController::PreCollide(step,system);
        using namespace JPH;
        const auto* body=mConstraint.GetVehicleBody();
        const auto q=body->GetRotation();
        const Vec3 forward=q*mConstraint.GetLocalForward();
        const Vec3 up=mConstraint.GetWorldUp();
        const Vec3 side=up.Cross(forward);
        const float side_length=side.Length();
        const float velocity=body->GetLinearVelocity().Dot(forward);
        bool supported=true;
        float steer=0.f,caster=0.f;
        unsigned steering_wheels=0;
        for(const Wheel* wheel:mConstraint.GetWheels()){
            supported=supported&&wheel->HasContact()&&wheel->GetSuspensionLambda()>0.f;
            const auto* w=static_cast<const WheelWV*>(wheel);
            const auto* settings=w->GetSettings();
            if(settings->mMaxSteerAngle>0.f){
                steer=w->GetSteerAngle();
                caster=settings->mSteeringAxis.Dot(mConstraint.GetLocalUp());
                ++steering_wheels;
            }
        }
        const float gravity=(mConstraint.IsGravityOverridden()?mConstraint.GetGravityOverride():system.GetGravity()).Length();
        const float base=GetWheelBase();
        // Keep upstream balance behaviour near walking speed, when detached,
        // or with geometry outside this two-wheel forward-travel candidate.
        const bool eligible=mEnableLeanController&&supported&&side_length>.5f&&
            velocity>2.f&&steering_wheels==1&&gravity>1.f&&base>.1f&&caster>0.f;
        const float desired=eligible?std::clamp(std::atan(velocity*velocity*std::sin(steer)*caster/(gravity*base)),
                                                -mMaxLeanAngle,mMaxLeanAngle):0.f;
        // A time-based smoothing constant, provisional keyboard assist feel.
        filtered_angle+=(desired-filtered_angle)*(-std::expm1(-step/.22f));
        target_angle=0.f;
        if(!eligible)return;
        const Vec3 lateral=side/side_length;
        const Vec3 vertical=forward.Cross(lateral).Normalized();
        const float t=std::clamp((velocity-2.f)/3.f,0.f,1.f);
        const float blend=t*t*(3.f-2.f*t);
        const Vec3 reference=vertical*std::cos(filtered_angle)+lateral*std::sin(filtered_angle);
        mTargetLean=(mTargetLean*(1.f-blend)+reference*blend).NormalizedOr(vertical);
        target_angle=std::atan2(mTargetLean.Dot(lateral),mTargetLean.Dot(vertical));
        // Base controller's integral coefficient is zero in this candidate.
    }
};

class KinematicLeanSettings final : public JPH::MotorcycleControllerSettings {
public:
    JPH::VehicleController* ConstructController(JPH::VehicleConstraint& constraint) const override {
        return new KinematicLeanController(*this,constraint);
    }
};
}

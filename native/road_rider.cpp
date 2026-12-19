// SPDX-License-Identifier: GPL-3.0-only
#include <Jolt/Jolt.h>
#include "road_rider.hpp"
#include "axle_port.hpp"
#include "zontes_powertrain_candidate.hpp"
#include <Jolt/Physics/PhysicsSystem.h>
#include <algorithm>
#include <cmath>

namespace br {
namespace {

// The normal riding controller supplies steering through Jolt's front wheel
// and keeps its tyre, suspension and lean impulse solver. Its target uses the
// measured lateral acceleration as well as requested turn curvature. The
// previous-step lateral tyre lambdas omit the balancing reaction that Jolt
// applies at the contact line, and can report an upright target while turning.
class RoadRider final : public JPH::MotorcycleController {
    float intent_{}, brake_demand_{}, lean_request_{}, torso_{}, measured_lateral_{};
    JPH::Vec3 previous_velocity_{JPH::Vec3::sZero()};
    bool articulated_,have_velocity_{}, dynamics_{}, response02_{};
    float steer_angle_{}, steer_rate_{}, steering_torque_{}, longitudinal_accel_{};
    CrankMotion crank_;

    // Rider-facing input filter. On the structural path the resulting demand
    // drives a hinge motor. Only the physical carrier steers the tyre cast.
    float steer_with_torque(float requested, float lock, float dt) {
        constexpr float fork_inertia=.40f, spring=340.f, damping=23.f, max_torque=9.f;
        steering_torque_=std::clamp(spring*(requested-steer_angle_),-max_torque,max_torque);
        steer_rate_+=dt*(steering_torque_-damping*steer_rate_)/fork_inertia;
        steer_angle_=std::clamp(steer_angle_+dt*steer_rate_,-lock,lock);
        if(std::abs(steer_angle_)==lock&&steer_rate_*steer_angle_>0.f)steer_rate_=0.f;
        return steer_angle_;
    }

public:
    RoadRider(const JPH::MotorcycleControllerSettings& settings, JPH::VehicleConstraint& constraint, bool dynamics, bool response02,bool articulated)
        : MotorcycleController(settings,constraint), articulated_(articulated),dynamics_(dynamics), response02_(response02) {}
    void set_turn(float intent,float brake_demand) { intent_=intent; brake_demand_=brake_demand; }
    float lean_request() const { return lean_request_; }
    float torso_offset() const { return torso_; }
    float lateral_acceleration() const { return measured_lateral_; }
    float steering_torque() const { return steering_torque_; }
    const CrankMotion& crank() const { return crank_; }

    double prepare_crank(double throttle, bool firing, double electrical_torque, float dt) {
        using namespace zontes_candidate;
        const double rpm=mEngine.GetCurrentRPM();
        const double omega=mEngine.GetAngularVelocity();
        const bool opening=throttle>crank_.plate;
        const double tau=response02_?(opening?.038:.075):(opening?.065:.045);
        const double response=1.-std::exp(-dt/tau);
        crank_.plate+=response*(throttle-crank_.plate);
        crank_.limiter=firing&&(rpm>=10300.||(crank_.limiter&&rpm>10000.));
        // More usable part throttle. The end points and full-load map stay fixed.
        const double open=crank_.plate*(response02_?.86+.14*crank_.plate:.60+.40*crank_.plate);
        const double idle_omega=idle_rpm*2.*pi/60.;
        const double motoring=std::min(1.,omega/idle_omega)*(1.55+.0044*omega);
        const double warm_idle_loss=1.55+.0044*idle_omega;
        const double idle_supply=std::clamp((idle_omega-omega)*.14+warm_idle_loss,0.,4.7);
        const double requested=open*(mEngine.GetTorque(1.f)+motoring)+(1.-open)*idle_supply;
        crank_.losses_nm=motoring;
        crank_.combustion_nm=firing&&!crank_.limiter?requested:0.;
        // A signed crank impulse is the external torque term of the
        // following implicit engine/wheel solve. Jolt owns both speeds.
        const double shaft=crank_.combustion_nm-crank_.losses_nm;
        mEngine.ApplyTorque(static_cast<float>(shaft+electrical_torque),dt);
        return shaft;
    }

protected:
    bool SolveLongitudinalAndLateralConstraints(float dt) override {
        if(articulated_)return WheeledVehicleController::SolveLongitudinalAndLateralConstraints(dt);
        return MotorcycleController::SolveLongitudinalAndLateralConstraints(dt);
    }
    void PreCollide(float dt,JPH::PhysicsSystem& system) override {
        using namespace JPH;
        Body* body=mConstraint.GetVehicleBody();
        const JPH::Vec3 forward=body->GetRotation()*mConstraint.GetLocalForward();
        const JPH::Vec3 up=body->GetRotation()*mConstraint.GetLocalUp();
        const JPH::Vec3 vertical=mConstraint.GetWorldUp();
        const JPH::Vec3 left=vertical.Cross(forward).NormalizedOr(JPH::Vec3::sAxisX());
        const JPH::Vec3 velocity=body->GetLinearVelocity();
        const float speed=velocity.Dot(forward);
        const float gravity=system.GetGravity().Length();
        const float roll=std::atan2(up.Dot(left),up.Dot(vertical));
        const float roll_rate=-body->GetAngularVelocity().Dot(forward);
        auto* front=static_cast<WheelWV*>(mConstraint.GetWheel(0));
        const auto* rear=mConstraint.GetWheel(1);
        const auto* wheel=front->GetSettings();
        const float fork=wheel->mSteeringAxis.Dot(mConstraint.GetLocalUp());
        const float full=wheel->mMaxSteerAngle;
        const float base=GetWheelBase();
        const bool supported=(!articulated_||reinterpret_cast<structure01::Ports*>(mConstraint.GetUserData())->support)&&front->HasContact()&&rear->HasContact()&&
            front->GetSuspensionLambda()>.001f&&rear->GetSuspensionLambda()>.001f;
        const float pace=std::clamp((speed-2.7f)/3.7f,0.f,1.f);
        const float blend=pace*pace*(3.f-2.f*pace);
        const float filter=1.f-std::exp(-dt/.16f);
        const float max_accel=gravity*std::tan(mMaxLeanAngle);
        const float speed_sq=speed*speed;
        const float angle_limit=std::min(full,std::asin(std::min(1.f,base*max_accel/
                                           std::max(.01f,speed_sq*fork))));
        const float desired_angle=intent_*angle_limit;
        const float demand=speed_sq*std::sin(desired_angle)*fork/base;
        const float desired_lean=std::atan2(demand,gravity);
        const float raw_lateral=have_velocity_&&supported
            ? std::clamp((velocity-previous_velocity_).Dot(left)/dt,-max_accel,max_accel)
            : 0.f;
        const float raw_longitudinal=have_velocity_&&supported
            ? std::clamp((velocity-previous_velocity_).Dot(forward)/dt,-gravity,gravity) : 0.f;
        previous_velocity_=velocity;
        have_velocity_=true;
        measured_lateral_+=filter*(raw_lateral-measured_lateral_);
        if(dynamics_){
            // Anticipate load transfer from rider input before line pressure
            // builds. Retain the measured demand during brake release.
            const float measured=std::clamp(-longitudinal_accel_/(.92f*gravity),0.f,.92f);
            const float reserve=response02_?std::max(measured,std::min(.72f,brake_demand_/.92f)):measured;
            longitudinal_accel_+=filter*(raw_longitudinal-longitudinal_accel_);
            const float lean_limit=std::atan(std::tan(mMaxLeanAngle)*std::sqrt(1.f-reserve*reserve));
            // Work in bank at speed, keeping the direct bars below walking pace.
            const float demand_bank=lean_limit*intent_*(response02_?1.f:.90f+.10f*std::abs(intent_));
            const float direct=intent_*std::min(full,angle_limit);
            const float direct_bank=std::atan2(speed_sq*std::sin(direct)*fork/base,gravity);
            const float reference=direct_bank+(demand_bank-direct_bank)*blend;
            const float response=response02_?blend:0.f;
            lean_request_+=(1.f-std::exp(-dt/(.080f-.034f*response)))*(reference-lean_request_);

            // Equilibrium curvature follows achieved bank. Roll error and
            // roll velocity move the contact patch to initiate and catch it.
            // The steer axis banks with the frame. Reduce the upright bicycle
            // approximation as the contact plane tilts through a corner.
            const float bank=std::clamp(roll,-.78f,.78f);
            const float lateral=gravity*std::tan(bank)*(1.f+response*(std::cos(bank)-1.f))+
                                (18.f-6.f*response)*(roll-lean_request_)+(2.5f-.8f*response)*roll_rate;
            const float angle=std::asin(std::clamp(base*lateral/std::max(.01f,speed_sq*fork),-.75f,.75f));
            const float target=direct+blend*(std::clamp(angle,-1.45f*angle_limit,1.45f*angle_limit)-direct);
            const float steer=steer_with_torque(std::clamp(target,-full,full),full,dt);
            SetDriverInput(mForwardInput,-steer/full,mBrakeInput,mHandBrakeInput);
            MotorcycleController::PreCollide(dt,system);
            if(articulated_){
                auto* ports=reinterpret_cast<structure01::Ports*>(mConstraint.GetUserData());
                ports->steer=front->GetSteerAngle();
                front->SetSteerAngle(0.f);
            }
            if(mEnableLeanController&&supported&&speed>0.f){
                const JPH::Vec3 upright=(vertical-forward*forward.Dot(vertical)).NormalizedOr(vertical);
                const JPH::Vec3 lean=Quat::sRotation(forward,-lean_request_)*upright;
                mTargetLean=(mTargetLean*(1.f-blend)+blend*lean).NormalizedOr(upright);
            }
            // The upstream balance controller cancels contact velocity at
            // the lumped COM. On split bodies it accelerates the frame away
            // from its tyres. Use a bounded external balance couple instead.
            if(articulated_&&supported&&mEnableLeanController){
                float moment=5100.f*(lean_request_-roll)-1100.f*roll_rate;
                auto* ports=reinterpret_cast<structure01::Ports*>(mConstraint.GetUserData());
                ports->balance=-std::clamp(moment,-500.f,500.f)*forward;
                body->AddTorque(ports->balance);
            }
            move_rider(dt,blend,supported,speed,*body,vertical,gravity);
            return;
        }
        const float turn_in=desired_lean-lean_request_;
        lean_request_+=filter*turn_in;

        // Steering toward excess roll brings the contact line back under the
        // COM. When an upright bike is asked to turn quickly, this initially
        // requests steer away from the turn. No chassis pose is commanded.
        const float settle_limit=angle_limit*.32f;
        const float feedback=std::clamp(.055f*(roll-lean_request_)+.014f*roll_rate,
                                        -settle_limit,settle_limit);
        const float correction=feedback-.15f*turn_in;
        const float steer=desired_angle+(supported?blend*correction:0.f);
        SetDriverInput(mForwardInput,-std::clamp(steer/full,-1.f,1.f),mBrakeInput,mHandBrakeInput);
        MotorcycleController::PreCollide(dt,system);
        if(mEnableLeanController&&supported&&speed>0.f){
            const JPH::Vec3 upright=(vertical-forward*forward.Dot(vertical)).NormalizedOr(vertical);
            // The acceleration estimates the roll needed to balance the forces.
            // Curvature anticipates the load while the turn is taking shape.
            const float equilibrium=std::atan2(.63f*demand+.37f*measured_lateral_,gravity);
            const JPH::Vec3 target=Quat::sRotation(forward,-equilibrium)*upright;
            mTargetLean=(mTargetLean*(1.f-blend)+blend*target).NormalizedOr(upright);
        }

        // Shift a portion of the existing lumped rider mass. Gravity for that
        // mass is already in the body force, so add only the equivalent moment.
        move_rider(dt,blend,supported,speed,*body,vertical,gravity);
    }

    void PostCollide(float dt,JPH::PhysicsSystem& system) override {
        using namespace JPH;
        if(!dynamics_){
            MotorcycleController::PostCollide(dt,system);
            return;
        }
        auto* rear=static_cast<WheelWV*>(mConstraint.GetWheel(1));
        const auto* wheel=rear->GetSettings();
        const float omega=mEngine.GetAngularVelocity();
        const float drive=mEngine.GetTorque(mForwardInput);
        const float ratio=mTransmission.GetCurrentRatio()*mDifferentials.front().mDifferentialRatio;
        const float lever=mTransmission.GetClutchFriction();
        // A shallow initial ramp must still carry the launch load. Match
        // the earlier capacity near 32% lever (~2.5 Nm) and ease the
        // middle of the stroke without changing free play or lock-up.
        const float travel=std::max(0.f,(lever-.14f)/.86f);
        const float pack=response02_?travel*(.30f+.70f*travel):std::pow(travel,1.55f);
        const float capacity=28.f*pack; // crank-equivalent wet pack capacity
        const float slope=2.8f*pack; // viscous slope near synchronous speed
        const float brake=mBrakeInput*wheel->mMaxBrakeTorque+mHandBrakeInput*wheel->mMaxHandBrakeTorque;
        const float spin=rear->GetAngularVelocity();
        const float ground=rear->HasContact()?rear->GetLongitudinalLambda()*wheel->mRadius:0.f;
        const float wheel_free=spin-(ground+std::copysign(dt*brake,spin==0.f?ratio:spin))/wheel->mInertia;
        const float free_slip=omega+dt*drive/mEngine.mInertia-ratio*wheel_free;
        const float compliance=dt*(1.f/mEngine.mInertia+ratio*ratio/wheel->mInertia);
        // Implicit viscous result is K*free_slip/(1+K*compliance).
        // Choose K to cap dissipative torque without a second clutch impulse.
        const float excess=std::abs(free_slip)-capacity*compliance;
        const float stiffness=excess>0.f?std::min(slope,capacity/excess):slope;
        mTransmission.mClutchStrength=lever>0.f?stiffness/lever:0.f;
        MotorcycleController::PostCollide(dt,system);
        crank_.clutch_nm=ratio!=0.f&&lever>0.f
            ? drive-(mEngine.GetAngularVelocity()-omega)*mEngine.mInertia/dt : 0.f;
        crank_.capacity_nm=ratio!=0.f?capacity:0.f;
        crank_.ratio=ratio;

    }

private:
    void move_rider(float dt,float blend,bool supported,float speed,JPH::Body& body,JPH::Vec3Arg vertical,float gravity) {
        const float shift=supported&&speed>.8f?.095f*blend*intent_:0.f;
        torso_+=(1.f-std::exp(-dt/.16f))*(shift-torso_);
        if(!articulated_&&supported&&std::abs(torso_)>1.e-5f){
            const JPH::Vec3 transverse=body.GetRotation()*JPH::Vec3::sAxisX();
            body.AddTorque((torso_*transverse).Cross(-36.f*gravity*vertical));
        }
    }
};

class RoadRiderSettings final : public JPH::MotorcycleControllerSettings {
    bool articulated_,dynamics_,response02_;
public:
    explicit RoadRiderSettings(bool dynamics,bool response02,bool articulated):articulated_(articulated),dynamics_(dynamics), response02_(response02) {}
    JPH::VehicleController* ConstructController(JPH::VehicleConstraint& constraint) const override {
        return new RoadRider(*this,constraint,dynamics_,response02_,articulated_);
    }
};

}
JPH::MotorcycleControllerSettings* make_road_rider_settings(bool dynamics,bool response02,bool articulated){
    return new RoadRiderSettings(dynamics,response02,articulated);
}
double prepare_road_crank(JPH::MotorcycleController& controller,double throttle,bool firing,double electrical_torque,float dt){
    return static_cast<RoadRider&>(controller).prepare_crank(throttle,firing,electrical_torque,dt);
}
CrankMotion road_crank_motion(const JPH::MotorcycleController& controller){
    return static_cast<const RoadRider&>(controller).crank();
}

void set_road_rider_turn(JPH::MotorcycleController& controller,float intent,float brake_demand){
    static_cast<RoadRider&>(controller).set_turn(intent,brake_demand);
}
RiderMotion road_rider_motion(const JPH::MotorcycleController& controller){
    const auto& rider=static_cast<const RoadRider&>(controller);
    return {rider.lean_request(),rider.torso_offset(),rider.lateral_acceleration(),rider.steering_torque()};
}
}

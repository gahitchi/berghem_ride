// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "chrono_tire_reference.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>

namespace br::contact {
// Jolt reports the spare brake impulse after arresting wheel rotation,
// in contact-space N s. Sliding friction can exceed that holding impulse.
// Return only the unopposed angular momentum to the wheel.
inline double unlock_impulse(double reaction,double hold,double radius,double inertia,double speed) {
    const double excess=std::max(0.,-std::copysign(1.,speed)*reaction-hold);
    return std::copysign(std::min(excess*radius,inertia*std::abs(speed)/radius),speed);
}

// Workshop estimates. 250 kPa gauge is the pressure listed in the Italian
// manual. The radial rates, loss, contact shape and heat capacities are
// provisional. A single tyre state is advanced once per native tick, never
// in the iterative impulse solver.
struct Tyre {
    double radius{},width{},cold_kpa{250.},pressure_kpa{250.};
    double deflection{},rolling_radius{},camber{},load{},patch_length{},patch_width{};
    double slip_x{},slip_y{},grip{1.},utilization{},temperature{20.},disc_c{20.};
    double slip_heat_w{},disc_heat_w{},rolling_scale{1.};
    bool rear{};

    void setup(bool back,double r,double section,double pressure=250.) {
        rear=back;
        radius=rolling_radius=r;
        width=section;
        cold_kpa=pressure_kpa=pressure;
    }

    // Kelvin-Voigt casing in series with the suspension. Solve
    // k*d + b*d^2 + c*(d-d0)/dt = Fz using the last supported load.
    // Deflection changes the next cast, without a second normal impulse.
    double cast_radius(double dt) {
        const double k=(rear?178000.:154000.)*(.30+.70*pressure_kpa/250.);
        const double c=(rear?2500.:2200.)/dt;
        const double b=2.2e6;
        const double force=load+c*deflection;
        deflection=std::min(.020,2.*force/(k+c+std::sqrt((k+c)*(k+c)+4.*b*force)));
        return radius-deflection/std::max(.70,std::cos(camber));
    }

    // Rounded tread moves to a smaller rolling circle as the wheel banks.
    // The rolling belt loses only a fraction of radial deflection (TMeasy
    // effective radius convention). Keep wheel mass/inertia fixed.
    void contact_angle(double axle_normal) {
        camber=std::asin(std::clamp(axle_normal,-1.,1.));
        rolling_radius=radius-.5*width*(1.-std::cos(camber))-deflection/3.;
    }

    double brake_factor() const { return 1.-.32*std::clamp((disc_c-360.)/240.,0.,1.); }

    void advance(double normal_n,double vx,double vy,double spin,double fx,double fy,
                 double rolling_nm,double brake_nm,double previous_spin,double dt) {
        load=std::max(0.,normal_n);
        const double speed=std::abs(vx);
        const double surface=spin*rolling_radius;
        const double slip=surface-vx;
        const double transport=std::max({1.,speed,std::abs(surface)});
        if(load>0.) {
            // Elliptical area from load / effective patch pressure. Limit
            // the chord and shoulder width by the deformed section.
            const double area=load/(pressure_kpa*1000.+35000.);
            patch_length=1.6*std::sqrt(std::max(0.,deflection*(2.*radius-deflection)));
            patch_width=std::min(.86*width,4.*area/(std::numbers::pi*std::max(.001,patch_length)));
            // Signed carcass memory convects over a few patch lengths.
            // Separate relaxation lengths for tread shear and side flex.
            const double dx=transport*dt;
            slip_x+=(-std::expm1(-dx/(.060+1.25*patch_length)))*(slip/transport-slip_x);
            slip_y+=(-std::expm1(-dx/(.095+1.70*patch_length)))*(vy/transport-slip_y);
            // Combined normalized slip controls the *ceiling*. Static grip
            // below peak is available to Jolt, which solves actual impulses.
            const double combined=std::hypot(slip_x/.105,slip_y/.095);
            const double falloff=chrono_reference::characteristic(std::max(1.,combined),{2.6,1.,1.,3.2,.76});
            const double thermal=std::clamp(1.025-.00004*(temperature-45.)*(temperature-45.),.70,1.025);
            const double shoulder=1.-.055*std::pow(std::sin(camber),2);
            const double pressure_loss=std::min(.18,.40*std::pow(pressure_kpa/250.-1.,2));
            grip=falloff*thermal*shoulder*(1.-pressure_loss);
            // Account for dissipative sliding only, with the ground impulse
            // projected along the wheel's longitudinal and lateral directions.
            slip_heat_w=std::max(0.,fx*slip-fy*vy);
            rolling_scale=std::clamp(std::sqrt(250./pressure_kpa)*(.90+15.*deflection),.8,1.45);
        } else {
            patch_length=patch_width=slip_x=slip_y=slip_heat_w=utilization=0.;
            grip=rolling_scale=1.;
        }
        // Lumped energy balances. Braking at rest generates no heat. Limit
        // work at lockup to the observed spin interval rather than road speed.
        disc_heat_w=std::abs(brake_nm)*.5*(std::abs(previous_spin)+std::abs(spin));
        disc_c+=dt*(disc_heat_w-(6.+.9*speed)*(disc_c-20.))/(rear?440.:720.);
        const double heat=.72*slip_heat_w+.76*std::abs(rolling_nm*spin);
        temperature+=dt*(heat-(8.+.82*speed)*(temperature-20.))/(rear?5200.:4300.);
        pressure_kpa=(cold_kpa+101.325)*(temperature+273.15)/293.15-101.325;
    }
};
}

// SPDX-License-Identifier: GPL-3.0-only
// Horizontal sled. A structural point drives the seat through a finite
// spring. Only ordinary Jolt contacts connect the rider to the seat.
void sled(const std::string &out) {
    std::ofstream file(out + "/sled.csv");
    file.exceptions(std::ios::badbit | std::ios::failbit);
    file << std::setprecision(10)
         << "sub,impulse_Ns,t_s,relative_x_m,pelvis_y_m,hip_rad,rider_px_Ns,contact,max_dPx_Ns,seat_"
            "extension_m\n";
    for (int sub : {1, 4, 8, 16})
        for (double impulse : {0., -600.}) {
            World w(Fixture("elastic"), {Verlet, sub, 10});
            w.sys.SetGravity(Vec3(0, -9.81, 0));
            auto &bi = w.sys.GetBodyInterface();
            auto box = [&](Vec3 half, double y, float mass, bool guided) {
                BodyCreationSettings c(new BoxShape(half, .008f), Y * y, Quat::sIdentity(),
                                       EMotionType::Dynamic, 1);
                c.mLinearDamping = c.mAngularDamping = c.mRestitution = 0;
                c.mFriction = .55f;
                c.mAllowedDOFs = guided ? EAllowedDOFs::TranslationX : EAllowedDOFs::Plane2D;
                c.mOverrideMassProperties = EOverrideMassProperties::CalculateInertia;
                c.mMassPropertiesOverride.mMass = mass;
                c.mAllowSleeping = false;
                auto b = bi.CreateBody(c);
                if (!b)
                    throw std::runtime_error("sled body allocation");
                w.bodies.push_back(b);
                bi.AddBody(b->GetID(), EActivation::Activate);
                return b;
            };
            auto seat = box(Vec3(.25, .05, .22), 0, 20, true);
            auto pelvis = box(Vec3(.115, .09, .13), .141, 25, false);
            auto torso = box(Vec3(.10, .19, .16), .451, 50, false);
            HingeConstraintSettings h;
            h.mPoint1 = h.mPoint2 = Y * .246;
            h.mHingeAxis1 = h.mHingeAxis2 = Vec3::sAxisZ();
            h.mNormalAxis1 = h.mNormalAxis2 = Vec3::sAxisX();
            h.mLimitsMin = -.7f;
            h.mLimitsMax = .45f;
            h.mMaxFrictionTorque = 12;
            Ref<HingeConstraint> hip = static_cast<HingeConstraint *>(h.Create(*pelvis, *torso));
            w.sys.AddConstraint(hip);
            double x = -.55, v = 0, dt = tick / sub, worst = 0;
            auto extension = [&]() { return seat->GetCenterOfMassPosition().GetX() - x - .55; };
            auto kick = [&]() {
                double j = .5 * dt * 120000 * extension();
                v += j / 60;
                seat->AddImpulse(Vec3(-j, 0, 0));
            };
            for (int i = -48 * sub; i < 96 * sub; i++) {
                if (!i)
                    v += impulse / 60;
                kick();
                x += dt * v;
                w.advance(dt);
                kick();
                double rider =
                    25. * pelvis->GetLinearVelocity().GetX() + 50. * torso->GetLinearVelocity().GetX();
                double px = 60 * v + 20. * seat->GetLinearVelocity().GetX() + rider;
                worst = std::max(worst, std::abs(px - (i < 0 ? 0 : impulse)));
                if ((i + 1) % sub == 0) {
                    auto p = pelvis->GetCenterOfMassPosition();
                    bool touching = w.sys.WereBodiesInContact(seat->GetID(), pelvis->GetID()) ||
                                    w.sys.WereBodiesInContact(seat->GetID(), torso->GetID());
                    file << sub << ',' << impulse << ',' << (i + 1) * dt << ','
                         << p.GetX() - seat->GetCenterOfMassPosition().GetX() << ',' << p.GetY() << ','
                         << hip->GetCurrentAngle() << ',' << rider << ',' << touching << ',' << worst << ','
                         << extension() << '\n';
                }
            }
            w.sys.RemoveConstraint(hip);
        }
    file.close();
}

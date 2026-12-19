# SPDX-License-Identifier: GPL-3.0-only
# Adapt exactly three pinned MIT translation units in the build tree. No
# changes to FetchContent sources, Jolt layout or default one-body path.
get_target_property(files Jolt SOURCES)
function(axle_source name digest)
  set(src "${files}")
  list(FILTER src INCLUDE REGEX "/Physics/Vehicle/${name}[.]cpp$")
  file(SHA256 "${src}" actual)
  if(NOT actual STREQUAL digest)
    message(FATAL_ERROR "Unreviewed Jolt ${name} source")
  endif()
  file(READ "${src}" code)
  string(REPLACE "JPH_NAMESPACE_BEGIN" "#include \"${CMAKE_CURRENT_SOURCE_DIR}/native/axle_port.hpp\"\nJPH_NAMESPACE_BEGIN" code "${code}")
  if(name STREQUAL "VehicleConstraint")
    # Include the two dynamic axle bodies in the solver island. They are
    # unique, active, and cannot be hit by a ground-only wheel query.
    string(REPLACE "(mWheels.size() + 1)" "(2 * mWheels.size() + 1)" code "${code}")
    string(REPLACE "int num_bodies = 0;" "int num_bodies = 0;
    for (auto *wheel : mWheels) {
        auto *port = structure01::Ports::body(*this,wheel);
        if (port != mBody) body_ids[num_bodies++] = port->GetID();
    }" code "${code}")
    string(REPLACE "force_point - mBody->GetCenterOfMassPosition()" "force_point - structure01::Ports::body(*this,&inWheel)->GetCenterOfMassPosition()" code "${code}")
    string(REPLACE "if (mVehicleCollisionTester->Collide(" "if ((!GetUserData() || structure01::Ports::body(*this,w) != mBody) && mVehicleCollisionTester->Collide(" code "${code}")
    foreach(suffix "r1_plus_u" "*w->mContactBody")
      string(REPLACE "*mBody, ${suffix}" "*structure01::Ports::body(*this,w), ${suffix}" code "${code}")
    endforeach()
    string(REPLACE "RVec3 min_suspension_pos = ws_position + settings->mSuspensionMinLength * ws_direction;" "RVec3 min_suspension_pos = ws_position + settings->mSuspensionMinLength * ws_direction;
    if (GetUserData()) min_suspension_pos = structure01::Ports::body(*this,w)->GetPosition() + (settings->mSuspensionMinLength - settings->mSuspensionMaxLength) * ws_direction;" code "${code}")
  else()
    string(REPLACE "inConstraint.GetVehicleBody()" "structure01::Ports::body(inConstraint,this)" code "${code}")
    string(REPLACE "mConstraint.GetVehicleBody()->GetPointVelocity(w->" "structure01::Ports::body(mConstraint,w)->GetPointVelocity(w->" code "${code}")
  endif()
  set(dst "${CMAKE_CURRENT_BINARY_DIR}/ports/${name}.cpp")
  file(CONFIGURE OUTPUT "${dst}" CONTENT "${code}" @ONLY)
  list(FIND files "${src}" idx)
  if(idx LESS 0)
    message(FATAL_ERROR "Jolt target missing ${src}")
  endif()
  list(REMOVE_ITEM files "${src}")
  list(APPEND files "${dst}")
  set(files "${files}" PARENT_SCOPE)
endfunction()
axle_source(Wheel 1099cfb858271f294d7a27e736431f3f0c11ce09d2781fe8cfeeacfe8489ebe9)
axle_source(WheeledVehicleController 89ff266c0b604d0199d557f7b93b99bcbf962272861c75c3d583d2c5c76099e9)
axle_source(VehicleConstraint 22b6df8acd43a9d04b56f6563d2dd1aa7b40d5be0bb588c978928b4a9edc4410)
set_property(TARGET Jolt PROPERTY SOURCES "${files}")

# Read converged impulses before cache writeback. No change to solver math.
list(FILTER files INCLUDE REGEX "/Constraints/ContactConstraintManager[.]cpp$")
file(SHA256 "${files}" digest)
if(NOT digest STREQUAL "4b855d49cbae36f41f1716d059e8309efcb5ca6eb325eb83ed636785ed929b4f")
  message(FATAL_ERROR "Unreviewed Jolt contact observer source")
endif()
file(READ "${files}" code)
string(REPLACE "JPH_NAMESPACE_BEGIN" "#include \"${CMAKE_CURRENT_SOURCE_DIR}/native/contact_work.hpp\"\nJPH_NAMESPACE_BEGIN" code "${code}")
set(hook "wcp.mContactPoint->mFrictionLambda[1] = wcp.mFrictionConstraint2.GetTotalLambda();")
string(REPLACE "${hook}" "${hook}
    if (constraint.mBody1->GetUserData() || constraint.mBody2->GetUserData()) {
        Vec3 t1,t2;
        constraint.GetTangents(t1,t2);
        auto &c=*wcp.mContactPoint;
        Vec3 j=Vec3::sLoadFloat3Unsafe(constraint.mWorldSpaceNormal)*c.mNonPenetrationLambda
            +t1*c.mFrictionLambda[0]+t2*c.mFrictionLambda[1];
        RVec3 p=.5_r*(constraint.mBody1->GetCenterOfMassTransform()*Vec3::sLoadFloat3Unsafe(c.mPosition1)
                   +constraint.mBody2->GetCenterOfMassTransform()*Vec3::sLoadFloat3Unsafe(c.mPosition2));
        structure01::ContactWork::record(*constraint.mBody1,p,-j);
        structure01::ContactWork::record(*constraint.mBody2,p,j);
    }" code "${code}")
set(dst "${CMAKE_CURRENT_BINARY_DIR}/ports/ContactConstraintManager.cpp")
file(CONFIGURE OUTPUT "${dst}" CONTENT "${code}" @ONLY)
get_target_property(all_sources Jolt SOURCES)
list(REMOVE_ITEM all_sources "${files}")
list(APPEND all_sources "${dst}")
set_property(TARGET Jolt PROPERTY SOURCES "${all_sources}")

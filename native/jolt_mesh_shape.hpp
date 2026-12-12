// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <Jolt/Jolt.h>
#include <Jolt/Physics/Collision/Shape/MeshShape.h>
#include "world_mesh.hpp"
namespace br {
// Caller owns Jolt runtime. Geometry is identical to canonical triangles;
// Jolt acceleration structure may reorder or sanitize, to be qualified.
JPH::Ref<JPH::Shape> make_canonical_static_shape(const WorldMesh& mesh,bool require_all_triangles=false);
}

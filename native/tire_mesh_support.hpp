// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "world_mesh.hpp"
#include "tire_contact.hpp"
namespace br {
struct MeshTireContact{
    std::uint32_t triangle_index{};
    TirePlane plane;
};
// Restricted initial support owner for the flat synthetic station.
// Owns an immutable copy of its triangles; no infinite-plane fallback.
class FlatTireSupport{
    struct Triangle{std::array<Vec3,3> points;std::uint32_t index,source,material;};
    std::vector<Triangle> triangles_;
public:
    explicit FlatTireSupport(const WorldMesh&);
    MeshTireContact select(const TireParameters&,const TireKinematics&) const;
};
}

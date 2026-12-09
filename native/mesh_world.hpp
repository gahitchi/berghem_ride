// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "world_mesh.hpp"
#include <memory>
#include <optional>
namespace br {
struct MeshHit {
    Vec3 point,normal;
    double fraction;
    std::uint32_t triangle_index,source_key,material;
};
// A single immutable diagnostic surface; no terrain/road composition or gameplay.
class DiagnosticMeshWorld {
    struct Impl;
    std::unique_ptr<Impl> p_;
public:
    explicit DiagnosticMeshWorld(WorldMesh mesh);
    ~DiagnosticMeshWorld();
    DiagnosticMeshWorld(const DiagnosticMeshWorld&)=delete;
    DiagnosticMeshWorld& operator=(const DiagnosticMeshWorld&)=delete;
    const WorldMesh& mesh() const;
    std::optional<MeshHit> raycast(Vec3 origin,Vec3 displacement) const;
};
}

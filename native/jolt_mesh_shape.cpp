// SPDX-License-Identifier: GPL-3.0-only
#include "jolt_mesh_shape.hpp"
#include <utility>
namespace br {
JPH::Ref<JPH::Shape> make_canonical_static_shape(const WorldMesh& mesh,bool require_all_triangles){
    validate_diagnostic_mesh(mesh);
    if(mesh.triangles.empty())throw std::invalid_argument("empty canonical surface");
    for(double x:mesh.bounds)if(std::abs(x)>100000.)throw std::invalid_argument("local extent exceeds budget");
    JPH::VertexList vertices;
    JPH::IndexedTriangleList triangles;
    vertices.reserve(mesh.vertices.size());triangles.reserve(mesh.triangles.size());
    for(const auto& v:mesh.vertices)
        vertices.emplace_back(static_cast<float>(v.position.x),static_cast<float>(v.position.y),static_cast<float>(v.position.z));
    for(std::uint32_t i=0;i<mesh.triangles.size();++i){
        const auto& t=mesh.triangles[i];
        // Jolt material index remains 0; canonical material metadata lives
        // in the triangle record and is recovered using per-triangle user data.
        triangles.emplace_back(t.indices[0],t.indices[1],t.indices[2],0,i);
    }
    JPH::MeshShapeSettings settings(std::move(vertices),std::move(triangles));
    if(require_all_triangles&&settings.mIndexedTriangles.size()!=mesh.triangles.size())
        throw std::runtime_error("strict native ground rejected: Jolt sanitized input triangles");
    settings.mPerTriangleUserData=true;
    const auto result=settings.Create();
    if(result.HasError())throw std::runtime_error("Jolt canonical mesh creation failed");
    return result.Get();
}
}

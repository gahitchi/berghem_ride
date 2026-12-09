// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "mesh_world.hpp"
#include <string>
namespace br {
inline constexpr std::size_t collection_max_parts=128,collection_max_vertices=750000,collection_max_triangles=1500000;
struct CollectionPart {std::string id; WorldMesh mesh;};
struct CollectionHit {std::size_t part; MeshHit surface;};
// Immutable static diagnostic collection; caller must validate same-source
// manifest and topology before loading. No dynamic bodies or terrain fusion.
class DiagnosticCollectionWorld{
    struct Impl;
    std::unique_ptr<Impl> p_;
public:
    explicit DiagnosticCollectionWorld(std::vector<CollectionPart> parts);
    ~DiagnosticCollectionWorld();
    DiagnosticCollectionWorld(const DiagnosticCollectionWorld&)=delete;
    DiagnosticCollectionWorld& operator=(const DiagnosticCollectionWorld&)=delete;
    const std::vector<CollectionPart>& parts() const;
    std::optional<CollectionHit> raycast(Vec3 origin,Vec3 displacement) const;
};
}

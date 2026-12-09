// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "core.hpp"
#include <array>
#include <cstddef>
#include <span>
#include <vector>
namespace br {
inline constexpr std::size_t mesh_header_bytes=96, mesh_vertex_bytes=16, mesh_triangle_bytes=20;
inline constexpr std::size_t mesh_max_vertices=65536, mesh_max_triangles=131072;
inline constexpr std::size_t mesh_max_bytes=mesh_header_bytes+mesh_vertex_bytes*mesh_max_vertices+mesh_triangle_bytes*mesh_max_triangles;
struct MeshVertex {Vec3 position; std::uint32_t source_key;};
struct MeshTriangle {std::array<std::uint32_t,3> indices; std::uint32_t material,source_key;};
struct WorldMesh {
    GeoPoint origin;
    std::array<double,6> bounds{};
    std::vector<MeshVertex> vertices;
    std::vector<MeshTriangle> triangles;
    std::uint32_t version{1};
};
WorldMesh decode_diagnostic_mesh(std::span<const std::uint8_t> bytes);
void validate_diagnostic_mesh(const WorldMesh& mesh);
}

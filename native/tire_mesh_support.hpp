// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "world_mesh.hpp"
#include "tire_contact.hpp"
namespace br {
// Synthetic station IDs match the engineering-ground source zone IDs.
// The split station contains both source zones 7 and 8.
inline constexpr bool tread_station(std::uint32_t id){return (id>=1&&id<=7)||id==10;}
inline constexpr bool station_contains(std::uint32_t station,std::uint32_t zone){
    return zone==station||(station==7&&zone==8);
}
struct MeshTireContact{
    std::uint32_t triangle_index{};
    TirePlane plane;
    double compression_m{};
    std::uint32_t candidate_count{},penetrating_candidates{};
};
class FiniteTireSupport{
    struct Triangle{
        std::array<Vec3,3> points;
        Vec3 normal;
        std::array<double,4> bounds_xz;
        std::uint32_t index,source,material;
    };
    struct Edge{Vec3 a,b;bool boundary;};
    std::vector<Triangle> triangles_;
    std::vector<Edge> edges_;
public:
    explicit FiniteTireSupport(const WorldMesh&,std::uint32_t station);
    MeshTireContact select(const TireParameters&,const TireKinematics&) const;
};
}

// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <godot_cpp/classes/array_mesh.hpp>
#include <godot_cpp/classes/ref_counted.hpp>
#include <godot_cpp/variant/packed_byte_array.hpp>
#include <godot_cpp/variant/dictionary.hpp>
#include <godot_cpp/variant/packed_float64_array.hpp>
#include "mesh_world.hpp"
namespace br {
WorldMesh decode_checked_payload(const godot::PackedByteArray& data,const godot::String& expected_sha256);
godot::Ref<godot::ArrayMesh> build_render_mesh(const WorldMesh& mesh);
class BRDiagnosticMesh : public godot::RefCounted {
    GDCLASS(BRDiagnosticMesh,godot::RefCounted)
    std::unique_ptr<DiagnosticMeshWorld> world_;
protected:
    static void _bind_methods();
public:
    bool load_payload(const godot::PackedByteArray& data,const godot::String& expected_sha256);
    godot::Ref<godot::ArrayMesh> render_mesh() const;
    godot::Ref<godot::ArrayMesh> render_visual_payload(const godot::PackedByteArray& data,const godot::String& sha,const godot::PackedFloat64Array& origin) const;
    godot::Dictionary describe() const;
    godot::Dictionary raycast(godot::Vector3 origin,godot::Vector3 displacement) const;
};
}

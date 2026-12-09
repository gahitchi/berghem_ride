// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "godot_mesh_bridge.hpp"
#include "collection_world.hpp"
#include <godot_cpp/variant/array.hpp>
namespace br {
class BRDiagnosticCollection:public godot::RefCounted{
    GDCLASS(BRDiagnosticCollection,godot::RefCounted)
    std::unique_ptr<DiagnosticCollectionWorld> world_;
protected:
    static void _bind_methods();
public:
    bool load_parts(const godot::Array& parts);
    godot::Array render_parts() const;
    godot::Dictionary raycast(godot::Vector3 o,godot::Vector3 d) const;
};
}

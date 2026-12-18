# SPDX-License-Identifier: GPL-3.0-only
"""Destructive export pass in a disposable Blender process. Leave the master editable."""

import json
from collections import defaultdict
from pathlib import Path

import bpy as b

s = b.context.scene
objects = list(b.data.collections["Motorcycle assembly"].all_objects)
protected = {o.name for o in objects if o.get("loft")}
# Retain clean control topology in the export. One fewer evaluation step on the broad panels.
for obj in objects:
    for mod in obj.modifiers:
        if mod.type == "SUBSURF" and obj.name in protected:
            mod.levels = min(2, mod.levels)
b.context.view_layer.update()
dg = b.context.evaluated_depsgraph_get()
groups = defaultdict(list)
dims = []
counts = {}
evaluated = []
for o in objects:
    if o.type == "EMPTY":
        continue
    assert not o.hide_render, o.name
    parent = o.parent
    while parent.type != "EMPTY":
        parent = parent.parent
    ev = o.evaluated_get(dg)
    data = b.data.meshes.new_from_object(
        ev, preserve_all_data_layers=True, depsgraph=dg
    )
    counts[o.name] = len(data.loop_triangles)
    if data.uv_layers:
        uv = data.uv_layers.active
        for layer in list(data.uv_layers):
            if layer != uv:
                data.uv_layers.remove(layer)
        uv.name = "UVMap"
    # Keep the original datums and articulation parents. Batch only their rigid children.
    evaluated.append((o, data, o.matrix_world.copy(), parent))
    dims.extend([ev.matrix_world @ v.co for v in data.vertices])
print("Dense meshes", sorted(counts.items(), key=lambda p: -p[1])[:24])
receipt = {
    "source_triangles": sum(counts.values()),
    "mesh_objects": len(counts),
    "bounds_mm": [
        [round(min(axis) * 1000, 3), round(max(axis) * 1000, 3)] for axis in zip(*dims)
    ],
    "datums_mm": {
        o.name: [round(x * 1000, 3) for x in o.matrix_world.translation]
        for o in objects
        if o.type == "EMPTY" and o.name.startswith("BR_")
    },
}
del dims
for o, data, world, parent in evaluated:
    name = o.name
    b.data.objects.remove(o, do_unlink=True)
    obj = b.data.objects.new(name, data)
    s.collection.objects.link(obj)
    obj.parent = parent
    obj.matrix_world = world
    separate = (
        name == "LCD glass"
        or "signal prismatic" in name
        or "projector optic" in name
        or "Position light guide" in name
    )
    groups[name if separate else parent.name].append(obj)
    if (
        name not in protected
        and counts[name] > 10000
        and "tyre" not in name
        and "cast web" not in name
    ):
        m = obj.modifiers.new("Review reduction", "DECIMATE")
        m.ratio = 0.42
        m.use_collapse_triangulate = True
for mat in b.data.materials:
    if not mat.node_tree:
        continue
    p = next((x for x in mat.node_tree.nodes if x.type == "BSDF_PRINCIPLED"), None)
    if not p:
        continue
    for node in list(mat.node_tree.nodes):
        if node.type == "NORMAL_MAP" and "rubber" in mat.name:
            node.inputs["Strength"].default_value = 0.28
    if p.inputs["Transmission Weight"].default_value > 0:
        p.inputs["Transmission Weight"].default_value = 0
        p.inputs["Alpha"].default_value = 0.36
        if mat.name == "Clear moulded projector cover":
            # Approximate clear polycarbonate without runtime refraction.
            p.inputs[0].default_value = (0.068, 0.099, 0.135, 1)
            p.inputs["Alpha"].default_value = 0.19
        mat.surface_render_method = "BLENDED"
b.context.view_layer.update()
for key, group in groups.items():
    for o in group:
        if o.modifiers:
            with b.context.temp_override(object=o, active_object=o):
                b.ops.object.modifier_apply(modifier=o.modifiers[0].name)
    if len(group) > 1:
        with b.context.temp_override(
            active_object=group[0], selected_editable_objects=group
        ):
            b.ops.object.join()
        group[0].name = key + " finish"
    if group[0].data.uv_layers:
        group[0].data.uv_layers[0].active_render = True
b.ops.object.select_all(action="DESELECT")
for o in list(s.objects):
    if o.type == "EMPTY" or o in [g[0] for g in groups.values()]:
        o.select_set(True)
path = Path("assets/moto02/ZT125-U.glb").resolve()
b.ops.export_scene.gltf(
    filepath=str(path),
    use_selection=True,
    export_format="GLB",
    export_animations=False,
    export_yup=True,
    export_materials="EXPORT",
    export_cameras=False,
    export_lights=False,
)
raw = path.read_bytes()
# Joined meshes can lose the active render flag in Blender. All meshes have at most UV0.
end = 20 + int.from_bytes(raw[12:16], "little")
header = raw[20:end].replace(b'"texCoord":-1', b'"texCoord": 0')
raw = raw[:20] + header + raw[end:]
path.write_bytes(raw)
g = json.loads(raw[20 : 20 + int.from_bytes(raw[12:16], "little")])
prims = [p for m in g["meshes"] for p in m["primitives"]]
receipt.update(
    glb_bytes=len(raw),
    triangles=sum(g["accessors"][p["indices"]]["count"] // 3 for p in prims),
    meshes=len(g["meshes"]),
    surfaces=len(prims),
    materials=len(g["materials"]),
    images=len(g["images"]),
)
Path("assets/moto02/metrics.json").write_text(json.dumps(receipt, indent=2) + "\n")
print(receipt)

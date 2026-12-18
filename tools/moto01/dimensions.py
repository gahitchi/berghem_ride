# SPDX-License-Identifier: GPL-3.0-only
import bpy as b
from mathutils import Vector

s = b.context.scene
d = b.context.evaluated_depsgraph_get()
hit, p, no, f, o, m = s.ray_cast(d, Vector((0, -0.45, 1.3)), Vector((0, 0, -1)))
print("Seat", p, o.name)
low = []
for o in b.data.collections["Motorcycle assembly"].all_objects:
    if o.type == "MESH":
        e = o.evaluated_get(d)
        low.append((min((e.matrix_world @ v.co).z for v in e.data.vertices), o.name))
print(
    [
        (round(q * 1000, 1), n)
        for q, n in sorted(low)
        if not ("tyre" in n or "rim" in n or "mould line" in n)
    ][:12]
)
print(
    "external",
    [
        (i.name, i.filepath)
        for i in b.data.images
        if i.source == "FILE" and not i.packed_file
    ],
)

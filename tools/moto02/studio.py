# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path

import bpy as b
from mathutils import Vector

s = b.context.scene
s.render.film_transparent = False
s.render.resolution_x = 1800
s.render.resolution_y = 1120
s.render.resolution_percentage = 100
s.cycles.samples = 18
s.cycles.max_bounces = 6
s.cycles.use_denoising = True
s.render.image_settings.file_format = "PNG"
s.view_settings.look = "AgX - Medium High Contrast"
s.camera.location = (-3.85, -3.95, 1.58)
s.camera.rotation_euler = (
    (Vector((0, -0.68, 0.57)) - s.camera.location).to_track_quat("-Z", "Y").to_euler()
)
s.camera.data.type = "PERSP"
s.camera.data.lens = 71
b.ops.mesh.primitive_plane_add(size=200)
m = b.data.materials.new("Studio floor")
m.diffuse_color = (0.105, 0.127, 0.16, 1)
m.use_nodes = True
m.node_tree.nodes["Principled BSDF"].inputs[0].default_value = m.diffuse_color
s.view_settings.exposure = -0.72
b.context.object.data.materials.append(m)
for o in s.objects:
    if o.type == "LIGHT":
        o.data.energy *= 0.66
        o.data.shape = "RECTANGLE"
        o.data.size_y = 0.9
for i, (loc, energy, w, h) in enumerate(
    [
        ((1.2, 0.96, 2.4), 360, 3, 0.35),
        ((-2, 0.92, 1.32), 144, 1.8, 0.26),
        ((0.3, -1.7, 3.8), 245, 4, 1.2),
    ]
):
    d = b.data.lights.new("Soft box", "AREA")
    d.energy = energy
    d.shape = "RECTANGLE"
    d.size = w
    d.size_y = h
    o = b.data.objects.new("Soft box", d)
    s.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (
        (Vector((0, -0.65, 0.53)) - o.location).to_track_quat("-Z", "Y").to_euler()
    )
s.render.filepath = str(Path("output/moto02/studio.png").resolve())
b.ops.render.render(write_still=True)

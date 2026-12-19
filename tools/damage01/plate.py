# SPDX-License-Identifier: GPL-3.0-only
"""Offline Cycles inspection of recorded Godot mesh frames. No physics."""

import bpy
import sys
import json
from pathlib import Path
from mathutils import Matrix, Vector

out = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene


def load(path):
    bpy.ops.import_scene.gltf(filepath=str(Path(path).resolve()))
    return [o for o in bpy.context.selected_objects if o.type == "MESH"]


bike = load("assets/moto02/ZT125-U.glb")
for obj in bike:
    obj.parent = None
root = Path("../repo/output/cycle08/owner-review")
for name in [
    "ground-+2-+0/street-material-preview",
    "mura-east",
    "mura-grove0",
    "mura-ramparts",
    "mura-promenade",
    "mura-join",
    "bergamo-panorama",
]:
    load(root / (name + ".glb"))
s.render.engine = "CYCLES"
s.cycles.samples = 12
s.cycles.max_bounces = 4
s.cycles.use_denoising = True
s.render.resolution_percentage = 100
s.render.resolution_x = 1000
s.render.resolution_y = 625
s.world = bpy.data.worlds.new("Overcast")
s.world.color = (0.52, 0.62, 0.75)
bpy.ops.object.light_add(type="SUN", rotation=(0.45, -0.58, -0.5))
bpy.context.object.data.energy = 3
bpy.context.object.data.angle = 0.14
bpy.ops.object.camera_add()
cam = s.camera = bpy.context.object
cam.data.lens = 48
cam.data.clip_end = 1600
# glTF +Y up, Blender +Z up
basis = Matrix.Rotation(1.57079632679, 4, "X")
bpy.ops.object.light_add(type="AREA")
fill = bpy.context.object
fill.data.energy = 650
fill.data.shape = "DISK"
fill.data.size = 3
bpy.ops.object.light_add(type="AREA")
rim = bpy.context.object
rim.data.energy = 450
rim.data.color = (0.73, 0.86, 1)
rim.data.size = 2
for tick in [40, 84, 108, 188]:
    poses = json.loads((out / f"{tick}.json").read_text())
    for obj in bike:
        key = obj.name.replace("/", "_")
        if key not in poses:
            print("Hidden", obj.name)
            obj.hide_render = True
            continue
        obj.hide_render = False
        loc, *axes = poses[key]
        m = Matrix(axes).transposed().to_4x4()
        m.translation = Vector(loc)
        obj.matrix_world = basis @ m @ basis.inverted()
    pts = [
        o.matrix_world @ Vector(v)
        for o in bike
        if not o.hide_render
        for v in o.bound_box
    ]
    center = Vector(
        [0.5 * (min(p[i] for p in pts) + max(p[i] for p in pts)) for i in range(3)]
    )
    offset = Vector((0.85, -3.9, 1.27)) if tick == 40 else Vector((2.3, -4.8, 3.8))
    for lamp, delta in [(fill, Vector((1, -1.7, 2.4))), (rim, Vector((1.6, 2.0, 1.7)))]:
        lamp.location = center + delta
        lamp.rotation_euler = (-delta).to_track_quat("-Z", "Y").to_euler()
    cam.location = center + offset
    cam.rotation_euler = (-offset).to_track_quat("-Z", "Y").to_euler()
    s.render.filepath = str(out / f"{tick}.png")
    bpy.ops.render.render(write_still=True)

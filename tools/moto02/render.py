# SPDX-License-Identifier: GPL-3.0-only
"""Shared Cycle 01 cameras, plus detail cameras and surface diagnostics."""

import json
import sys
from pathlib import Path

import bpy as b
from mathutils import Matrix, Vector

s = b.context.scene
mode = sys.argv[sys.argv.index("--") + 1]
if mode in ("clay-", "oldclay-", "stripe-", "oldstripe-", "wire-"):
    mat = b.data.materials.new("Inspection")
    mat.use_nodes = True
    nd = mat.node_tree.nodes
    link = mat.node_tree.links.new
    p = nd["Principled BSDF"]
    p.inputs[0].default_value = (0.36, 0.385, 0.41, 1)
    p.inputs["Roughness"].default_value = 0.38
    if "stripe" in mode:
        tc = nd.new("ShaderNodeTexCoord")
        dot = nd.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        dot.inputs[1].default_value = (4, 1, 7)
        link(tc.outputs["Reflection"], dot.inputs[0])
        wave = nd.new("ShaderNodeMath")
        wave.operation = "PINGPONG"
        wave.inputs[1].default_value = 0.9
        link(dot.outputs[1], wave.inputs[0])
        ramp = nd.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.25
        ramp.color_ramp.elements[0].color = (0.011, 0.023, 0.04, 1)
        ramp.color_ramp.elements[1].position = 0.31
        link(wave.outputs[0], ramp.inputs[0])
        e = nd.new("ShaderNodeEmission")
        link(ramp.outputs[0], e.inputs[0])
        link(e.outputs[0], nd["Material Output"].inputs[0])
    if mode == "wire-":
        line = b.data.materials.new("Cage")
        line.use_nodes = True
        line.node_tree.nodes.get("Principled BSDF").inputs[0].default_value = (
            0.002,
            0.01,
            0.016,
            1,
        )
    for o in list(s.objects):
        if o.type not in ("MESH", "CURVE", "FONT"):
            continue
        if mode == "wire-" and o.get("loft"):
            copy = o.copy()
            copy.data = o.data.copy()
            copy.modifiers.clear()
            s.collection.objects.link(copy)
            copy.data.materials.clear()
            copy.data.materials.append(line)
            m = copy.modifiers.new("Control edges", "WIREFRAME")
            m.thickness = 0.0011
            m.use_boundary = True
            m.use_even_offset = False
            o.modifiers.clear()
            for f in o.data.polygons:
                f.use_smooth = False
        for slot in o.material_slots:
            slot.material = mat
        if "stripe" in mode and not o.name.startswith(
            (
                "Painted knee",
                "Tail painted",
                "Tank dorsal",
                "Rider saddle foam",
                "Raised passenger",
                "Dorsal keyless",
                "Projecting scalloped",
                "Angular mirror",
                "Lower radiator blade",
                "Belly pan side",
            )
        ):
            o.hide_render = True
views2 = {
    "flank": ((-2.5, -1.47, 1.34), (-0.13, -0.81, 0.805), 0.78),
    "nose": ((0.47, -2.62, 1.04), (0, -1.17, 0.862), 0.52),
    "mirror": ((-0.8, -2, 1.37), (-0.296, -1.05, 1.145), 0.354),
    "saddle": ((-1.52, 0.83, 1.36), (0, -0.224, 0.81), 0.935),
    "lower": ((-2.3, -1.16, 0.65), (-0.14, -0.793, 0.432), 0.79),
    "spine": ((1.1, 0.26, 1.95), (0, -0.70, 0.837), 0.87),
    "body": ((2.2, -1.52, 1.3), (0, -0.55, 0.72), 1.46),
    "exterior": ((2, -0.89, 0.83), (0, -0.75, 0.585), 1.48),
}
root = Path("output/moto02").resolve()
s = b.context.scene
args = sys.argv[sys.argv.index("--") + 1 :]
prefix, samples, width = args[:3]
s.render.engine = "CYCLES"
s.cycles.samples = int(samples)
s.cycles.use_denoising = True
s.cycles.max_bounces = 5
s.render.film_transparent = True
s.render.resolution_percentage = 100
s.render.image_settings.file_format = "PNG"
s.render.image_settings.color_mode = "RGBA"
s.render.use_compositing = False
for l in s.view_layers:
    l.use = l == b.context.view_layer
target = (0, -0.67, 0.62)
views = {
    "hero": ((-3.44, -3.72, 1.58), target, 2.38),
    "left": ((5, -0.677, 0.65), target, 2.32),
    "right": ((-5, -0.677, 0.65), target, 2.32),
    "head": ((0, -5, 0.68), (0, -0.87, 0.63), 1.48),
    "back": ((0, 4, 0.74), (0, -0.4, 0.63), 1.48),
    "aft": ((3.45, 2.82, 1.58), target, 2.39),
    "ride": ((0, -0.366, 1.522), (0, -1.02, 1.033), 34),
    "meter": ((-0.023, -0.695, 1.36), (0, -1.063, 1.042), 85),
    "controls": ((-0.52, -0.533, 1.26), (-0.239, -0.936, 1.038), 41),
    "wheel": ((-1.51, -2.16, 0.62), (0, -1.34, 0.31), 0.83),
    "power": ((-1.7, -0.51, 0.69), (-0.124, -0.60, 0.395), 0.85),
    "tailseat": ((1.26, 0.78, 1.44), (0, -0.16, 0.806), 1.09),
    "chain": ((1.64, 0.42, 0.76), (0, -0.222, 0.382), 1.15),
    "tank": ((1.58, -1.54, 1.4), (0, -0.855, 0.704), 1.05),
}
views.update(views2)
photos = {v["slug"]: v for v in json.loads(Path("tools/moto01/poses.json").read_text())}
for name in args[3:]:
    d = b.data.cameras.new(name)
    cam = b.data.objects.new(name, d)
    s.collection.objects.link(cam)
    s.camera = cam
    d.clip_start = 0.01
    d.sensor_fit = "HORIZONTAL"
    w = int(width)
    if name in views:
        p, t, l = views[name]
        cam.location = p
        cam.rotation_euler = (Vector(t) - Vector(p)).to_track_quat("-Z", "Y").to_euler()
        if l < 5:
            d.type = "ORTHO"
            d.ortho_scale = l
        else:
            d.lens = l
        h = round(w * (0.92 if name in ["head", "back", "wheel"] else 0.61))
    else:
        v = photos[name]
        cam.location = v["location"]
        cam.rotation_euler = Matrix(v["rotation_rows"]).transposed().to_euler()
        W, H = v["size"]
        h = round(w * H / W)
        cx, cy = v.get("principal_px", (W / 2, H / 2))
        d.shift_x = (W / 2 - cx) / W
        d.shift_y = (cy - H / 2) / W
        d.lens = v["lens_mm_36mm_gate"]
    s.render.resolution_x = w
    s.render.resolution_y = h
    s.render.filepath = str(root / (prefix + name + ".png"))
    b.ops.render.render(write_still=True)

# SPDX-License-Identifier: GPL-3.0-only
"""Run in a fresh headless Blender process."""

import json
import math
import os
import sys
from pathlib import Path

import bpy as b
import numpy as np
from mathutils import Matrix

sys.path.insert(0, os.environ["T"])
from finishes import RECIPES, bake, finish
from surfaces import (
    cage,
    deviation,
    evaluated,
    from_cad,
    hose,
    inspect,
    metres,
    node,
    profile,
    seam,
    shell_atlas,
    smooth_nodes,
    tree,
)

out = Path(os.environ["OUT"])
cad = json.loads((out / "cad.json").read_text())
b.ops.wm.read_factory_settings(use_empty=True)
scene = b.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 2
scene.cycles.use_denoising = False
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.view_settings.look = "AgX - Medium High Contrast"
mats = {k: finish(k) for k in RECIPES}
rig = node("Rig")
base = from_cad("Bracket", cad["Bracket"], mats["Machined"], rig)
pivot = node("Swivel", None, base, cad["Bracket"]["attachments_mm"]["Swivel"])
elbow = from_cad("Tube", cad["Tube"], mats["Cast"], pivot)
tip = node("Outlet", None, elbow, cad["Tube"]["attachments_mm"]["Outlet"])
fixed = node("Fastener", None, base, cad["Bracket"]["attachments_mm"]["Fastener"])
wire = hose(
    "Cable",
    [(34, 0, 8), (34, -8, 18), (22, -12, 22), (8, 0, 17)],
    1.35,
    mats["Rubber"],
    base,
)
smooth_nodes(wire)
# A separate symmetric, double-curved section coupon.
sections = []
for y, width, z, rise in [
    (-27, 37, 2, 6),
    (-26, 38, 2, 6),
    (-18, 45, 5, 10),
    (-5, 48, 7, 15),
    (10, 46, 6, 13),
    (22, 38, 2, 9),
    (24, 35, 1, 7),
    (25, 34, 1, 7),
]:
    sections.append(
        [
            (
                width * u,
                y + 3 * u * u,
                z + rise * (1 - u * u) - 2 * math.exp(-40 * u * u),
            )
            for u in [-1, -0.97, -0.78, -0.44, -0.16, 0, 0.16, 0.44, 0.78, 0.97, 1]
        ]
    )
panel = cage("Panel", sections, mats["Enamel"], rig, (0, 76, 0), 3)
solid = panel.modifiers.new("Skin gauge", "SOLIDIFY")
solid.thickness = 0.001
solid.offset = -1
stripe = cage(
    "Decal",
    [[(x, y, 28) for x in (11, 12, 15, 16)] for y in range(-20, 21, 5)],
    mats["Mark"],
    panel,
    (0, 0, 0),
    2,
)
shrink = stripe.modifiers.new("Conform", "SHRINKWRAP")
shrink.target = panel
shrink.wrap_method = "PROJECT"
shrink.use_project_z = True
shrink.use_negative_direction = True
shrink.use_positive_direction = False
shrink.offset = 0.00035
b.context.view_layer.update()
high = evaluated(panel)
result = {"high": inspect(high), "cad": {}}
for obj in [base, elbow]:
    part = cad[obj.name]
    assert np.allclose(
        obj.matrix_world.translation[:], metres(part["assembly_mm"]), atol=1e-7
    )
    verts = np.array([v.co[:] for v in obj.data.vertices]) * 1000
    delta = float(np.max(abs(verts - part["vertices_mm"])))
    stats = inspect(obj.data)
    assert (
        delta < 1e-4
        and abs(stats["volume_mm3"] / part["properties"]["volume_mm3"] - 1) < 0.005
    )
    result["cad"][obj.name] = {
        "mesh": stats,
        "transfer_max_mm": delta,
        "solid": part["properties"],
    }
assert len(evaluated(wire).polygons) > 0
assert not tree(elbow.data, elbow.matrix_world).overlap(
    tree(base.data, base.matrix_world)
)
# A positive control overlapping a translated copy.
assert tree(base.data).overlap(tree(base.data, Matrix.Translation((0.02, 0.01, 0.004))))
result["profile"] = profile(high)
# Measure mating edges without fusing the two halves. Verify gap and flushness independently.
edge = np.array([v.co[:] for v in high.vertices if v.co.x > 0.044])
result["test_seam"] = seam(
    edge, edge + np.array([0.002, 0, 0.0002]), [1, 0, 0], [0, 0, 1]
)
assert (
    abs(result["test_seam"]["gap_mean_mm"] - 2) < 1e-5
    and abs(result["test_seam"]["flush_max_mm"] - 0.2) < 1e-5
)
# Bake on a disposable evaluated solid. Preserve the editable cage and modifiers.
result["uv_area"] = shell_atlas(high)
target = node("BakeTarget", high)
paint, std = bake(target, out)
paint.use_fake_user = True
b.data.objects.remove(target, do_unlink=True)
result["base_blue_std"] = std
parts = [rig, base, pivot, elbow, tip, fixed, panel, stripe, wire]
original = panel.data
stack = list(panel.modifiers)
result["lods"] = []
for level in [2, 1]:
    panel.modifiers[0].levels = level
    b.context.view_layer.update()
    low = evaluated(panel)
    stat = inspect(low)
    stat["uv_area"] = shell_atlas(low)
    panel.data = low
    panel.data.materials[0] = paint
    for modifier in stack:
        modifier.show_viewport = modifier.show_render = False
    b.context.view_layer.update()
    dev = deviation(high, low)
    assert dev["max_mm"] < {2: 0.35, 1: 1.2}[level]
    result["lods"].append(dict(level=level, **stat, **dev))
    b.ops.object.select_all(action="DESELECT")
    for o in parts:
        o.select_set(True)
    status = b.ops.export_scene.gltf(
        filepath=str(out / f"rig{level}.glb"),
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_yup=True,
        export_extras=True,
        export_animations=False,
        export_tangents=True,
    )
    assert status == {"FINISHED"}
    panel.data = original
    for modifier in stack:
        modifier.show_viewport = modifier.show_render = True
panel.modifiers[0].levels = 2
b.context.view_layer.update()
panel_tree = tree(evaluated(panel))
dist = [panel_tree.find_nearest(v.co)[3] * 1000 for v in evaluated(stripe).vertices]
result["decal_gap_mm"] = [min(dist), max(dist)]
assert min(dist) > 0.15 and max(dist) < 0.5
panel.modifiers[0].levels = 3
panel.data.materials[0] = mats["Enamel"]
scene.world = b.data.worlds.new("Studio")
scene.world.color = (0.27, 0.30, 0.34)
cam = node("Camera", b.data.cameras.new("Camera"))
cam.data.clip_start = 0.001
cam.data.sensor_fit = "HORIZONTAL"
cam.data.sensor_width = 36
scene.camera = cam


def aim(o, xyz, target):
    o.location = metres(xyz)
    o.rotation_euler = (metres(target) - o.location).to_track_quat("-Z", "Y").to_euler()


for i, (position, watts, width, height) in enumerate(
    [
        ((-80, -100, 155), 0.75, 0.16, 0.07),
        ((120, 100, 80), 0.65, 0.13, 0.025),
        ((-100, 130, 80), 0.55, 0.14, 0.035),
    ]
):
    light = node("Softbox" + str(i), b.data.lights.new("Softbox", "AREA"))
    light.data.energy = watts
    light.data.shape = "RECTANGLE"
    light.data.size = width
    light.data.size_y = height
    aim(light, position, (0, 35, 5))


def render(name, eye, target, size=(800, 620), only=None, ortho=0, samples=10):
    for obj in parts:
        obj.hide_render = only is not None and obj not in only
    aim(cam, eye, target)
    cam.data.lens = 52
    cam.data.type = "ORTHO" if ortho else "PERSP"
    if ortho:
        cam.data.ortho_scale = ortho * 0.001
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.filepath = str(out / (name + ".png"))
    scene.cycles.samples = samples
    scene.cycles.use_denoising = samples >= 6
    b.context.view_layer.update()
    assert b.ops.render.render(write_still=True) == {"FINISHED"}
    return {
        "slug": name,
        "size": size,
        "location": list(cam.location * 1000),
        "rotation_rows": [list(row) for row in cam.matrix_world.to_3x3().transposed()],
        "lens_mm_36mm_gate": cam.data.lens,
    }


scene.render.film_transparent = True
poses = [
    render("angle" + str(i), eye, (0, 0, 4), (480, 360), [base], samples=3)
    for i, eye in enumerate(
        [(55, -123, 146), (-104, 58, 150), (90, 146, 101), (-45, -168, 100)]
    )
]
(out / "poses.json").write_text(json.dumps(poses, indent=2))

scene.render.film_transparent = False
b.ops.mesh.primitive_plane_add(size=4, location=(0, 0, -0.00015))
floor = b.context.object
floor.data.materials.append(finish("Satin", 0.52))
render("studio", (138, -153, 206), (0, 36, 6), (960, 800), samples=18)
b.ops.wm.save_as_mainfile(filepath=str(out / "master.blend"))
render("section", (0, -44, 74), (0, 76, 10), (800, 440), [panel, stripe], ortho=111)
scene.render.engine = "BLENDER_EEVEE"
scene.eevee.taa_render_samples = 4
render("eevee", (-148, -126, 223), (0, 36, 6), (640, 540))
scene.render.engine = "CYCLES"
for i, mat in enumerate(mats.values()):
    b.ops.mesh.primitive_uv_sphere_add(
        segments=64,
        ring_count=32,
        radius=0.009,
        location=((i - 5) * 0.021, 0.04, 0.009),
    )
    b.context.object.data.materials.append(mat)
    b.ops.object.shade_smooth()
render("finishes", (0, -70, 110), (0, 40, 9), (1320, 150), [], ortho=232, samples=12)
(out / "blender.json").write_text(json.dumps(result, indent=2))
print(result)

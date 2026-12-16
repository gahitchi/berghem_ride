# SPDX-License-Identifier: GPL-3.0-only
"""Headless Blender authoring scene. The reference stays external to the GLB."""

import json
import sys
from pathlib import Path

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

folder = Path(sys.argv[-1]).resolve()
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.resolution_x = 861
scene.render.resolution_y = 725
scene.render.resolution_percentage = 100
bpy.ops.object.camera_add()
cam = scene.camera = bpy.context.object
cam.data.sensor_fit = "HORIZONTAL"
cam.data.show_background_images = True
photo = cam.data.background_images.new()
photo.image = bpy.data.images.load(str(folder / "refs/tpl-000.jpg"))
photo.display_depth = "FRONT"
photo.alpha = 0.48
# DBGT outer corners, provisional façade divisions from TPL inventory p6.
# Local right, negative depth toward street, height above entrance.
controls = [
    (-8.59, 0.32, 10.51, 166, 109),
    (6.21, 0.01, 10.51, 590, 77),
    (-4.65, 0, 6.1, 273, 247),
    (2.3, 0, 6.1, 475, 238),
    (-4.65, 0, 0, 277, 436),
    (2.3, 0, 0, 479, 431),
    (-6.35, -0.3, 9.7, 221, 129),
    (3.75, -0.3, 9.7, 522, 108),
]


def project(params):
    x, d, h, yaw, pitch, roll, f = params
    cam.location = (x, -d, h)
    cam.rotation_euler = (np.pi / 2 + pitch, roll, yaw)
    cam.data.lens = f * 36 / 861
    bpy.context.view_layer.update()
    uv = [world_to_camera_view(scene, cam, Vector(row[:3])) for row in controls]
    return np.array([[u.x * 861, (1 - u.y) * 725] for u in uv])


def error(p):
    return np.r_[
        (project(p) - np.array(controls)[:, 3:]).ravel(),
        (p[2] - 2) * 6,
        (p[1] - 19) * 0.65,
    ]


p = np.array([2.0, 19.0, 2.0, 0.09, 0.04, 0.0, 540.0])
for i in range(25):
    e = error(p)
    jac = np.column_stack(
        [
            (error(p + dp) - e) / dp.max()
            for dp in np.diag([0.01, 0.01, 0.01, 0.0003, 0.0003, 0.0003, 0.2])
        ]
    )
    p -= np.linalg.lstsq(jac, e, rcond=None)[0] * 0.7
uv = project(p)
residual = np.linalg.norm(uv - np.array(controls)[:, 3:], axis=1)
# A single editable louvre bank for every shutter in the package.
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
obj = bpy.context.object
obj.name = "Persiana • 12 slats"
tree = bpy.data.node_groups.new("Persiana", "GeometryNodeTree")
tree.interface.new_socket(
    name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry"
)
line = tree.nodes.new("GeometryNodeMeshLine")
line.inputs["Count"].default_value = 12
line.inputs["Offset"].default_value = (0, 0, 0.108)
cube = tree.nodes.new("GeometryNodeMeshCube")
cube.inputs["Size"].default_value = (0.432, 0.027, 0.093)
instance = tree.nodes.new("GeometryNodeInstanceOnPoints")
instance.inputs["Rotation"].default_value = (0.44, 0, 0)
realize = tree.nodes.new("GeometryNodeRealizeInstances")
output = tree.nodes.new("NodeGroupOutput")
for a, b, socket in [
    (line, instance, "Points"),
    (cube, instance, "Instance"),
    (instance, realize, "Geometry"),
    (realize, output, "Geometry"),
]:
    tree.links.new(a.outputs[0], b.inputs[socket])
for i, node in enumerate([line, instance, realize, output]):
    node.location = (i * 250, 0)
cube.location.y = -340
obj.modifiers.new("Slats", "NODES").node_group = tree
ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
mesh = ev.to_mesh()
mesh.calc_loop_triangles()
assert len(mesh.loop_triangles) == 144
result = {
    "blender": bpy.app.version_string,
    "controls": controls,
    "projected": uv.tolist(),
    "pixel_errors": residual.tolist(),
    "rms_px": float(np.sqrt(np.mean(residual**2))),
    "params": p.tolist(),
    "vertices": [list(v.co) for v in mesh.vertices],
    "faces": [list(t.vertices) for t in mesh.loop_triangles],
}
ev.to_mesh_clear()
obj.hide_set(True)
print("FIT", p, residual)
(folder / "model.json").write_text(json.dumps(result, indent=2))
# Optional completed environment in station coordinates for overlay review.
if (folder / "station-review.glb").exists():
    bpy.ops.import_scene.gltf(filepath=str(folder / "station-review.glb"))
bpy.ops.wm.save_as_mainfile(filepath=str(folder / "match.blend"), compress=True)

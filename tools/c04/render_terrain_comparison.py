# SPDX-License-Identifier: GPL-3.0-only
"""Render baseline and reconstructed C04 sessions with identical Blender cameras."""
import argparse
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector

# Metres in the shared Godot X/up/south frame.
VIEWS = {
    "junction": ((156, 12.5, 107), (113, 9.0, 81), 35),
    "gate": ((110, 11.6, 82), (83, 11.4, 94), 34),
    "west-apron": ((44, 11.3, 83), (44, 13.5, 57), 35),
    "overview": ((193, 109, 170), (109, 8, 94), 35),
}


def blender_point(xyz):
    x, y, z = xyz
    return Vector((x, -z, y))


def render(session, suffix, output):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for name in ("street-material-preview.glb", "landmarks-provisional.glb"):
        bpy.ops.import_scene.gltf(filepath=str(session / name))
    for material in bpy.data.materials:
        if material.node_tree:
            shader = next((node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED"), None)
            if shader:
                material.diffuse_color = shader.inputs["Base Color"].default_value
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = 1100
    scene.render.resolution_y = 660
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "Standard"
    shading = scene.display.shading
    shading.light = "STUDIO"
    shading.color_type = "MATERIAL"
    shading.show_shadows = True
    shading.show_cavity = True
    shading.cavity_type = "BOTH"
    shading.show_specular_highlight = False
    shading.background_type = "WORLD"
    scene.world = bpy.data.worlds.new("C04 review background")
    scene.world.color = (.13, .16, .19)
    camera_data = bpy.data.cameras.new("C04 matched camera")
    camera = bpy.data.objects.new("C04 matched camera", camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera_data.clip_start = .1
    camera_data.clip_end = 450
    for name, (eye, target, lens) in VIEWS.items():
        camera.location = blender_point(eye)
        camera.rotation_euler = (blender_point(target) - camera.location).to_track_quat("-Z", "Y").to_euler()
        camera_data.lens = lens
        scene.render.filepath = str(output / f"{name}-{suffix}.png")
        bpy.ops.render.render(write_still=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("before", "after", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    render(args.before.resolve(), "before", output)
    render(args.after.resolve(), "after", output)
    (output / "cameras.json").write_text(json.dumps(VIEWS, indent=2) + "\n")


if __name__ == "__main__":
    main()

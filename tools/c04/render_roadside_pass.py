# SPDX-License-Identifier: GPL-3.0-only
"""Render pinned, matched C04 roadside views in Blender's background mode."""

import argparse
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector


def blender(local):
    return Vector((local[0], -local[2], local[1]))


def import_glb(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    return set(bpy.data.objects) - before


def scenery(package):
    manifest = json.loads((package / "manifest.json").read_bytes())
    return [*(part["id"] + "/street-material-preview.glb" for part in manifest["parts"]),
            "colle-aperto/landmarks-provisional.glb", "funicolare-bassa.glb", "viale-delle-mura.glb",
            "bergamo-terrain.glb", "bergamo-panorama.glb", "west-hills.glb", "san-vigilio-castle.glb"]


def configure():
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.eevee.taa_render_samples = 16
    scene.world = bpy.data.worlds.new("Sky")
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes.get("Background")
    sky.inputs["Color"].default_value = (.61, .71, .86, 1)
    sky.inputs["Strength"].default_value = .7
    bpy.ops.object.light_add(type="SUN", rotation=(.50, -.61, -.82))
    bpy.context.object.data.energy = 2.45
    bpy.context.object.data.angle = .065
    scene.view_settings.view_transform = "AgX"
    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.data.clip_start = .08
    camera.data.clip_end = 5600
    return scene, camera


def look(camera, eye, target, lens):
    camera.location = blender(eye)
    camera.rotation_euler = (blender(target) - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.lens = lens


def render(scene, path):
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def material_previews(candidate, out, scene, camera):
    # Four maps share the same scale, camera and illumination conventions.
    library = candidate / "material-library"
    registry = json.loads((library / "provenance.json").read_bytes())
    scene.render.resolution_x = 560
    scene.render.resolution_y = 420
    scene.camera.data.clip_end = 40
    look(camera, (1.55, 1.65, 1.8), (0, 0, 0), 40)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, -.10))
    sample = bpy.context.object
    sample.dimensions = (1.24, 1.24, .20)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bevel = sample.modifiers.new("Edge radius", "BEVEL")
    bevel.width = .011
    bevel.segments = 3
    for name in registry:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        shader = nodes.get("Principled BSDF")
        uv = nodes.new("ShaderNodeTexCoord")
        mapping = nodes.new("ShaderNodeVectorMath")
        mapping.operation = "SCALE"
        mapping.inputs["Scale"].default_value = 1.24 / registry[name]["span_m"]
        links.new(uv.outputs["UV"], mapping.inputs[0])
        textures = {}
        for channel in ("albedo", "normal", "orm"):
            node = nodes.new("ShaderNodeTexImage")
            node.image = bpy.data.images.load(str(library / name / (channel + ".png")))
            node.image.colorspace_settings.name = "sRGB" if channel == "albedo" else "Non-Color"
            links.new(mapping.outputs["Vector"], node.inputs["Vector"])
            textures[channel] = node.outputs["Color"]
        norm = nodes.new("ShaderNodeNormalMap")
        links.new(textures["normal"], norm.inputs["Color"])
        links.new(norm.outputs["Normal"], shader.inputs["Normal"])
        orm = nodes.new("ShaderNodeSeparateColor")
        links.new(textures["orm"], orm.inputs["Color"])
        links.new(textures["albedo"], shader.inputs["Base Color"])
        links.new(orm.outputs["Green"], shader.inputs["Roughness"])
        sample.data.materials.clear()
        sample.data.materials.append(mat)
        render(scene, out / f"material-{name}.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "candidate", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--view", action="append")
    parser.add_argument("--without-materials", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    baseline, candidate, out = (p.resolve() for p in (args.baseline, args.candidate, args.output))
    out.mkdir(parents=True, exist_ok=False)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    common = set()
    variants = {"before": set(), "after": set()}
    receipt_path = next(candidate / filename for filename in (
        "branch-roadside-pass.json", "corridor-roadside-pass.json", "roadside-pass.json")
        if (candidate / filename).is_file())
    receipt = json.loads(receipt_path.read_bytes())
    revised = {*receipt.get("scenery_files", ["san-vigilio-castle.glb"]), *(
        part + "/street-material-preview.glb" for part in receipt["ground_visuals"])}
    for rel in scenery(baseline):
        if rel in revised:
            variants["before"].update(import_glb(baseline / rel))
            variants["after"].update(import_glb(candidate / rel))
        else:
            common.update(import_glb(baseline / rel))
    scene, camera = configure()
    views = json.loads((candidate / "review-cameras.json").read_bytes())
    for name in (args.view or views):
        view = views[name]
        look(camera, view["eye"], view["target"], view["lens"])
        for variant in variants:
            for label, objects in variants.items():
                for obj in objects:
                    obj.hide_render = label != variant
            render(scene, out / f"{name}-{variant}.png")
    for obj in common.union(*variants.values()):
        obj.hide_render = True
    if not args.without_materials:
        material_previews(candidate, out, scene, camera)


if __name__ == "__main__":
    main()

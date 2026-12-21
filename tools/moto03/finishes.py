# SPDX-License-Identifier: GPL-3.0-only
"""Studio recipes only. Values are synthetic linear RGB, metallic and roughness."""

import bpy as b
import numpy as np

RECIPES = {
    "Enamel": ((0.012, 0.21, 0.33), 0.62, 0.26),
    "Cast": ((0.46, 0.5, 0.56), 0.88, 0.43),
    "Machined": ((0.62, 0.69, 0.74), 0.96, 0.21),
    "Steel": ((0.35, 0.39, 0.45), 0.97, 0.27),
    "Rubber": ((0.014, 0.018, 0.022), 0, 0.68),
    "Grain": ((0.03, 0.04, 0.055), 0, 0.46),
    "Satin": ((0.075, 0.095, 0.115), 0, 0.29),
    "Vinyl": ((0.055, 0.028, 0.022), 0, 0.58),
    "Lens": ((0.76, 0.92, 1), 0, 0.06),
    "Lamp": ((1, 0.15, 0.02), 0, 0.21),
    "Mark": ((1, 0.33, 0.045), 0.1, 0.29),
}


def finish(key, tint=1):
    rgb, metal, rough = RECIPES[key]
    mat = b.data.materials.new(key)
    mat.use_nodes = True
    n = mat.node_tree.nodes
    link = mat.node_tree.links.new
    p = n["Principled BSDF"]
    p.inputs["Base Color"].default_value = mat.diffuse_color = (
        *(x * tint for x in rgb),
        1,
    )
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if key == "Enamel":
        p.inputs["Coat Weight"].default_value = 0.65
        p.inputs["Coat Roughness"].default_value = 0.14
    if key in ["Enamel", "Cast", "Grain", "Vinyl", "Rubber"]:
        noise = n.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 180 if key == "Enamel" else 85
        noise.inputs["Detail"].default_value = 2
        bump = n.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.18
        bump.inputs["Distance"].default_value = 0.000045 if key == "Enamel" else 0.0003
        link(noise.outputs[0], bump.inputs["Height"])
        link(bump.outputs[0], p.inputs["Normal"])
        if key == "Enamel":
            ramp = n.new("ShaderNodeValToRGB")
            for el, pos, scale in zip(
                ramp.color_ramp.elements, [0.42, 0.65], [0.63, 1.55]
            ):
                el.position = pos
                el.color = (*(x * scale * tint for x in rgb), 1)
            link(noise.outputs[0], ramp.inputs[0])
            link(ramp.outputs[0], p.inputs[0])
    if key == "Lens":
        p.inputs["Transmission Weight"].default_value = 0.93
        p.inputs["IOR"].default_value = 1.48
    if key == "Lamp":
        p.inputs["Emission Color"].default_value = (*rgb, 1)
        p.inputs["Emission Strength"].default_value = 4
    return mat


def bake(obj, out):
    b.ops.object.select_all(action="DESELECT")
    b.context.view_layer.objects.active = obj
    obj.select_set(True)
    mat = obj.data.materials[0]
    n = mat.node_tree.nodes
    link = mat.node_tree.links.new
    p = n["Principled BSDF"]
    dest = n["Material Output"].inputs[0]
    emit = n.new("ShaderNodeEmission")
    target = n.new("ShaderNodeTexImage")
    n.active = target
    maps = {}
    for name in ["Base Color", "Roughness", "Metallic", "Normal"]:
        img = b.data.images.new(name, 256, 256, alpha=False)
        if name != "Base Color":
            img.colorspace_settings.name = "Non-Color"
        target.image = img
        if name != "Normal":
            socket = p.inputs[name]
            if socket.is_linked:
                link(socket.links[0].from_socket, emit.inputs[0])
            else:
                for wire in list(emit.inputs[0].links):
                    mat.node_tree.links.remove(wire)
                emit.inputs[0].default_value = (socket.default_value,) * 3 + (1,)
            link(emit.outputs[0], dest)
        else:
            link(p.outputs[0], dest)
        assert b.ops.object.bake(
            type="NORMAL" if name == "Normal" else "EMIT", margin=3
        ) == {"FINISHED"}
        img.filepath_raw = str(out / (name + ".png"))
        img.file_format = "PNG"
        img.save()
        img.pack()
        maps[name] = img
    n.remove(emit)
    n.remove(target)
    runtime = b.data.materials.new("Baked enamel")
    runtime.use_nodes = True
    n = runtime.node_tree.nodes
    link = runtime.node_tree.links.new
    p = n["Principled BSDF"]
    for name, img in maps.items():
        tex = n.new("ShaderNodeTexImage")
        tex.image = img
        src = tex.outputs[0]
        if name == "Normal":
            normal = n.new("ShaderNodeNormalMap")
            link(src, normal.inputs[1])
            src = normal.outputs[0]
        link(src, p.inputs[name])
    pixels = np.array(maps["Base Color"].pixels[:]).reshape(256, 256, 4)[
        32:-32, 32:-32, 2
    ]
    assert pixels.std() > 0.01
    return runtime, float(pixels.std())

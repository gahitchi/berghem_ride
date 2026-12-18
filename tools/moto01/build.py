# SPDX-License-Identifier: GPL-3.0-only
"""Cycle 01. All hand-authored stations below are in millimetres, relative to rear contact."""

import math
import os
from math import cos, pi, sin, tau
from pathlib import Path

import bmesh
import bpy as b
from mathutils import Matrix
from mathutils import Vector as V

src = Path(os.environ["A"])
s = b.context.scene
for other in list(b.data.scenes):
    if other != s:
        b.data.scenes.remove(other)
s.name = "Cycle 01 | ZT125-U • LCD"
assembly = b.data.collections["Motorcycle assembly"]
get = s.objects.__getitem__
for t in list(b.data.texts):
    b.data.texts.remove(t)
for o in list(assembly.all_objects):
    if o.hide_render or o.name.startswith(
        (
            "Grip groove land",
            "Switch push button",
            "Tell-tale window",
            "Unlit LCD",
            "Reservoir lid screw",
            "Bar clamp ",
            "Front moulded sidewall ridge",
            "Rear moulded sidewall ridge",
            "Crankcase centre medallion",
            "Concentric cover bead",
        )
    ):
        b.data.objects.remove(o, do_unlink=True)
for group in [b.data.images, b.data.materials, b.data.objects, b.data.collections]:
    for item in group:
        item.use_fake_user = False
b.data.orphans_purge(do_recursive=True)


def shader(mat):
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def finish(name, colour, metal, rough):
    m = b.data.materials.new(name)
    m.use_nodes = True
    p = shader(m)
    m.diffuse_color = p.inputs[0].default_value = (*colour, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    return m


alloy = finish("Shot blasted magnesium", (0.115, 0.126, 0.14), 0.81, 0.36)
gun = finish("Satin black hard anodising", (0.029, 0.033, 0.039), 0.72, 0.29)
ink = finish("Recesses", (0.002, 0.003, 0.004), 0, 0.76)
poly = finish("ABS switch moulding", (0.016, 0.017, 0.021), 0, 0.35)
red = finish("Scarlet kill rocker", (0.63, 0.017, 0.007), 0, 0.31)
silver = finish("Turned stainless", (0.44, 0.48, 0.53), 0.88, 0.21)
ivory = finish("Switch legends", (0.76, 0.78, 0.8), 0.07, 0.38)
soft = finish("Grip elastomer", (0.012, 0.014, 0.016), 0, 0.52)
steer = "BR_STEERING"
motor = "Engine and transmission"
# Refined original paint masks, projected UVs already on the calibrated shells.
for o in assembly.all_objects:
    if o.type != "MESH":
        continue
    for m in o.data.materials:
        if not m:
            continue
        p = shader(m)
        if "factory marking" in m.name:
            k = m.name.split(" •")[0].split()[-1]
            path = src / "conservative-refinement/artwork" / (k + "-color.png")
            if k.endswith(("tank", "tail")):
                path = Path("output/moto01").resolve() / (k + "-color.png")
            if path.exists():
                n = m.node_tree.nodes["Image Texture"]
                n.image = b.data.images.load(str(path))
                n.image.pack()
                m.node_tree.links.new(n.outputs[0], p.inputs[0])
            for i, val in [("Metallic", 0.31), ("Roughness", 0.39)]:
                inp = p.inputs[i]
                for l in list(inp.links):
                    m.node_tree.links.remove(l)
                inp.default_value = val
            if "badge" in k or "duct" in k:
                p.inputs["Metallic"].default_value = 0.04
                p.inputs["Roughness"].default_value = 0.48
        if "Diamond-cut" in m.name:
            p.inputs[0].default_value = (0.51, 0.54, 0.58, 1)
            p.inputs["Roughness"].default_value = 0.24
        if "petrol blue" in m.name:
            p.inputs["Roughness"].default_value = 0.38
        if "Anthracite" in m.name:
            p.inputs["Roughness"].default_value = 0.45
        if "road tyre" in m.name:
            p.inputs[0].default_value = (0.009, 0.01, 0.012, 1)
        if "recessed tread" in m.name:
            p.inputs[0].default_value = (0.001, 0.001, 0.001, 1)
        m.diffuse_color = p.inputs[0].default_value


def mesh(name, verts, faces, mat, parent, bevel=0, smooth=False):
    data = b.data.meshes.new(name)
    data.from_pydata([V(p) * 0.001 for p in verts], [], faces)
    data.materials.append(mat)
    bm = bmesh.new()
    bm.from_mesh(data)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(data)
    bm.free()
    if smooth:
        for f in data.polygons:
            f.use_smooth = True
    o = b.data.objects.new(name, data)
    assembly.objects.link(o)
    o.parent = get(parent)
    o.matrix_parent_inverse = o.parent.matrix_world.inverted()
    if bevel:
        m = o.modifiers.new("Cast fillets", "BEVEL")
        m.width = bevel * 0.001
        m.segments = 3
        m.harden_normals = True
        o.modifiers.new("Plane highlights", "WEIGHTED_NORMAL")
    return o


def loft(name, rings, mat, parent=steer, bevel=0, smooth=False, closed=False):
    n = len(rings[0])
    l = len(rings)
    faces = [
        (
            j * n + i,
            j * n + (i + 1) % n,
            ((j + 1) % l) * n + (i + 1) % n,
            ((j + 1) % l) * n + i,
        )
        for j in range(l - 1 + closed)
        for i in range(n)
    ]
    if not closed:
        faces.extend([tuple(reversed(range(n))), tuple(range((l - 1) * n, l * n))])
    return mesh(
        name,
        [point for ring in rings for point in ring],
        faces,
        mat,
        parent,
        bevel,
        smooth,
    )


def lathe(name, ctr, axis, profile, mat, parent=steer, n=32, closed=False):
    z = V(axis).normalized()
    x = z.orthogonal().normalized()
    y = z.cross(x)
    return loft(
        name,
        [
            [
                V(ctr) + z * h + r * (x * cos(t * tau / n) + y * sin(t * tau / n))
                for t in range(n)
            ]
            for h, r in profile
        ],
        mat,
        parent,
        smooth=n > 8,
        closed=closed,
    )


def bolt(pos, axis, r, parent=steer):
    lathe(
        "Socket head",
        pos,
        axis,
        [
            (-2, r * 0.92),
            (-1, r),
            (1, r),
            (1.6, 0.86 * r),
            (1.6, r * 0.57),
            (1, 0.5 * r),
        ],
        silver,
        parent,
        16,
    )
    lathe("Hex drive", pos, axis, [(0.99, 0.53 * r), (1.29, 0.53 * r)], ink, parent, 6)


def slab(name, outline, low, high, mat, bevel=1, parent=steer):
    return loft(
        name, [[(x, y, z) for x, y in outline] for z in [low, high]], mat, parent, bevel
    )


def cord(name, points, r, mat=soft, parent=steer):
    # Catmull-Rom centreline and parallel transported tube sections
    p = [V(v) for v in points]
    p = [p[0]] + p + [p[-1]]
    track = []
    for a, c, d, e in zip(p, p[1:], p[2:], p[3:]):
        for j in range(6):
            t = j / 6
            track.append(
                c
                + 0.5
                * t
                * (
                    (d - a)
                    + t * ((2 * a - 5 * c + 4 * d - e) + t * (e - a + 3 * (c - d)))
                )
            )
    track.append(p[-2])
    rings = []
    u = (track[1] - track[0]).orthogonal()
    for i, pt in enumerate(track):
        z = (track[min(i + 1, len(track) - 1)] - track[max(i - 1, 0)]).normalized()
        u = (u - z * u.dot(z)).normalized()
        v = z.cross(u)
        rings.append(
            [
                pt + r * (u * cos(j * tau / 10) + v * sin(j * tau / 10))
                for j in range(10)
            ]
        )
    return loft(name, rings, mat, parent, smooth=True)


def stamp(text, center, normal, right, h, mat, parent):
    d = b.data.curves.new(text, "FONT")
    d.body = text
    d.size = h / 1000
    d.align_x = "CENTER"
    d.align_y = "CENTER"
    d.extrude = 0.00023
    d.bevel_depth = 0.00008
    d.bevel_resolution = 0
    d.resolution_u = 3
    d.materials.append(mat)
    o = b.data.objects.new("Cast " + text, d)
    assembly.objects.link(o)
    o.parent = get(parent)
    o.matrix_parent_inverse = o.parent.matrix_world.inverted()
    z = V(normal).normalized()
    x = V(right).normalized()
    o.rotation_euler = Matrix((x, z.cross(x), z)).transposed().to_euler()
    o.location = V(center) * 0.001


# Inset glass with a separate UV surface shared with the Godot LCD controller.
get("Raised display bezel").data.materials[0] = gun
glass = finish("ZT125 LCD 640x400", (0.13, 0.16, 0.17), 0, 0.26)
n = glass.node_tree.nodes.new("ShaderNodeTexImage")
n.image = b.data.images.load(str(Path("output/moto01/lcd.png").resolve()))
n.image.pack()
p = shader(glass)
for k in ["Base Color", "Emission Color"]:
    glass.node_tree.links.new(n.outputs[0], p.inputs[k])
p.inputs["Emission Strength"].default_value = 0.32
p.inputs["Specular IOR Level"].default_value = 0.16
right = V((-1, 0, 0))
up = V((0, -0.573576, 0.819152))
normal = right.cross(up)
ctr = V((0, -1080, 1056)) + up * 1.1 + normal * 0.38
uv = []
verts = []
for i in range(4):
    for j in range(7):
        a = (i + j / 6) * pi / 2
        x = (59 if i in (0, 3) else -59) + 4 * cos(a)
        y = (33 if i < 2 else -33) + 4 * sin(a)
        verts.append(ctr + right * x + up * y)
        uv.append((0.5 + x / 126, 0.5 + y / 74))
lcd = mesh("LCD glass", verts, [tuple(range(len(verts)))], glass, "BR_INSTRUMENTS")
layer = lcd.data.uv_layers.new()
for l in lcd.data.loops:
    layer.data[l.index].uv = uv[l.vertex_index]
for sign in [-1, 1]:
    lathe(
        "Meter set key",
        (sign * 29, -1063, 1021),
        (1, 0, 0),
        [(-8, 4), (-7, 5), (7, 5), (8, 4)],
        poly,
        "BR_INSTRUMENTS",
    )
# Clutch cover from the Valencia right profile. A dished centre with three radial webs.
case = finish("Graphite clutch casting", (0.061, 0.067, 0.077), 0.59, 0.37)
for name in [
    "Domed clutch cover",
    "Three screw inspection boss",
    "Asymmetric right crankcase",
]:
    get(name).data.materials[0] = case
c = V((-164, -682, 411))
axis = (-1, 0, 0)
lathe(
    "Embossed clutch centre",
    c,
    axis,
    [(-6, 35), (-2, 36), (1, 34), (1.4, 32), (0.6, 30), (0.55, 2)],
    gun,
    motor,
    64,
)
for angle in (pi / 2, pi * 7 / 6, pi * 11 / 6):
    u = V((0, cos(angle), sin(angle)))
    v = V((0, -sin(angle), cos(angle)))
    loft(
        "Clutch stiffener",
        [
            [
                c + u * r + v * w + V((x + a, 0, 0))
                for w, a in [(-w, 3), (-w, 0), (w, 0), (w, 3)]
            ]
            for r, w, x in [(32, 3, -1), (41, 4, 0), (52, 2, 8), (60, 1, 13)]
        ],
        case,
        motor,
        0.75,
    )
stamp("ZONTES", (-165, -682, 411), axis, (0, -1, 0), 12, alloy, motor)
cord(
    "Clutch outer cable",
    [(-157, -617, 429), (-154, -647, 507), (-122, -716, 563), (-113, -796, 594)],
    4,
    soft,
    motor,
)
lathe(
    "Clutch actuator",
    (-146, -618, 434),
    axis,
    [(-14, 10), (10, 10), (13, 8)],
    case,
    motor,
)
bolt((-159, -618, 434), axis, 5, motor)
# Reservoir, round fluid sight and cap
cap = [
    (-247, -944),
    (-240, -954),
    (-213, -956),
    (-194, -946),
    (-192, -934),
    (-200, -915),
    (-219, -907),
    (-242, -913),
]
slab("Reservoir seal", cap, 1069, 1073, ink)
slab("Reservoir lid", cap, 1073, 1078, alloy, 2)
for x, y in [(-241, -939), (-205, -921)]:
    bolt((x, y, 1078), (0, 0, 1), 3)
stamp("DOT 4", (-221, -933, 1078), (0, 0, 1), (-1, 0, 0), 6, silver, steer)
lathe(
    "Brake fluid sight rim",
    (-220, -912, 1054),
    (0, 1, 0),
    [(-6, 10), (1, 10), (3, 9), (3, 7), (1, 6)],
    alloy,
)
lathe("Sight glass", (-220, -911, 1054), (0, 1, 0), [(0, 7), (2, 6)], gun)
cord(
    "Front hose service loop",
    [
        (-205, -949, 1050),
        (-184, -982, 1033),
        (-158, -1011, 1003),
        (-189, -1046, 971),
        (-215, -1062, 960),
    ],
    4,
)
cord(
    "Clutch Bowden loop",
    [
        (253, -925, 1028),
        (213, -946, 1023),
        (147, -1013, 1032),
        (89, -1048, 1016),
        (68, -1055, 948),
    ],
    3.5,
)
slab(
    "Cast handlebar bridge",
    [(-61, -995), (61, -995), (61, -972), (30, -976), (-30, -976), (-61, -972)],
    993,
    1008,
    alloy,
    2,
)
stamp("ZONTES", (0, -984, 1008), (0, 0, 1), (-1, 0, 0), 11, silver, steer)
for sign, side in [(1, "L"), (-1, "R")]:
    outline = [
        (sign * x, y)
        for x, y in [
            (45, -1005),
            (50, -1013),
            (69, -1011),
            (78, -991),
            (75, -963),
            (67, -956),
            (49, -959),
            (44, -974),
        ]
    ]
    slab("Riser split cap " + side, outline, 997, 1012, alloy, 3)
    for y in [-1001, -969]:
        bolt((sign * 61, y, 1012), (0, 0, 1), 6)
    # Replace the axial stack of ribs by a continuous zigzag moulded sweep.
    parent = "Clutch grip L" if sign == 1 else "Twist grip R"
    b.data.objects.remove(get("Grip rubber " + side), do_unlink=True)
    rings = []
    for x, r, sweep in [
        (297, 16, 0),
        (299, 21, 0),
        (302, 21, 0),
        (305, 17, 0),
        (309, 16, 0),
        (316, 16, 1),
        (317, 14.7, 1),
        (319, 14.7, 1),
        (320, 16, 1),
        (349, 16, -1),
        (350, 14.7, -1),
        (352, 14.7, -1),
        (353, 16, -1),
        (387, 16, 1),
        (388, 14.7, 1),
        (390, 14.7, 1),
        (391, 16, 1),
        (401, 16, 0),
        (404, 17, 0),
        (407, 16, 0),
    ]:
        row = []
        for i in range(48):
            a = tau * i / 48
            xx = x + 6 * sweep * (2 / pi) * math.asin(sin(3 * a))
            rr = r - (0.7 if i % 16 in [0, 1] and sweep else 0)
            row.append(
                (
                    sign * xx,
                    -883.5 + (xx - 298) * 0.055 + rr * cos(a),
                    1037 + rr * sin(a),
                )
            )
        rings.append(row)
    loft("Chevron grip " + side, rings, soft, parent, smooth=True)
    # Align twist axis with the swept grip, preserving rest transforms.
    b.context.view_layer.update()
    pivot = get(parent)
    children = {o: o.matrix_world.copy() for o in pivot.children}
    pivot.matrix_world = (
        Matrix.Translation(V((sign * 0.296, -0.88361, 1.037)))
        @ Matrix.Rotation(sign * 0.055, 4, "Z")
        @ pivot.matrix_world.to_3x3().to_4x4()
    )
    for o, mw in children.items():
        o.matrix_world = mw
    pod = get("Switchgear housing " + side)
    pod.data.materials[0] = poly
    lathe(
        "Switch housing split " + side,
        (sign * 281, -890, 1037),
        (sign, 0, 0),
        [(-3, 30), (-2, 31), (0, 31), (1, 29)],
        gun,
    )
    for j, (z, col) in enumerate(
        [
            (1055, ivory if sign < 0 else gun),
            (1038, red if sign < 0 else alloy),
            (1020, alloy if sign < 0 else poly),
        ]
    ):
        x = sign * (272 if j != 2 else 285)
        outline = [
            (x + u, -866 + v)
            for u, v in [(-10, -13), (10, -13), (10, 5), (6, 9), (-9, 8)]
        ]
        slab("Switch rocker " + side + str(j), outline, z - 6, z + 6, col, 2)
        stamp(
            (["O", "I", "S"] if sign < 0 else ["HI", "<>", "H"])[j],
            (x, -857.5, z),
            (0, 1, 0),
            (-1, 0, 0),
            6,
            gun if col == ivory else ivory,
            steer,
        )
    cord(
        "Switch braid " + side,
        [
            (sign * 269, -908, 1029),
            (sign * 219, -919, 1023),
            (sign * 148, -939, 1010),
            (sign * 99, -974, 987),
            (sign * 78, -1031, 928),
        ],
        3,
    )
# Keep the measured shoulders and carcass. Sculpt alternating diagonal rain channels
# along a warped polar grid. Taper both groove depth and width into the shoulders.
for front in (True, False):
    o = get(("Front" if front else "Rear") + " directional tyre")
    old = o.data
    rows = [v.co * 1000 for v in old.vertices[:39]]
    assert rows[-1].x > 0 and abs(rows[19].x) < 0.1
    half = 55 if front else 65

    rings = []
    dark = []
    raw = list(old.vertices)
    radii = [
        max(math.hypot(w.co.y, w.co.z) * 1000 for w in raw[i::39]) for i in range(39)
    ]
    count = 20 if front else 18
    sections = [
        (-0.25, 0),
        (-0.13, 0),
        (-0.048, 0),
        (-0.028, 0.24),
        (-0.014, 1),
        (0.014, 1),
        (0.028, 0.24),
        (0.048, 0),
        (0.13, 0),
        (0.25, 0),
        (0.36, 0),
        (0.453, 0),
        (0.473, 0.24),
        (0.486, 1),
        (0.514, 1),
        (0.527, 0.24),
        (0.547, 0),
        (0.64, 0),
    ]
    for k in range(count):
        for j, (f, depth) in enumerate(sections):
            row = []
            for i, v in enumerate(rows):
                x = v.x
                u = x / half
                radius = radii[i]
                a = (
                    (k + f + (1 if front else -1) * (0.61 * abs(u) ** 1.5 + 0.18 * u))
                    * tau
                    / count
                )
                a0 = (k + f) * tau / count
                if i <= 2 or i >= 36:
                    a = a0 + (a - a0) * min(i, 38 - i) / 3
                side = 1 if j < 9 else -1
                fade = min(
                    1, max(0, (side * u + 0.06) * 7), max(0, (0.98 - abs(u)) * 7)
                )
                radius -= 4.2 * fade * depth
                row.append((x, -radius * cos(a), radius * sin(a)))
                if depth and fade > 0.4:
                    dark.append(len(rings) * 39 + i)
            rings.append(row)
    ma, mb = old.materials
    new = loft("Tread tool", rings, ma, "BR_CHASSIS", smooth=True, closed=True)
    new.data.materials.append(mb)
    dark = set(dark)
    for p in new.data.polygons:
        if sum(v in dark for v in p.vertices) >= 2:
            p.material_index = 1
    uv = new.data.uv_layers.new()
    for p in new.data.polygons:
        start = p.index // 39
        for l in p.loop_indices:
            j, i = divmod(new.data.loops[l].vertex_index, 39)
            if j < start:
                j = len(rings)
            uv.data[l].uv = (i / 38, j * 12 / len(rings))
    o.data = new.data
    o.data.name = o.name + " • rain channels"
    b.data.objects.remove(new, do_unlink=True)
# Forged levers taper past the dog-leg. The socket and pivot stay independent.
for sign, side in [(1, "L"), (-1, "R")]:
    parent = "Clutch lever L" if sign == 1 else "Front brake lever R"
    b.data.objects.remove(get("Forged hand lever " + side), do_unlink=True)
    sections = [
        (251, -924, 1029, 7, 5),
        (260, -926, 1029, 10, 6),
        (275, -931, 1030, 8, 6),
        (286, -942, 1029, 6, 6),
        (303, -950, 1027, 5, 5),
        (324, -952, 1025, 4, 5),
        (363, -951, 1020, 4, 5),
        (378, -948, 1018, 5, 5),
        (384, -948, 1017, 7, 6),
        (391, -948, 1017, 5, 5),
        (393, -948, 1017, 2, 2),
    ]
    loft(
        "Forged hand lever " + side,
        [
            [
                (sign * x, y + w * u, z + h * v)
                for u, v in [
                    (-0.72, 1),
                    (0.72, 1),
                    (1, 0.58),
                    (1, -0.58),
                    (0.72, -1),
                    (-0.72, -1),
                    (-1, -0.58),
                    (-1, 0.58),
                ]
            ]
            for x, y, z, w, h in sections
        ],
        gun,
        parent,
        0.85,
    )
    lathe(
        "Reach wheel " + side,
        (sign * 268, -931, 1030),
        (0, 0, 1),
        [(2, 8), (3, 9), (7, 9), (8, 7)],
        alloy,
        parent,
        16,
    )
    bolt((sign * 268, -931, 1038), (0, 0, 1), 3, parent)
    # Prism dividers lie on the evaluated signal cover.
    lens = get("Front signal prismatic lens " + side)
    for x in [142, 156, 170, 184]:
        pts = []
        for z in range(892, 921):
            inv = lens.matrix_world.inverted()
            ok, pos, no, idx = lens.ray_cast(
                inv @ (V((sign * x, -1200, z)) * 0.001), inv.to_3x3() @ V((0, 1, 0))
            )
            if ok:
                pts.append(lens.matrix_world @ pos * 1000)
        if len(pts) > 4:
            cord(
                "Prism divider",
                pts[::4] + [pts[-1]] if len(pts) % 4 != 1 else pts[::4],
                0.85,
                poly,
                "BR_LIGHTS",
            )
get("Projecting scalloped headlamp visor").data.materials[0] = finish(
    "Satin grey mask", (0.095, 0.1, 0.112), 0.67, 0.33
)
for label in ["Upper", "Lower"]:
    get(label + " inset graphite lens bezel").data.materials[0] = gun
for name in ["Clear moulded projector cover", "Clear smoked tail lens"]:
    p = shader(b.data.materials[name])
    p.inputs["Base Color"].default_value = (0.24, 0.27, 0.32, 1)
    p.inputs["Transmission Weight"].default_value = 0.79
    p.inputs["Roughness"].default_value = 0.15
    for side in (-1, 1):
        for r in (radii[3] - 1.5, radii[3] + 1):
            lathe(
                "Sidewall mould line",
                o.matrix_world.translation * 1000,
                (side, 0, 0),
                [
                    (half - 1, r - 1),
                    (half + 0.45, r - 0.4),
                    (half + 0.45, r + 0.4),
                    (half - 1, r + 1),
                ],
                soft,
                o.parent.name,
                128,
                True,
            )
# Two piston calliper casting with proud outer bridge and machined pins
fork = "BR_FORK_LOWER"
outline = [
    (-1264, 390),
    (-1252, 398),
    (-1230, 395),
    (-1207, 351),
    (-1207, 335),
    (-1228, 325),
    (-1243, 329),
    (-1268, 372),
]
loft(
    "Front caliper outer casting",
    [[(x, y, z) for y, z in outline] for x in (-81, -94)],
    case,
    fork,
    3,
)
for y, z in [(-1255, 383), (-1225, 338)]:
    bolt((-95, y, z), axis, 4, fork)
stamp("ZONTES", (-94.1, -1237, 362), axis, (0, -0.46, 0.888), 8, ivory, fork)
for side in ("L", "R"):
    housing = get("Angular mirror housing " + side)
    for f in housing.data.polygons:
        f.use_smooth = True
    m = housing.modifiers.new("Moulded transitions", "BEVEL")
    m.width = 0.0018
    m.segments = 3
    m.limit_method = "ANGLE"
    m.angle_limit = 0.6
    housing.modifiers.new("Facet planes", "WEIGHTED_NORMAL")
for a in b.context.screen.areas:
    if a.type == "VIEW_3D":
        v = a.spaces.active
        v.overlay.show_overlays = False
        v.shading.type = "SOLID"
        v.shading.color_type = "TEXTURE"
        v.region_3d.view_location = (0, -0.67, 0.62)
        v.region_3d.view_rotation = V((3.44, 3.05, -0.96)).to_track_quat("-Z", "Y")
        v.region_3d.view_distance = 3.4
        v.region_3d.view_perspective = "PERSP"
s.render.engine = "CYCLES"
s.cycles.samples = 24
s.camera.location = (-3.44, -3.72, 1.58)
s.camera.rotation_euler = V((3.44, 3.05, -0.96)).to_track_quat("-Z", "Y").to_euler()
s.camera.data.type = "ORTHO"
s.camera.data.ortho_scale = 2.38
s.render.resolution_x = 1600
s.render.resolution_y = 1000
s.render.resolution_percentage = 100
s.unit_settings.system = "METRIC"
b.data.orphans_purge(do_recursive=True)
b.context.preferences.filepaths.save_version = 0
b.ops.wm.save_as_mainfile(
    filepath=str(Path("assets/moto01/ZT125-U.blend").resolve()), compress=True
)

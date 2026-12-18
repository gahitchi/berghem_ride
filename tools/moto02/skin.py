# SPDX-License-Identifier: GPL-3.0-only
"""Cycle 02 control nets in mm, +lateral left, +station toward front, +height up."""

import json
from math import cos, sin, tau
from pathlib import Path

import bmesh
import bpy as b
from mathutils import Vector as V

tmp = Path("output/moto02").resolve()
s = b.context.scene
s.name = "Cycle 02 | ZT125-U"
assembly = b.data.collections["Motorcycle assembly"]
get = s.objects.__getitem__
materials = b.data.materials
body = "Tank and body panels"
lamp = "BR_LIGHTS"
case = "Engine and transmission"
tail = "Tail lamps and registration carrier"
extent = json.loads((tmp / "extent.json").read_text())


def paint(name, colour, metal, rough, coat=0):
    m = materials.get(name) or materials.new(name)
    if not m.node_tree:
        m.use_nodes = True
    p = m.node_tree.nodes.get("Principled BSDF")
    m.diffuse_color = p.inputs[0].default_value = (*colour, 1)
    for k, v in [
        ("Metallic", metal),
        ("Roughness", rough),
        ("Coat Weight", coat),
        ("Coat Roughness", 0.21),
    ]:
        p.inputs[k].default_value = v
    return m


def decor(side, key):
    m = paint("Enamel " + side + " " + key, (0.019, 0.048, 0.118), 0.42, 0.335, 0.24)
    tree = m.node_tree
    t = tree.nodes.new("ShaderNodeTexImage")
    t.image = b.data.images.load(str(tmp / (side + "-" + key + ".png")))
    t.image.pack()
    t.extension = "EXTEND"
    t.location = (-470, 200)
    tree.links.new(t.outputs[0], tree.nodes["Principled BSDF"].inputs[0])
    return m


blue = paint("Scan 02 · Satin petrol blue", (0.0194, 0.048, 0.117), 0.42, 0.335, 0.24)
black = paint("Injection moulded PA6", (0.009, 0.011, 0.014), 0.02, 0.37)
piano = paint("Polished black bezel", (0.005, 0.007, 0.012), 0.32, 0.19, 0.38)
trim = paint("Silk graphite", (0.034, 0.04, 0.05), 0.39, 0.31, 0.16)
satin = paint("Satin grey mask", (0.172, 0.185, 0.21), 0.73, 0.315, 0.23)
alu = paint("Cut aluminium", (0.52, 0.56, 0.58), 0.91, 0.225)
brass = paint("Graphite clutch casting", (0.213, 0.215, 0.206), 0.8, 0.32)
paint("Graphite casting", (0.081, 0.088, 0.096), 0.72, 0.38)
paint("Brushed graphite outlet sleeve", (0.127, 0.14, 0.154), 0.87, 0.32)
paint("Black powder coat", (0.012, 0.015, 0.019), 0.31, 0.345)
paint("Anthracite moulded polymer", (0.016, 0.018, 0.024), 0.055, 0.415)
paint("Light graphite moulded polymer", (0.062, 0.069, 0.083), 0.33, 0.34)
vinyl = paint("Charcoal saddle", (0.016, 0.018, 0.022), 0, 0.51)
vinyl.node_tree.nodes["Principled BSDF"].inputs["Sheen Weight"].default_value = 0.079
for n in vinyl.node_tree.nodes:
    if n.type == "NORMAL_MAP":
        n.inputs["Strength"].default_value = 0.24
cord = paint("Welt", (0.01, 0.012, 0.014), 0, 0.42)
stitch = paint("Bonded nylon thread", (0.092, 0.099, 0.108), 0.08, 0.54)


def remove(*names):
    for o in list(assembly.all_objects):
        if o.name.startswith(names):
            assert o.type != "EMPTY", o.name
            b.data.objects.remove(o, do_unlink=True)


def at(p):
    x, y, z = p
    return V((x, -y, z)) * 0.001


def net(
    name,
    rows,
    mat,
    parent=body,
    *,
    loop=False,
    caps=False,
    periodic=False,
    sub=2,
    thick=0,
    edge=0,
    out=None,
    uv=None,
):
    """Structured quad strips. Inward returns come after subdivision to keep reflections clean."""
    w = len(rows[0])
    h = len(rows)
    assert all(len(q) == w for q in rows)
    verts = [p for row in rows for p in row]

    def ix(j, i):
        return (j % h) * w + i % w

    faces = [
        (ix(j, i), ix(j, i + 1), ix(j + 1, i + 1), ix(j + 1, i))
        for j in range(h - 1 + periodic)
        for i in range(w - 1 + loop)
    ]
    if caps:
        faces.extend([tuple(reversed(range(w))), tuple(range((h - 1) * w, h * w))])
    data = b.data.meshes.new(name)
    data.from_pydata([at(p) for p in verts], [], faces)
    data.materials.append(mat)
    bm = bmesh.new()
    bm.from_mesh(data)
    if caps or periodic:
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    elif out and sum((f.normal.dot(V(out)) * f.calc_area()) for f in bm.faces) < 0:
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
    bm.to_mesh(data)
    bm.free()
    for f in data.polygons:
        f.use_smooth = True
    if uv:
        layer = data.uv_layers.new(name="UVMap")
        for f in data.polygons:
            for i in f.loop_indices:
                idx = data.loops[i].vertex_index
                x, y, z = verts[idx]
                if uv in extent:
                    a, c, d, e = extent[uv]
                    val = ((y - a) / (d - a), (z - c) / (e - c))
                else:
                    val = uv(idx // w, idx % w, x, y, z)
                    if (
                        loop
                        and idx % w == 0
                        and any(v % w == w - 1 for v in f.vertices)
                    ):
                        val = (1.0, val[1])
                layer.data[i].uv = val
    o = b.data.objects.new(name, data)
    assembly.objects.link(o)
    o.parent = get(parent)
    o.matrix_parent_inverse = o.parent.matrix_world.inverted()
    if sub:
        o["loft"] = True
        m = o.modifiers.new("Limit surface", "SUBSURF")
        m.levels = m.render_levels = sub
        m.uv_smooth = "SMOOTH_ALL"
        m.boundary_smooth = "PRESERVE_CORNERS"
    if thick:
        m = o.modifiers.new("Panel return", "SOLIDIFY")
        m.thickness = thick * 0.001
        m.use_quality_normals = True
    if edge:
        m = o.modifiers.new("Edge break", "BEVEL")
        m.width = edge * 0.001
        m.segments = 3
        m.angle_limit = 0.62
        m.harden_normals = True
        m.use_clamp_overlap = False
        if not sub:
            o.modifiers.new("Machined lands", "WEIGHTED_NORMAL")
    return o


def lathe(name, ctr, axis, profile, mat, parent=body, n=48, closed=False):
    a = V(axis).normalized()
    u = a.orthogonal().normalized()
    v = a.cross(u)
    rings = [
        [
            V(ctr) + a * h + r * (u * cos(t * tau / n) + v * sin(t * tau / n))
            for t in range(n)
        ]
        for h, r in profile
    ]
    o = net(
        name, rings, mat, parent, sub=0, loop=True, caps=not closed, periodic=closed
    )
    if not closed:
        for f in list(o.data.polygons)[-2:]:
            f.use_smooth = False
    return o


def both(half):
    return [(-x, y, z) for x, y, z in half[:0:-1]] + half


def interp(a, b, t):
    return V(a).lerp(V(b), t)


def rim(rows):
    return [
        rows[0],
        [interp(p, q, 0.09) for p, q in zip(*rows[:2])],
        *rows[1:-1],
        [interp(p, q, 0.91) for p, q in zip(*rows[-2:])],
        rows[-1],
    ]


remove(
    "Painted knee",
    "Black shoulder trim",
    "Tank shoulder forward",
    "Tank dorsal",
    "Dorsal keyless",
    "Six notch",
    "Scan 04 tank",
    "Scan 04 rider",
    "Scan 04 pillion",
    "Tank shroud underside",
    "Tail painted",
    "Tail rear valance",
    "Tail lower moulded",
    "Belly pan side",
    "Lower radiator blade",
    "Belly front moulding",
    "Cowl forward bevel",
    "Passenger strap",
    "Passenger seat pan",
    "Rider saddle foam",
    "Raised passenger cushion",
    "Number plate holder",
    "Side cover rubber",
)
# Station, dorsal half width, crown, split height, shoulder width & height,
# fold width & height, sill width & height. Forward stations turn down around radiator.
sections = [
    (550, 35, 802, 790, 76, 772, 96, 711, 87, 703),
    (576, 48, 855, 840, 93, 803, 108, 717, 99, 709),
    (626, 56, 917, 901, 112, 855, 122, 736, 113, 728),
    (693, 62, 972, 951, 141, 918, 143, 765, 134, 757),
    (728, 65, 981, 964, 154, 932, 152, 780, 143, 772),
    (754, 66, 982, 965, 164, 929, 163, 790, 154, 781),
    (767, 66, 981, 964, 170, 925, 171, 791, 160, 779),
    (781, 65, 980, 962, 177, 919, 181, 786, 159, 754),
    (819, 62, 970, 952, 198, 898, 203, 768, 165, 694),
    (868, 58, 953, 935, 214, 872, 221, 746, 177, 670),
    (927, 54, 929, 911, 218, 837, 229, 718, 183, 647),
    (985, 63, 889, 873, 209, 795, 225, 690, 179, 628),
    (1049, 115, 825, 809, 189, 747, 209, 663, 166, 614),
    (1100, 144, 740, 733, 174, 702, 185, 644, 154, 621),
    (1146, 151, 647, 642, 155, 638, 158, 631, 149, 628),
]
for side, k in [("left", 1), ("right", -1)]:
    tag = side[0].upper()
    rows = []
    for y, a, c, bx, w, h, f, g, l, z in sections:
        # clustered loops soften the angular character line on either side of the knee
        j = (f, g)
        t = (w, h)
        q = (a, bx)
        p = (l, z)

        def mix(a, b, u, dx=0, dz=0):
            return ((1 - u) * a[0] + u * b[0] + dx, (1 - u) * a[1] + u * b[1] + dz)

        size = min(1, (bx - g) / 80)
        pairs = [
            (l - 16, z + 3),
            (l - 3, z),
            (l, z),
            mix(p, j, 0.16),
            mix(p, j, 0.89),
            j,
            mix(j, t, 0.038),
            mix(j, t, 0.49, 5 * size),
            mix(j, t, 0.91, 2 * size),
            t,
            mix(t, q, 0.073, 0, 4 * size),
            mix(t, q, 0.53, 0, 9 * size),
            mix(t, q, 0.97),
            q,
            (a - 3, bx - 6),
            (a - 12, bx - 14),
        ]
        rows.append([(k * x, y, z) for x, z in pairs])
    net(
        "Painted knee and tank cover " + side,
        rim(rows),
        decor(tag, "tank"),
        out=(k, 0, 0),
        thick=2,
        sub=3,
        uv="tank",
    )
    # Matte dividing ledge below sill
    ledges = []
    for y, a, c, bx, w, h, f, g, l, z in sections[7:-1]:
        ledges.append(
            [
                (k * x, y, r)
                for x, r in [
                    (l - 3, z - 2),
                    (l - 2, z - 4),
                    (l - 6, z - 8),
                    (l - 25, z - 6),
                    (l - 36, z + 29),
                ]
            ]
        )
    net("Shroud return " + side, rim(ledges), black, out=(k, 0, -1), thick=2)
rows = []
for y, a, c, h, *_ in sections[:12]:
    rows.append(
        both(
            [
                (0, y, c),
                (a * 0.56, y, c),
                (a * 0.88, y, h + 10),
                (a - 2, y, h + 3),
                (a - 3, y, h + 1),
                (a - 6, y, h - 12),
            ]
        )
    )
net("Tank dorsal pressing dark top", rim(rows), trim, out=(0, 0, 1), thick=2.2, sub=3)
# Fit the shoulder trim to the actual evaluated skin, with a raised centre and a rolled edge.
b.context.view_layer.update()
for side, k in [("left", 1), ("right", -1)]:
    shell = get("Painted knee and tank cover " + side).evaluated_get(
        b.context.evaluated_depsgraph_get()
    )
    for name, mat, knots, lift in [
        (
            "Shoulder knee insert",
            black,
            [
                (807, 846, 851),
                (818, 812, 852),
                (857, 761, 849),
                (900, 744, 837),
                (954, 720, 790),
                (974, 716, 768),
                (1008, 731, 735),
            ],
            11,
        ),
        (
            "Shoulder vermilion reveal",
            paint("Recessed orange enamel", (0.85, 0.031, 0.003), 0.26, 0.265, 0.42),
            [
                (808, 911, 914),
                (849, 895, 905),
                (892, 871, 891),
                (913, 847, 873),
                (916, 845, 857),
            ],
            3,
        ),
    ]:
        rows = []
        for y, z0, z1 in knots:
            row = []
            for u, dx in [
                (0, 0),
                (0.055, 0.25),
                (0.25, 0.68),
                (0.78, 1),
                (0.95, 0.3),
                (1, 0),
            ]:
                z = z0 + u * (z1 - z0)
                hit, p, no, _ = shell.ray_cast(at((k * 330, y, z)), V((-k, 0, 0)))
                assert hit, (name, y, z)
                row.append((k * (abs(p.x) * 1000 + 2.6 + lift * dx), y, z))
            rows.append(row)
        net(name + " " + side, rim(rows), mat, out=(k, 0, 0), thick=3.25, edge=0.52)
# Concentric flush keyless cap, inset seals and turned perimeter.
for name, mat, profile in [
    (
        "Filler mount",
        black,
        [(-16, 37), (-12, 50), (-6, 54), (-3, 54), (-2, 52), (-2, 38)],
    ),
    (
        "Turned cap rim",
        trim,
        [(-3, 50), (-2, 51), (-1, 51), (0, 49), (0, 46), (-1, 45), (-3, 45)],
    ),
    (
        "Filler lid",
        black,
        [(-5, 44), (-1, 44), (0, 43), (0.5, 40), (0.5, 31), (0, 30), (0, 2)],
    ),
]:
    lathe(
        name,
        (0, 763, 984),
        (0, 0, 1),
        profile,
        mat,
        n=80,
        closed=name == "Turned cap rim",
    )
# Closeouts behind split lines. Flanges tuck underneath the coloured panels.
for k, side in [(1, "left"), (-1, "right")]:
    rows = []
    for y, a, c, bx, w, h, f, g, l, z in sections:
        if y > 985:
            break
        rows.append(
            [
                (k * x, y, t)
                for x, t in [
                    (0, c - 9),
                    (a, c - 22),
                    (w - 14, h - 16),
                    (f - 11, g - 14),
                    (max(l - 9, 137 if y < 780 else 90), z - 14),
                    (102, z - 25),
                    (0, z - 26),
                ]
            ]
        )
    net("Tank inner liner " + side, rim(rows), black, thick=2, out=(k, 0, 0))
    net(
        "Shoulder inner lip " + side,
        rim(
            [
                [
                    (k * x, y, r)
                    for x, r in [
                        (a, bx - 2),
                        (a - 5, bx - 6),
                        (a - 17, bx - 27),
                        (a - 23, bx - 38),
                    ]
                ]
                for y, a, c, bx, *_ in sections[11:-1]
            ]
        ),
        black,
        thick=2,
        out=(-k, 0, 0),
    )
    net(
        "Seat tray edge " + side,
        rim(
            [
                [
                    (k * x, y, r)
                    for x, r in [
                        (98, z + 50),
                        (140, z + 26),
                        (143, z),
                        (133, z - 20),
                        (75, z - 32),
                    ]
                ]
                for y, z in [
                    (344, 735),
                    (417, 718),
                    (527, 696),
                    (551, 690),
                    (571, 692),
                    (650, 726),
                    (760, 770),
                ]
            ]
        ),
        black,
        thick=2,
        out=(k, 0, 0),
    )
    # Panel and valance use the same break points. Restrict changes of curvature to the return.
    rows = []
    liners = []
    for y, w, z, l, h in [
        (-24, 54, 948, 45, 931),
        (12, 70, 945, 55, 903),
        (90, 102, 930, 72, 843),
        (154, 130, 916, 92, 798),
        (196, 142, 898, 104, 761),
        (222, 149, 872, 109, 731),
        (280, 153, 799, 115, 673),
        (370, 144, 678, 118, 595),
        (417, 135, 613, 119, 570),
        (430, 126, 588, 117, 570),
    ]:
        dz = z - h
        rows.append(
            [
                (k * x, y, t)
                for x, t in [
                    (w - 23, z - 4),
                    (w - 9, z),
                    (w - 5, z),
                    (w, z - 0.11 * dz),
                    (w + 1, z - 0.17 * dz),
                    (l + 8, h + 0.18 * dz),
                    (l + 2, h + 0.03 * dz),
                    (l, h),
                    (l - 11, h + 2),
                ]
            ]
        )
        liners.append(
            [
                (k * x, y, t)
                for x, t in [
                    (w - 23, z - 3),
                    (w - 15, z - 16),
                    (l - 3, h + 8),
                    (l - 6, h - 4),
                    (l - 12, h - 9),
                    (l * 0.71, h - 19),
                    (0, h - 19),
                ]
            ]
        )
    net(
        "Tail painted side panel " + side,
        rim(rows),
        decor(side[0].upper(), "tail"),
        thick=2.3,
        out=(k, 0, 0),
        uv="tail",
    )
    net("Tail rear valance " + side, rim(liners), black, tail, thick=2, out=(k, 0, 0))
    # Separate lower spoiler and radiator blade. Rows run diagonally around the duct.
    rows = []
    for y, l, h, z, w in [
        (564, 113, 274, 264, 123),
        (608, 125, 287, 250, 140),
        (662, 133, 306, 243, 153),
        (770, 139, 325, 227, 165),
        (847, 134, 330, 215, 166),
        (879, 129, 315, 212, 159),
        (931, 121, 283, 205, 149),
        (990, 113, 235, 199, 135),
        (1028, 108, 205, 197, 117),
    ]:
        rows.append(
            [
                (k * x, y, t)
                for x, t in [
                    (l - 16, z + 5),
                    (l, z),
                    (l + 5, z + 1),
                    (w - 3, h - 23 if h - z > 46 else h - (h - z) * 0.37),
                    (w, h - 5),
                    (w, h),
                    (w - 6, h + 3),
                    (w - 24, h + 6),
                ]
            ]
        )
    net(
        "Belly pan side " + side,
        rim(rows),
        decor(side[0].upper(), "belly"),
        thick=2,
        out=(k, 0, 0),
        uv="belly",
    )
    # Horizontal sections align the crease where the air intake narrows under the radiator.
    edge_rows = [
        [
            (152, 752, 561),
            (175, 802, 532),
            (185, 875, 511),
            (179, 982, 532),
            (172, 1021, 553),
            (163, 1042, 568),
            (157, 1044, 569),
            (143, 1045, 574),
            (128, 1043, 574),
        ],
        [
            (152, 760, 553),
            (176, 806, 522),
            (186, 875, 503),
            (181, 978, 525),
            (174, 1017, 544),
            (162, 1039, 559),
            (155, 1040, 561),
            (141, 1041, 565),
            (128, 1040, 565),
        ],
    ]
    for z, lo, x, hi, w in [
        (473, 827, 157, 1002, 161),
        (450, 847, 155, 986, 155),
        (433, 858, 151, 979, 152),
        (399, 875, 144, 980, 148),
        (344, 891, 141, 989, 144),
        (305, 907, 143, 1000, 139),
        (240, 974, 130, 1019, 127),
        (204, 1015, 118, 1031, 117),
        (199, 1024, 113, 1033, 115),
    ]:
        row = []
        for t, dx, dz in [
            (0, 0, 0),
            (0.08, 1, -1),
            (0.38, 2, -1),
            (0.68, 4, 0),
            (0.73, 4, 0),
            (0.95, -4, 0),
            (1, -7, 0),
            (1, -20, 2),
            (0.91, -32, 4),
        ]:
            row.append((x + (w - x) * t + dx, lo + (hi - lo) * t, z + dz))
        edge_rows.append(row)
    net(
        "Lower radiator blade " + side,
        rim([[(k * x, y, z) for x, y, z in row] for row in edge_rows]),
        blue,
        thick=2,
        out=(k, 0, 0),
        sub=3,
    )
# Upholstery transverse sections in station order. Return under the pan, keep a continuous crown.
rider = [
    (214, 80, 867, 843),
    (234, 106, 867, 811),
    (270, 137, 837, 772),
    (315, 158, 811, 739),
    (360, 164, 802, 722),
    (415, 164, 791, 707),
    (462, 161, 790, 699),
    (510, 151, 797, 692),
    (554, 139, 811, 697),
    (582, 119, 815, 727),
    (607, 98, 799, 764),
]
passenger = [
    (-51, 33, 958, 943),
    (-38, 64, 966, 940),
    (0, 80, 970, 934),
    (76, 100, 964, 920),
    (142, 113, 951, 901),
    (186, 117, 944, 883),
    (218, 116, 928, 865),
    (237, 98, 902, 856),
    (245, 71, 876, 852),
]


def profile(y, w, z, h):
    return both(
        [
            (w * u, y, h + t * (z - h))
            for u, t in [
                (0, 1.0),
                (0.38, 0.998),
                (0.72, 0.977),
                (0.89, 0.92),
                (0.974, 0.815),
                (1, 0.65),
                (1, 0.41),
                (0.972, 0.16),
                (0.925, 0.045),
                (0.80, 0),
                (0.53, 0),
            ]
        ]
    ) + [(0, y, h)]


def skin(name, stations, par):
    rows = [profile(*v) for v in stations]
    for i, dy in [(0, -5), (-1, 5)]:
        y, w, z, h = stations[i]
        rows.insert(
            0 if i == 0 else len(rows),
            profile(y + dy, w * 0.81, z - (z - h) * 0.27, h + 3),
        )
    return net(
        name,
        rows,
        vinyl,
        par,
        loop=True,
        caps=True,
        sub=3,
        uv=lambda j, i, x, y, z: (i / 22, (y + 66) / 470),
    )


skin("Rider saddle foam", rider, "Rider saddle")
skin("Raised passenger cushion", passenger, "Pillion saddle")


def piping(name, points, r, mat, par):
    curve = b.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = r * 0.001
    curve.bevel_resolution = 2
    curve.use_fill_caps = True
    line = curve.splines.new("POLY")
    line.points.add(len(points) - 1)
    for pt, xyz in zip(line.points, points):
        pt.co = (*at(xyz), 1)
    o = b.data.objects.new(name, curve)
    assembly.objects.link(o)
    o.parent = get(par)
    o.matrix_parent_inverse = o.parent.matrix_world.inverted()
    curve.materials.append(mat)


def cubic(q, t):
    a, b, c, d = map(V, q)
    return (
        (1 - t) ** 3 * a
        + (4 - 6 * t * t + 3 * t**3) * b
        + (1 + 3 * t + 3 * t * t - 3 * t**3) * c
        + t**3 * d
    ) / 6


def sample(rows, i, t):
    return [cubic(q, t) for q in zip(*rows[i - 1 : i + 3])]


for n, par in [
    ("Rider saddle foam", "Rider saddle"),
    ("Raised passenger cushion", "Pillion saddle"),
]:
    vtx = [(v.co.x * 1000, -v.co.y * 1000, v.co.z * 1000) for v in get(n).data.vertices]
    rows = [vtx[i : i + 22] for i in range(0, len(vtx), 22)]
    for k in [-1, 1]:
        pts = [
            cubic(sample(rows, i, j / 14)[9 + k * 3 : 13 + k * 3], 0)
            + V((0.3 * k, 0, 0.18))
            for i in range(1, len(rows) - 2)
            for j in range(14)
        ]
        piping("Cushion welt", pts, 1.04, cord, par)
    if par == "Pillion saddle":
        strip = [
            [(x * 1.024, y, z + 2.9) for x, y, z in sample(rows, 5, t)[2:19]]
            for t in [0.14, 0.18, 0.28, 0.8, 0.9, 0.94]
        ]
        net(
            "Passenger strap",
            strip,
            cord,
            par,
            sub=2,
            out=(0, 0, 1),
            thick=4,
            edge=0.68,
        )
net(
    "Passenger seat pan",
    rim(
        [
            both(
                [
                    (0, y, h - 12),
                    (w * 0.66, y, h - 10),
                    (w * 0.87, y, h - 6),
                    (w * 0.9, y, h + 6),
                ]
            )
            for y, w, z, h in passenger
        ]
    ),
    black,
    "Pillion saddle",
    thick=3,
    out=(0, 0, -1),
)
# Rolled, hollow centre rib and stepped rear plate support.
rows = []
for y, w, z, h in [
    (40, 40, 866, 837),
    (4, 40, 866, 830),
    (-117, 37, 858, 822),
    (-157, 39, 857, 812),
    (-195, 52, 856, 792),
    (-212, 56, 855, 790),
    (-256, 59, 847, 818),
    (-276, 53, 838, 829),
]:
    rows.append(
        both(
            [
                (0, y, z),
                (w * 0.65, y, z - 2),
                (w * 0.8, y, z - 3),
                (w, y, z - 10),
                (w, y, h + 4),
                (w * 0.87, y, h),
            ]
        )
        + [(0, y, h)]
    )
net("Number plate holder spar", rim(rows), black, tail, loop=True, caps=True)
net(
    "Plate backing",
    rim(
        [
            [
                (x, y + dy, z)
                for x, dy in [(-28, 0), (-26, 6), (26, 6), (28, 0), (28, -7), (-28, -7)]
            ]
            for y, z in [
                (-215, 819),
                (-229, 797),
                (-252, 758),
                (-313, 635),
                (-340, 601),
                (-344, 597),
            ]
        ]
    ),
    black,
    tail,
    loop=True,
    caps=True,
)
# Recessed mask built around the two existing projector axes.
remove(
    "Projecting scalloped",
    "Optical mask cheek",
    "Headlamp outer lower",
    "Side moulding cover",
    "Stepped centre optical",
    "Front flasher protective",
    "Rear indicator guard rib",
    "Mirror stem",
    "Mirror head ball",
    "Angular mirror",
    "Reflective mirror",
    "Upper convex projector",
    "Lower convex projector",
    "Upper dark optical",
    "Lower dark optical",
    "Upper stepped projector",
    "Lower stepped projector",
    "Upper reflector flute",
    "Lower reflector flute",
)
rows = []
for z, y, w, drop, depth in [
    (884, 1226, 33, 7, 0),
    (889, 1222, 45, 11, 0),
    (904, 1208, 53, 14, 1),
    (942, 1169, 64, 18, 3),
    (967, 1140, 69, 21, 5),
    (982, 1119, 61, 23, 8),
    (986, 1112, 56, 23, 8),
]:
    rows.append(
        both(
            [
                (w * u, y - drop * u * u - depth * q, z + dz + depth * q * 0.25)
                for u, q, dz in [
                    (0, 1, 0),
                    (0.21, 1, 0.4),
                    (0.25, 0.97, 0.65),
                    (0.30, 0.12, 1.1),
                    (0.34, 0, 1.35),
                    (0.68, 0, 2.4),
                    (0.89, 0, 5),
                    (1, 0, 7),
                ]
            ]
        )
    )
net(
    "Projecting scalloped headlamp visor",
    rim(rows),
    satin,
    lamp,
    out=(0, -1, 1),
    thick=3.1,
    edge=0.88,
    sub=3,
)
net(
    "Visor lower gasket",
    rim([[(x * 0.98, y - 5, z - 3) for x, y, z in row] for row in rows]),
    black,
    lamp,
    out=(0, -1, 1),
    thick=7,
)
net(
    "Stepped centre optical bridge",
    rim(
        [
            both(
                [
                    (0, y, z),
                    (19, y + 1, z + 0.8),
                    (25, y + 3, z + 2),
                    (26, y + 1, z + 2.7),
                    (27, y - 8, z),
                ]
            )
            for y, z in [
                (1205, 839),
                (1213, 830),
                (1231, 814),
                (1249, 808),
                (1253, 804),
                (1253, 801),
            ]
        ]
    ),
    piano,
    lamp,
    out=(0, -1, 1),
    thick=3,
    edge=0.5,
)
for k, side in [(1, "left"), (-1, "right")]:
    rows = []
    for a, d in [
        ((39, 1208, 878), (51, 1198, 889)),
        ((44, 1200, 868), (61, 1184, 903)),
        ((69, 1171, 892), (90, 1154, 926)),
        ((106, 1138, 913), (112, 1132, 926)),
        ((117, 1134, 912), (118, 1132, 920)),
    ]:
        rows.append(
            [
                tuple(interp(a, d, t) + V((0, dy, dz)))
                for t, dy, dz in [
                    (0, -9, -8),
                    (0, 0, 0),
                    (0.09, 1, 1),
                    (0.79, 2, 2),
                    (1, 0, 0),
                    (1, -6, -3),
                ]
            ]
        )
    net(
        "Optical mask cheek upper flange " + side,
        rim([[(k * x, y, z) for x, y, z in row] for row in rows]),
        blue,
        lamp,
        out=(0, -1, 1),
        thick=2,
        sub=2,
    )
    rows = []
    for x, y, z, w, v, h in [
        (45, 1207, 879, 102, 1144, 911),
        (48, 1209, 870, 100, 1149, 900),
        (47, 1223, 837, 85, 1165, 863),
        (41, 1245, 796, 67, 1217, 807),
        (39, 1251, 783, 47, 1245, 787),
        (39, 1254, 778, 40, 1253, 779),
    ]:
        rows.append(
            [
                (k * a, b, c)
                for a, b, c in [
                    (x - 3, y - 6, z),
                    (x, y, z),
                    (x + 2, y, z),
                    (x * 0.57 + w * 0.43, y * 0.6 + v * 0.4 + 7, z * 0.55 + h * 0.45),
                    (w, v, h),
                    (w - 4, v - 6, h),
                ]
            ]
        )
    net(
        "Optical mask cheek lower spear " + side,
        rim(rows),
        blue,
        lamp,
        thick=2,
        out=(k, -1, 0),
    )
    rows = []
    for z, a, y, w, f, g in [
        (906, 51, 1183, 109, 1130, 2),
        (877, 49, 1209, 113, 1134, 7),
        (808, 45, 1236, 116, 1151, 19),
        (782, 42, 1248, 114, 1162, 33),
        (769, 45, 1243, 110, 1166, 40),
        (760, 60, 1224, 104, 1173, 32),
    ]:
        rows.append(
            [
                (k * x, t, r)
                for x, t, r in [
                    (a - 7, y - 14, z),
                    (a, y - 9, z),
                    ((a + w) * 0.5, (y + f) * 0.5 + 3, z - g * 0.42),
                    (w - 9, f + 15, z - g * 0.88),
                    (w, f + 7, z - g),
                    (w, f, z - g),
                    (w - 24, f - 7, z - g + 12),
                ]
            ]
        )
    net(
        "Headlamp outer lower compartment " + side,
        rim(rows),
        black,
        lamp,
        out=(k, -1, 0),
        thick=2,
        edge=0.4,
    )
    net(
        "Headlamp chamfer " + side,
        rim(
            [
                [(k * x, y, z) for x, y, z in row]
                for row in [
                    [(91, 1154, 895), (103, 1149, 900), (111, 1140, 902)],
                    [(84, 1185, 843), (99, 1175, 851), (114, 1154, 863)],
                    [(63, 1221, 802), (83, 1202, 815), (112, 1170, 844)],
                    [(47, 1250, 783), (69, 1235, 793), (109, 1196, 822)],
                ]
            ]
        ),
        piano,
        lamp,
        out=(k, -1, 0),
        thick=4,
        edge=0.6,
    )
# Circular projector, metallised bowl and a separate convex clear cover within stock rectangular bezels
optic = paint("Clear moulded projector cover", (0.80, 0.91, 0.98), 0.02, 0.08, 0.28)
bs = optic.node_tree.nodes["Principled BSDF"]
bs.inputs["Transmission Weight"].default_value = 0.94
bs.inputs["IOR"].default_value = 1.49
reflect = paint("Vacuum aluminium", (0.65, 0.71, 0.76), 0.96, 0.135)
for prefix, z, y, r in [("Upper", 855, 1203, 14), ("Lower", 778, 1245, 15)]:
    pos = (0, y, z)
    lathe(
        prefix + " stepped projector cup",
        pos,
        (0, 1, 0),
        [
            (-8, 4),
            (-6, 7),
            (-4, r - 4),
            (-1, r - 2),
            (1, r - 1),
            (1.2, r),
            (1, r + 1),
            (-1, r + 1),
            (-8, 6),
        ],
        reflect,
        lamp,
        64,
        True,
    )
    lathe(
        prefix + " convex projector optic",
        pos,
        (0, 1, 0),
        [
            (-0.5, r - 0.6),
            (0.6, r),
            (1.2, r * 0.98),
            (2.7, r * 0.8),
            (3.8, r * 0.59),
            (4.5, r * 0.36),
            (4.9, r * 0.12),
            (4.94, r * 0.02),
        ],
        optic,
        lamp,
        64,
    )
    lathe(
        prefix + " optic seal",
        pos,
        (0, 1, 0),
        [(-1, r), (1, r), (1.5, r + 0.5), (1, r + 1.6), (-1, r + 1.6)],
        piano,
        lamp,
        64,
        True,
    )
# Sculpted wing mirrors. Repeated perimeter loops carry a recessed, shallow convex glass.
mirror = paint("Mirror silver", (0.65, 0.74, 0.82), 1, 0.039)
outline = [
    (-79, 13),
    (-72, 23),
    (-31, 44),
    (-20, 47),
    (23, 43),
    (48, 41),
    (58, 38),
    (77, 13),
    (83, -3),
    (82, -11),
    (72, -16),
    (-41, -46),
    (-53, -46),
    (-65, -37),
    (-81, -12),
    (-82, 4),
]
for k, side in [(1, "L"), (-1, "R")]:
    par = "Mirror adjuster " + side

    def rings(profile, k=k):
        return [
            [
                (
                    k * (326 + x * u),
                    1039 - 0.26 * x * u + 0.14 * z * u + d,
                    1181 + z * u,
                )
                for x, z in outline
            ]
            for u, d in profile
        ]

    net(
        "Angular mirror housing " + side,
        rings(
            [
                (0.904, 4),
                (0.91, -0.6),
                (0.93, -2),
                (0.975, -2),
                (1, 0),
                (1, 5),
                (0.99, 8),
                (0.96, 12),
                (0.895, 25),
                (0.83, 32),
                (0.73, 37),
                (0.53, 44),
                (0.28, 48),
                (0.10, 49),
                (0.04, 49.2),
            ]
        ),
        black,
        par,
        loop=True,
        caps=True,
        sub=2,
    )
    net(
        "Mirror perimeter " + side,
        rings([(0.982, 6), (0.997, 6), (1, 7), (0.994, 9), (0.98, 9)]),
        trim,
        par,
        loop=True,
        periodic=True,
        sub=2,
    )
    net(
        "Reflective mirror face " + side,
        rings(
            [
                (0.916, 3.8),
                (0.918, 1.2),
                (0.915, 1.15),
                (0.90, 1.13),
                (0.74, 0.89),
                (0.5, 0.71),
                (0.25, 0.62),
                (0.04, 0.59),
            ]
        ),
        mirror,
        par,
        loop=True,
        caps=True,
    )
    # Stepped boot sweeps into the exposed steel arm.
    a = V((k * 206, 1027, 1057))
    d = V((k * 301, 1079, 1152))
    start = a + V((k * 2, 3, 22))
    vec = (d - start).normalized()
    lathe(
        "Mirror stem " + side,
        start,
        vec,
        [(-5, 5), (0, 5.2), (108, 5.2), (132, 6.6)],
        trim,
        par,
        32,
    )
    lathe(
        "Mirror head ball socket " + side,
        d,
        vec,
        [(-17, 5), (-15, 8), (-9, 12), (-4, 13), (4, 12), (9, 8), (11, 4), (12, 1)],
        black,
        par,
    )
    net(
        "Mirror boot " + side,
        [
            [
                (p.x + r * cos(i * tau / 16), p.y + r * sin(i * tau / 16), p.z)
                for i in range(16)
            ]
            for p, r in [
                (a, 12),
                (a + V((0, 0, 4)), 12),
                (start, 11),
                (start + vec * 6, 10),
                (start + vec * 12, 8),
                (start + vec * 55, 7),
                (start + vec * 57, 7),
            ]
        ],
        black,
        par,
        loop=True,
        caps=True,
    )

# Turned faces, flange grooves and pressure-cast covers. Keep the existing actuator and centre script.
remove(
    "Domed clutch cover",
    "Embossed clutch centre",
    "Three screw inspection boss",
    "Alternator stepped inspection",
    "Alternator cap dimple",
    "Clutch stiffener",
    "Hanger and pivot bolt L washer.002",
    "Hanger and pivot bolt L head.002",
    "Hanger and pivot bolt R washer.002",
    "Hanger and pivot bolt R head.002",
)
lathe(
    "Domed clutch cover",
    (0, 682, 411),
    (-1, 0, 0),
    [
        (119, 78),
        (125, 81),
        (132, 81),
        (133, 80),
        (134, 78),
        (134, 76),
        (135, 75),
        (137, 75),
        (139, 74),
        (144, 71),
        (149, 66),
        (154, 60),
        (157, 54),
        (160, 44),
        (161, 35),
        (161, 19),
        (161, 2),
    ],
    brass,
    case,
    96,
)
lathe(
    "Embossed clutch centre",
    (0, 682, 411),
    (-1, 0, 0),
    [(159, 34), (161.5, 35), (162, 34), (162.4, 32), (164, 31), (165, 30), (165, 4)],
    brass,
    case,
    80,
)
lathe(
    "Turned clutch relief",
    (0, 682, 411),
    (-1, 0, 0),
    [(161, 31), (161.7, 31.5), (161.8, 32), (161, 32.5)],
    trim,
    case,
    80,
    True,
)
for i in range(3):
    a = tau * i / 3
    net(
        "Clutch stiffener",
        rim(
            [
                [
                    (-x, 682 + u * cos(a) + r * sin(a), 411 + r * cos(a) - u * sin(a))
                    for x, u in [
                        (h - 9, -5),
                        (h - 1, -3),
                        (h, -1),
                        (h, 1),
                        (h - 1, 3),
                        (h - 9, 5),
                    ]
                ]
                for r, h in [(28, 163), (34, 164), (51, 160), (65, 150), (72, 141)]
            ]
        ),
        brass,
        case,
        loop=True,
        caps=True,
    )
get("Cast ZONTES").data.materials[0] = alu
lathe(
    "Three screw inspection boss",
    (0, 812, 381),
    (-1, 0, 0),
    [
        (123, 38),
        (134, 39),
        (139, 39),
        (140, 37),
        (141, 35),
        (145, 35),
        (148, 33),
        (149, 31),
        (149, 6),
    ],
    brass,
    case,
    64,
)
lathe(
    "Alternator stepped inspection boss",
    (0, 775, 403),
    (1, 0, 0),
    [
        (124, 65),
        (138, 65),
        (140, 64),
        (140, 61),
        (142, 60),
        (146, 58),
        (152, 44),
        (154, 28),
        (154, 22),
        (153, 21),
        (149, 20),
        (149, 4),
    ],
    brass,
    case,
    80,
)
lathe(
    "Alternator centre plug",
    (0, 775, 403),
    (1, 0, 0),
    [(148, 19), (152, 19), (153, 18), (153, 2)],
    trim,
    case,
    64,
)
for i in range(6):
    a = tau * i / 6
    lathe(
        "Alternator cap dimple",
        (153, 775 + 12 * cos(a), 403 + 12 * sin(a)),
        (1, 0, 0),
        [(-1, 1.75), (0.07, 1.75)],
        black,
        case,
        16,
    )


def socket(name, ctr, axis, r, par):
    lathe(
        name,
        ctr,
        axis,
        [
            (-9, r * 1.22),
            (-1, r * 1.22),
            (0, r * 1.16),
            (0, r),
            (1, r),
            (2, r * 0.9),
            (2, r * 0.57),
            (1, r * 0.48),
        ],
        alu,
        par,
        32,
    )
    lathe(
        "Broached hex socket",
        ctr,
        axis,
        [(0.9, r * 0.51), (1.2, r * 0.51)],
        black,
        par,
        6,
    )


for k, side in [(1, "L"), (-1, "R")]:
    get("Cast passenger hanger with window " + side).data.materials[0] = paint(
        "Hanger satin alloy", (0.065, 0.073, 0.085), 0.72, 0.295
    )
    socket(
        "Hanger anchor",
        (k * 150, 410, 487),
        (k, 0, 0),
        6,
        "Tubular chassis and rear subframe",
    )
    socket(
        "Spindle lock",
        (k * 162, 571, 389),
        (k, 0, 0),
        9,
        "Tubular chassis and rear subframe",
    )
    for y, z in [(668, 276), (836, 283)]:
        shell = get("Belly pan side " + ("left" if k == 1 else "right")).evaluated_get(
            b.context.evaluated_depsgraph_get()
        )
        hit, p, no, _ = shell.ray_cast(at((k * 330, y, z)), V((-k, 0, 0)))
        assert hit
        socket("Fairing screw", (k * (abs(p.x) * 1000 + 2), y, z), (k, 0, 0), 5, body)
for n in ["left", "right"]:
    for item in ["washer", "head"]:
        for ext in ["", ".001"]:
            b.data.objects.remove(
                get("Fairing fixing " + n + " " + item + ext), do_unlink=True
            )
# The lower headlamp supports should terminate inside the side casing.
for o in list(assembly.all_objects):
    if o.name.startswith(("Headlight lower bracket", "Headlamp visor mounting tab")):
        for v in o.data.vertices:
            p = o.matrix_world @ v.co
            p.y += 0.027
            v.co = o.matrix_world.inverted() @ p
    if (
        o.name.startswith(
            (
                "Cockpit harness",
                "Front brake hose",
                "Switch braid",
                "Front hose service loop",
                "Clutch Bowden loop",
            )
        )
        and o.type == "MESH"
    ):
        m = o.modifiers.new("Cable bends", "SUBSURF")
        m.levels = m.render_levels = 1
        for f in o.data.polygons:
            f.use_smooth = True
# Lower cover splits at the change in angle from the left/right tank rails to the rear casting.
for k, side in [(1, "left"), (-1, "right")]:
    rows = []
    for y, z, h, w in [
        (400, 673, 666, 132),
        (459, 606, 588, 139),
        (478, 595, 512, 142),
        (510, 572, 492, 144),
        (562, 605, 470, 146),
        (584, 627, 463, 146),
        (605, 649, 515, 142),
        (645, 673, 578, 138),
        (691, 684, 647, 136),
        (718, 688, 680, 135),
    ]:
        rows.append(
            [
                (k * x, y, t)
                for x, t in [
                    (w - 8, h + 3),
                    (w, h),
                    (w + 1, h + 3),
                    (w + 5, (h + z) * 0.5),
                    (w + 5, z - 5),
                    (w + 3, z),
                    (w - 3, z + 2),
                    (w - 14, z + 1),
                ]
            ]
        )
    net("Side panel lower fold " + side, rim(rows), black, out=(k, 0, 0), thick=2)
    if side == "left":
        lathe(
            "Side cover rubber grommet left",
            (0, 751, 725),
            (1, 0, 0),
            [(143, 24), (152, 24), (154, 23), (155, 20), (155, 2)],
            trim,
        )
# Satin anodised plate and recessed smoked ruby optic
paint("Clear smoked tail lens", (0.16, 0.015, 0.022), 0.18, 0.18, 0.4)
# Keep all original articulation nodes, and hide unused construction helpers from normal inspection.
for a in b.context.screen.areas:
    if a.type == "VIEW_3D":
        a.spaces.active.shading.color_type = "TEXTURE"
        a.spaces.active.shading.show_cavity = True
        a.spaces.active.shading.cavity_type = "WORLD"
        a.spaces.active.overlay.show_overlays = False
s.cycles.samples = 28
s.render.film_transparent = False
s.render.filepath = "//inspection.png"
# Set the connector box behind the upper lamp bowl.
box = get("Optics rear harness enclosure")
for v in box.data.vertices:
    p = box.matrix_world @ v.co
    p.y = -1.112 + (p.y + 1.112) * 0.825
    v.co = box.matrix_world.inverted() @ p
# Route the hydraulic loop clear of the indicator and curved behind the meter.
remove("Front brake hose", "Front hose service loop")


def hose(name, par, points):
    q = list(map(V, points))
    q = [q[0], q[0]] + q + [q[-1], q[-1]]
    piping(
        name,
        [cubic(q[i : i + 4], j / 8) for i in range(len(q) - 3) for j in range(8)],
        3.7,
        materials["Grip elastomer"],
        par,
    )


hose(
    "Front brake hose",
    "BR_FORK_LOWER",
    [
        (-68, 1238, 363),
        (-96, 1251, 444),
        (-98, 1240, 509),
        (-90, 1207, 576),
        (-106, 1170, 690),
        (-114, 1156, 758),
        (-112, 1121, 825),
        (-104, 1082, 900),
        (-124, 1056, 961),
    ],
)
hose(
    "Front hose service loop",
    "BR_STEERING",
    [
        (-124, 1056, 961),
        (-143, 1031, 985),
        (-177, 1005, 1010),
        (-212, 976, 1025),
        (-219, 943, 1045),
    ],
)
remove("Optic lower case fixing")
b.context.view_layer.update()
for k, side in [(1, "left"), (-1, "right")]:
    cheek = get("Headlamp outer lower compartment " + side).evaluated_get(
        b.context.evaluated_depsgraph_get()
    )
    hit, p, no, _ = cheek.ray_cast(at((k * 154, 1176, 781)), V((-k, 0, 0)))
    assert hit
    socket(
        "Optic lower case fixing " + side,
        (k * (abs(p.x) * 1000 + 2), 1176, 781),
        (k, 0, 0),
        5,
        lamp,
    )
b.data.orphans_purge(do_recursive=True)
b.context.preferences.filepaths.save_version = 0
b.ops.wm.save_as_mainfile(
    filepath=str(Path("assets/moto02/ZT125-U.blend").resolve()), compress=True
)

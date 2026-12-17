# SPDX-License-Identifier: GPL-3.0-only
"""Architectural elevations in metres, in the Cycle 06 right/up/out frame."""

import itertools

import numpy as np
import shapely
import trimesh

from tools.c04.funicolare import frame, projected, proxy
from tools.c04.roadside_pass import add
from tools.c04.viale import unit


def camera(site, key):
    if not np.allclose(site.n, [-site.t[1], site.t[0]]):
        raise ValueError("reflected camera")
    site.report["cameras"][key] = {
        "origin": site.point(0, 0, 0),
        "right": site.t.tolist(),
        "out": site.n.tolist(),
    }


def pediment(s, x, h, z, half, rise, k):
    s.patch(k, [(x - half, h, z), (x + half, h, z), (x, h + rise, z)])
    s.box("trim", x, h, z, 2 * half + 0.15, 0.23, 0.47)
    for sign in (-1, 1):
        for dy, r, mat in [(0, 0.14, k), (-0.23, 0.065, "trim")]:
            s.rod(
                mat,
                (x, h + rise + dy, z + 0.09),
                (x + sign * half, h + dy, z + 0.09),
                r,
            )


def obelisk(s, x, z, h):
    s.box("white", x, h + 0.35, z, 0.96, 0.7, 0.98)
    for j in range(4):
        direction = np.array([[1, 1], [1, -1], [-1, -1], [-1, 1], [1, 1]])
        s.patch(
            "trim" if j % 2 else "white",
            [
                (x + a * r, h + y, z + b * r)
                for i, r, y in [
                    (j, 0.39, 0.69),
                    (j + 1, 0.39, 0.69),
                    (j + 1, 0.066, 4.27),
                    (j, 0.066, 4.27),
                ]
                for a, b in [direction[i]]
            ],
        )
    s.rod("stone", (x, h + 4.24, z), (x, h + 4.44, z), 0.14)


def arcade(s, openings, half, height, k, depth, drop):
    # Uninterrupted soffits between two sections. The two sides can differ
    # in span, depth and level. The centre preserves the 3.9 m clearance.
    x0 = -half
    for x, r, spring, rise, r2 in openings:
        x1 = x - r
        s.box(
            k, (x0 + x1) / 2, height / 2 - 0.54, -0.174, x1 - x0, height + 1.08, 0.348
        )
        x0 = x + r
        s.arch(x, spring, r, rise, 0.054, "trim" if k == "white" else "stone", 0.24)
        for a, b in itertools.pairwise(np.linspace(0, np.pi, 25)):

            def edge(t, u=0, x=x, r=r, r2=r2, spring=spring, rise=rise):
                return (
                    x + ((1 - u) * r + u * r2) * np.cos(t),
                    spring + rise * np.sin(t) + drop * u,
                    -depth * u,
                )

            l, m = edge(a), edge(b)
            s.patch(k, [l, m, (m[0], height, 0), (l[0], height, 0)])
            s.patch("shadow", [l, m, edge(b, 1), edge(a, 1)])
        for sign in [-1, 1]:
            a, b = x + sign * r, x + sign * r2
            s.patch(
                "shadow",
                [
                    (a, spring, 0),
                    (a, -1, 0),
                    (b, -1 + drop, -depth),
                    (b, spring + drop, -depth),
                ],
            )
            s.box("trim", a + sign * 0.09, spring, 0.079, 0.35, 0.184, 0.23)
    s.box(
        k, (half + x0) / 2, height / 2 - 0.54, -0.174, half - x0, height + 1.08, 0.348
    )


def giacomo(s):
    # Recover the exact two threshold axes and levels from the parent vault.
    v = s.old.geometry["vault"].vertices.reshape(2, 17, 3)
    rear, front = v[:, 8][:, [0, 2]]
    n = unit(front - rear)
    t = n[::-1] * [1, -1]
    depth = np.linalg.norm(front - rear)
    elevations = v[:, 8, 1] - 4.89
    delta = elevations[0] - elevations[1]
    rect = s.features["MN_MAU_MN_MAU_SUP"][42].minimum_rotated_rectangle
    half = np.ptp(shapely.get_coordinates(rect) @ t) / 2
    if abs(half - 10.55) > 0.1 or not np.allclose(
        elevations,
        np.array(s.context["porta_san_giacomo"]["terrace_height_asl_m"]) - 360,
    ):
        raise ValueError("San Giacomo datum")
    s.facade(front, t, n)
    s.y = elevations[1]
    camera(s, "marble")
    B = s.box
    arcade(
        s,
        [
            (-6.55, 0.77, 1.87, 0.77, 1.62),
            (0, 1.95, 3.34, 1.55, 1.95),
            (6.55, 0.77, 1.87, 0.77, 1.62),
        ],
        half,
        9.43,
        "white",
        depth * 0.5,
        delta * 0.5,
    )
    for sign in (-1, 1):
        B("masonry", sign * 6.47, -5.51, -depth * 0.47, 8.35, 11.1, depth + 1.48)
        B("stone", sign * 6.47, -0.27, 0.49, 8.38, 0.49, 1.59)
        B("masonry", sign * 14, -4.06, -depth * 0.6, 7.05, 15.46, depth * 0.69)
        B("trim", sign * 14, 3.91, -depth * 0.6, 7.16, 0.21, depth * 0.7)
        B("masonry", sign * (half - 0.19), 4, -depth / 2, 0.38, 10.94, depth)
        B("white", sign * 6.55, 4.02, 0.16, 2.14, 2.16, 0.33)
        B("trim", sign * 6.55, 5.17, 0.23, 2.31, 0.2, 0.44)
        B("white", sign * 6.55, 5.99, 0.23, 1.46, 1.48, 0.21)
        for x in (2.92, 4.74, 8.35, 9.89):
            x *= sign
            for y, h, r, k in [
                (0.29, 0.55, 0.81, "trim"),
                (0.65, 0.18, 0.72, "white"),
                (4.02, 6.6, 0.59, "white"),
                (7.36, 0.19, 0.64, "trim"),
                (7.59, 0.23, 0.71, "white"),
            ]:
                s.rod(k, (x, y - h / 2, 0.6), (x, y + h / 2, 0.6), r)
            for y in [1.73, 3.08, 4.43, 5.78, 7.12]:
                s.rod("trim", (x, y, 0.6), (x, y + 0.018, 0.6), 0.601)
            B("white", x, 7.79, 0.61, 1.54, 0.21, 1.48)
        obelisk(s, sign * 8.4, 0.35, 9.68)
        # Masonry scrolls under the raised attic.
        for u, w in itertools.pairwise(np.linspace(0, 1, 16)):
            x = lambda z, sign=sign: sign * (3.25 + 5.25 * z)
            h = lambda z: 9.66 + 3.45 * (1 - z**0.42)
            s.patch(
                "white",
                [
                    (x(u), 9.46, 0.17),
                    (x(w), 9.46, 0.17),
                    (x(w), h(w), 0.17),
                    (x(u), h(u), 0.17),
                ],
            )
            s.rod("trim", (x(u), h(u), 0.19), (x(w), h(w), 0.19), 0.084)
        # Grilles behind the two small lateral openings.
        for dx in np.arange(-0.68, 0.74, 0.177):
            s.rod(
                "iron",
                (sign * 6.55 + dx, 0, -0.17),
                (sign * 6.55 + dx, 2.6, -0.17),
                0.019,
            )
        for y in np.arange(0.17, 2.54, 0.23):
            B("iron", sign * 6.55, y, -0.19, 1.55, 0.028, 0.032)
    B("trim", 0, 6.55, 0.275, 4.18, 2.9, 0.45)
    B("white", 0, 6.6, 0.54, 3.91, 2.68, 0.32)
    for y, h, d, k in [
        (8.03, 0.22, 1.43, "white"),
        (8.27, 0.15, 1.26, "trim"),
        (8.84, 0.98, 1.14, "white"),
        (9.37, 0.19, 1.41, "trim"),
        (9.58, 0.22, 1.69, "white"),
    ]:
        B(k, 0, y, 0.31, 21.43, h, d)
        B(k, 0, y, 0.67, 7.67, h, d + 0.06)
    B("white", 0, 11.38, -0.16, 6.67, 3.69, 1.97)
    B("sand", 0, 11.57, 0.839, 4.03, 1.89, 0.1)
    for x in [-2.64, 2.64]:
        B("white", x, 11.53, 0.96, 0.88, 3.41, 0.63)
    s.y += 2.92
    s.relief()
    s.y -= 2.92
    pediment(s, 0, 13.23, 1.06, 3.94, 2.23, "white")
    pediment(s, 0, 13.23, -1.15, 3.94, 2.23, "stone")
    for sign in [-1, 1]:
        s.patch(
            "stone",
            [
                (0, 15.46, 1.06),
                (0, 15.46, -1.15),
                (3.94 * sign, 13.23, -1.15),
                (3.94 * sign, 13.23, 1.06),
            ],
        )
    # Continue the scenic bridge beyond the two measured approach spots.
    # No road or support is created on this apron.
    axis = shapely.line_merge(s.features["EL_STR"][2803])
    start = axis.project(shapely.Point(front))
    step = 1 if start < axis.length / 2 else -1
    stations = np.arange(0, 51, 2.5)
    points = shapely.get_coordinates(
        shapely.line_interpolate_point(axis, start + step * stations)
    )
    points[:2] = front + stations[:2, None] * n
    along = np.gradient(points, axis=0)
    cross = along[:, ::-1] * [1, -1] / np.linalg.norm(along, axis=1)[:, None]
    cross[0] = t

    def at(j, x, h):
        delta = points[j] - front + x * cross[j]
        return (delta @ t, h - 0.112 * stations[j], delta @ n)

    for i in range(len(points) - 1):
        for left, right, k in [
            (-2.51, -1.67, "slab"),
            (-1.67, 1.67, "cobbles"),
            (1.67, 2.51, "slab"),
        ]:
            s.patch(
                k,
                [
                    at(j, x, 0.048)
                    for x, j in [(left, i), (right, i), (right, i + 1), (left, i + 1)]
                ],
            )
        for sign in [-1, 1]:
            for dx in [2.28, 2.6]:
                s.patch(
                    "masonry",
                    [
                        at(j, dx * sign, h)
                        for j, h in [
                            (i, -0.18 if dx < 2.5 else -2.35),
                            (i + 1, -0.18 if dx < 2.5 else -2.35),
                            (i + 1, 0.81),
                            (i, 0.81),
                        ]
                    ],
                )
            s.patch(
                "stone",
                [
                    at(j, sign * x, 0.81)
                    for x, j in [(2.25, i), (2.65, i), (2.65, i + 1), (2.25, i + 1)]
                ],
            )
            if i >= 2 and i % 2 == 0:
                x, y, z = at(i, sign * 2.39, -7.2)
                B("masonry", x, y, z, 1.27, 14.4, 1.31)

                def arc(u, h, i=i, sign=sign):
                    a = np.array(at(i, 2.49 * sign, h))
                    b = np.array(at(i + 2, 2.49 * sign, h))
                    return (a + b) * 0.5 + (a - b) * 0.39 * np.cos(u)

                for u, w in itertools.pairwise(np.linspace(0, np.pi, 13)):
                    s.patch(
                        "masonry",
                        [
                            arc(u, -5 + 2.86 * np.sin(u)),
                            arc(w, -5 + 2.86 * np.sin(w)),
                            arc(w, -1.38),
                            arc(u, -1.38),
                        ],
                    )
    s.facade(rear, -t, -n)
    s.y = elevations[0]
    camera(s, "vaults")
    arcade(
        s,
        [
            (-6.55, 2.61, 2.1, 2.17, 1.62),
            (0, 1.95, 3.34, 1.55, 1.95),
            (6.55, 2.61, 2.1, 2.17, 1.62),
        ],
        half,
        9,
        "masonry",
        depth * 0.5,
        -delta * 0.5,
    )
    for x in (-7.35, -5.7, -1.95, 2.02):
        B("shadow", x, 5.56, 0.014, 0.39, 1.41, 0.1)
    for x in np.linspace(-9.51, 9.51, 12):
        B("shadow", x, 7.95, 0.021, 0.17, 0.24, 0.082)
    pediment(s, 0, 9, 0.15, half + 0.28, 3.58, "trim")
    for x, r, spring, rise in [
        (-6.55, 2.61, 2.1, 2.17),
        (0, 1.95, 3.34, 1.55),
        (6.55, 2.61, 2.1, 2.17),
    ]:
        for i in range(19):
            u = i * np.pi / 19
            w = u + np.pi / 19 - 0.008
            s.patch(
                "trim" if i % 3 else "stone",
                [
                    (x + (r + dr) * np.cos(v), spring + (rise + dr) * np.sin(v), 0.094)
                    for v, dr in [(u, 0.02), (w, 0.02), (w, 0.39), (u, 0.39)]
                ],
            )
    B("trim", 0, 8.83, 0.21, 21.74, 0.19, 0.45)
    for sign in (-1, 1):
        s.rod("stone", (0, 11.86, 0.26), (sign * 9.15, 9.14, 0.26), 0.091)
    for sign in [-1, 1]:
        s.patch(
            "roof",
            [
                (0, 12.58, 0.22),
                (0, 12.58, -depth),
                (sign * half, 9, -depth),
                (sign * half, 9, 0.22),
            ],
        )
        for i in range(8):
            B("stone", sign * 6.52, i * 0.18 - 1.42, 0.26 + i * 0.32, 4.98, 2.63, 0.336)
    s.y = 0


def alessandro(s):
    # Native Colle Aperto landmark has oblique passage axes. Extract the
    # actual jambs separately at both ends, including the asymmetric openings.
    v = s.colle.geometry["Gate_three_passage_body"].vertices
    bottom = v[v[:, 1] < 8]
    for outer in [True, False]:
        side = bottom[bottom[:, 0] < 90 if outer else bottom[:, 0] > 90][:, [0, 2]]
        side = side[np.argsort(side[:, 1])]
        if not outer:
            side = side[::-1]
        t, n = frame(side[0], side[-1])
        c = (side[0] + side[-1]) * 0.5
        s.facade(c, t, n)
        s.y = bottom[:, 1].min()
        if outer:
            camera(s, "alessandro")
        xx = (side - c) @ t
        if not np.allclose(np.diff(xx)[1::2], [1.8, 4.4, 1.8], atol=0.01):
            raise ValueError("gate changed")
        B = s.box
        # Stone facing terminates at the openings of the retained shell.
        for a, b in xx.reshape(4, 2):
            B("masonry", (a + b) * 0.5, 3.94, 0.04, b - a, 7.94, 0.085)
            if outer:
                for j in range(13):
                    B(
                        "stone" if j % 4 else "trim",
                        (a + b) * 0.5,
                        0.27 + 0.519 * j,
                        0.139,
                        b - a - 0.025,
                        0.502,
                        0.123 + 0.02 * (j % 3),
                    )
        for a, b in xx[1:-1].reshape(3, 2):
            x = (a + b) * 0.5
            r = (b - a) * 0.5
            spring = 3 if r > 2 else 2.6
            s.arch(x, spring, r, r, 0.25, "trim", 0.275)
            for u, w in itertools.pairwise(np.linspace(0, np.pi, 14 if r > 2 else 10)):
                s.patch(
                    "stone" if outer else "masonry",
                    [
                        (x + (r + dr) * np.cos(v), spring + (r + dr) * np.sin(v), 0.27)
                        for dr, v in [
                            (0, u),
                            (0.78, u),
                            (0.78, w - 0.012),
                            (0, w - 0.012),
                        ]
                    ],
                )
            B("masonry", x, 4 + (spring + r) * 0.5, 0.04, 2 * r, 8 - spring - r, 0.085)
            if r < 2 and outer:
                for j in range(-3, 4):
                    B(
                        "trim" if j % 3 else "stone",
                        x + 0.39 * j,
                        5.35,
                        0.17,
                        0.365,
                        1.43,
                        0.23,
                    )
            for sign in [-1, 1]:
                B("trim", x + sign * (r + 0.09), spring / 2, 0.198, 0.18, spring, 0.18)
        B("trim", 0, 7, 0.13, 20.72, 0.29, 0.64)
        B("roof", 0, 10.57, 0.04, 20.87, 0.15, 0.65)
        if outer:
            for sign in (-1, 1):
                B("masonry", sign * 13.53, 3.47, -0.64, 6.65, 8.41, 1.33)
                B("trim", sign * 13.53, 7.75, -0.64, 6.7, 0.24, 1.52)
                for j in range(5):
                    s.bush(s.o + s.t * sign * (11.22 + 0.86 * j), s.y + 8.77, 2.18, 6)
            B("masonry", 0, 9.19, 0.08, 20.54, 2.56, 0.19)
            for x in [-5.85, 5.85]:
                B("shadow", x, 9.8, 0.19, 0.795, 0.855, 0.15)
                for i in [-0.27, -0.11, 0.05, 0.21]:
                    B("iron", x + i, 9.8, 0.287, 0.03, 0.87, 0.04)
            B("stone", 0, 8.83, 0.29, 4.05, 3.29, 0.85)
            B("sand", 0, 9, 0.72, 3.18, 1.85, 0.13)
            s.relief()
            pediment(s, 0, 10.53, 0.65, 2.38, 1.1, "trim")
            for sign in [-1, 1]:
                s.patch(
                    "trim",
                    [
                        (sign * 2, 7.25, 0.68),
                        (sign * 3.48, 7.25, 0.68),
                        (sign * 2, 9.68, 0.68),
                    ],
                )
        else:
            B("masonry", 0, 8.37, 0.04, 20.56, 0.86, 0.12)
            for x in [-9.76, -2.91, 3.94, 9.76]:
                B("stone", x, 9.61, 0.086, 1, 1.77, 0.18)
            for x in np.arange(-10, 10, 0.39):
                B("wood", x, 10.46, 0.08, 0.14, 0.18, 0.81)
            for x in [-9.3, 9.3]:
                s.rod("iron", (x, 0, 0.24), (x, 10.44, 0.24), 0.076)
    s.y = 0


def palazzo(s):
    # Front towards Via San Giacomo, keyed to the two nearly collinear edges.
    ring = shapely.get_coordinates(s.volume[17923])
    a, b = [
        ring[np.argmin(np.linalg.norm(ring - p, axis=1))]
        for p in [[472.6, 681.14], [476.69, 662.96]]
    ]
    t, n = frame(a, b)
    s.facade((a + b) * 0.5, t, n)
    s.y = -21.08
    B = s.box
    B("intonaco", 0, 8.23, 0.3, 18.64, 16.52, 0.7)
    for j in range(9):
        B("stone", 0, 0.283 + j * 0.521, 0.675, 18.7, 0.5, 0.18)
    B("wood", 0, 1.7, 0.831, 2.59, 3.45, 0.19)
    s.arch(0, 2.41, 1.32, 1.29, 0.97, "trim", 0.24)
    for x in [-1.46, 1.46]:
        B("trim", x, 1.24, 0.975, 0.24, 2.53, 0.34)
    for y, h, w, d, k in [
        (4.73, 0.26, 18.91, 0.54, "trim"),
        (14.98, 0.39, 18.9, 0.58, "stone"),
        (15.6, 0.69, 18.98, 0.65, "trim"),
        (16.13, 0.33, 19.51, 1.1, "stone"),
    ]:
        B(k, 0, y, 0.73, w, h, d)
    for x in np.linspace(-7.14, 7.14, 5):
        if x:
            B("shadow", x, 2.31, 0.85, 1.28, 2.39, 0.18)
            for dx in np.arange(-0.51, 0.64, 0.21):
                B("iron", x + dx, 2.31, 0.977, 0.054, 2.38, 0.05)
        for y, h in [(6.52, 2.94), (13.67, 1.71)]:
            B("trim", x, y, 0.79, 1.91, h + 0.32, 0.42)
            B("sky", x, y, 1.01, 1.59, h, 0.052)
            B("white", x, y, 1.08, 0.077, h, 0.057)
            B("white", x, y + 0.18, 1.08, 1.6, 0.078, 0.057)
            B("stone", x, y + h * 0.5 + 0.26, 1, 2.13, 0.18, 0.51)
        B("stone", x, 10.48, 0.826, 2.04, 2.03, 0.24)
        B("trim", x, 10.48, 0.97, 1.9, 1.89, 0.16)
        s.rod("sand", (x, 10.48, 1.01), (x, 10.48, 1.12), 0.76)
    for x in np.linspace(-8.95, 8.95, 6):
        s.rod("trim", (x, 4.86, 0.8), (x, 14.84, 0.8), 0.44)
        for y in [5.1, 14.72]:
            B("stone", x, y, 0.82, 1.05, 0.34, 1.02)
    B("trim", 0, 4.89, 1.6, 6.87, 0.31, 2.15)
    for x in np.arange(-3.29, 3.33, 0.16):
        B("iron", x, 5.5, 2.61, 0.044, 0.98, 0.041)
    B("iron", 0, 6.04, 2.61, 6.79, 0.087, 0.085)
    for x in np.linspace(-8, 8, 47):
        B("trim", x, 16.94, 0.8, 0.145, 1.14, 0.18)
    B("trim", 0, 17.57, 0.83, 16.72, 0.19, 0.46)
    for x in [-6, -4, 4, 6]:
        B("trim", x, 18.08, 0.83, 0.5, 1.01, 0.57)
        s.rod("trim", (x, 18.53, 0.83), (x, 18.92, 0.83), 0.17)
    B("stone", 0, 17.19, 0.85, 2.42, 2.04, 0.59)
    s.rod("trim", (0, 17.89, 0.9), (0, 17.89, 1.22), 1.01)
    s.rod("white", (0, 17.89, 1.22), (0, 17.89, 1.26), 0.8)
    for x, y in [(0.48, 18.25), (-0.26, 18.51)]:
        s.rod("iron", (0, 17.89, 1.31), (x, y, 1.31), 0.052)
    s.y = 0


def finish(s):
    for k in ["slab", "cobbles"]:
        if k in s.groups:
            add(
                s.scene,
                projected(trimesh.util.concatenate(s.groups.pop(k)), proxy(k), 2.6),
                "Bridge " + k,
            )
    for k in ["white", "stone", "trim"]:
        for g in s.groups.get(k, []):
            g.unmerge_vertices()

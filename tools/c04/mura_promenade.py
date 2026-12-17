# SPDX-License-Identifier: GPL-3.0-only
"""Battered stone curtains, retaining walls, planted verges and lower-city silhouettes."""

import itertools

import numpy as np
import shapely
import trimesh
from scipy.ndimage import gaussian_filter1d, median_filter
from shapely.geometry import LineString, Point

from tools.c04.corridor_mura_objects import quad, xyz
from tools.c04.funicolare import frame
from tools.c04.roadside_geometry import beam
from tools.c04.viale import unit


def curtains(s):
    # Recover sloping crest arrises from the actual exported batter. Run a
    # stone cordon below the lip and give the visible corners a dressed edge.
    for g in list(s.groups["masonry"]):
        tri = g.triangles
        for a, b, c in tri:
            q = np.array([a, b, c])
            high = q[q[:, 1].argsort()[1:]]
            low = q[q[:, 1].argmin()]
            xy = high[:, [0, 2]]
            length = np.linalg.norm(xy[0] - xy[1])
            if (
                not 0.25 < length < 3.6
                or abs(high[0, 1] - high[1, 1]) > 0.72
                or min(high[:, 1]) - low[1] < 2.3
            ):
                continue
            u = unit(xy[1] - xy[0])
            outward = u[::-1] * [1, -1]
            d = (low[[0, 2]] - xy[0]) @ outward
            if abs(d) < 0.12:
                continue
            outward *= np.sign(d)
            for drop, w, h in [(0.79, 0.24, 0.135), (0.94, 0.15, 0.11)]:
                s.groups["trim" if w > 0.2 else "stone"].append(
                    beam(xy + outward * 0.086, high[:, 1] - drop, h, w)
                )
            s.count["cordon_m"] += float(length)
    # Terrace side. Sample the hill independently of the carriageway mesh.
    # Only dress the rises at the uphill verge, leaving road mouths open.
    for start, end in [
        (21, 106),
        (125, 198),
        (239, 302),
        (316, 459),
        (475, 562),
        (596, 695),
        (706, 780),
        (949, 1073),
        (1083, 1254),
        (1261, 1446),
        (1462, 1614),
        (1623, 1656),
    ]:
        stations = np.linspace(start, end, 1 + int(np.ceil((end - start) / 1.62)))
        axes = [s.path(z) for z in stations]
        c = np.array([q[0] for q in axes])
        n = np.array([q[2] for q in axes])
        offsets = np.arange(3.28, 12, 0.18)
        tests = c[:, None] + n[:, None] * offsets[None, :, None]
        clear = ~shapely.covers(s.roadplan, shapely.points(tests))
        width = offsets[np.argmax(clear, axis=1)]
        width = median_filter(width, 5)
        ground = s.support(c)
        slope = s.dtm(c + n * 12) - ground
        height = gaussian_filter1d(np.clip(slope + 0.48, 1.05, 9.8), 2.3)
        w = width + np.clip(2.6 - 0.25 * height, 0.43, 2.21)
        w = gaussian_filter1d(w, 1.4)
        toe = c + n * w[:, None]
        y = ground + height
        crest = toe + n * (0.065 * height)[:, None]
        for j in range(len(c) - 1):
            sl = slice(j, j + 2)
            line = LineString(toe[sl])
            if (
                not 0.51 < line.length < 2.64
                or line.distance(s.roadplan) < 0.19
                or line.distance(s.occupied) < 0.35
                or line.distance(s.line) < 3.54
                or abs(np.diff(y[sl])[0]) > 0.97
            ):
                continue
            base = ground[sl] - 0.57
            low = toe[sl]
            top = crest[sl]
            # Split the battered section above the vertical retaining foot.
            split = np.minimum(y[sl] - 0.04, ground[sl] + 1.25)
            face = quad(xyz(low, base), xyz(low, split), facing=-n[j])
            s.groups["masonry"].extend([face, quad(xyz(low, split), xyz(top, y[sl]))])
            s.colliders.append(face)
            s.groups["stone"].append(beam(top, y[sl], 0.15, 0.537))
            s.groups["trim"].append(beam(top, y[sl] + 0.091, 0.056, 0.568))
            s.count["retaining_m"] += float(line.length)
            if height[j] > 2.5:
                s.groups["stone"].append(
                    beam((top + low) * 0.5, (y[sl] + split) * 0.5, 0.104, 0.18)
                )
                if j % 5 == 1:
                    s.groups["stone"].append(
                        beam(low[:] + 0.04 * n[j], ground[sl] + 0.47, 0.113, 0.114)
                    )
            if height[j] < 2.5 and 290 < stations[j] < 1310:
                for dy in [0.38, 1.1]:
                    s.groups["iron"].append(beam(top, y[sl] + dy, 0.041, 0.046))
                for u in np.arange(0, 1, 0.125):
                    p = np.array([1 - u, u]) @ top
                    h = np.array([1 - u, u]) @ y[sl]
                    s.cylinder(
                        "iron",
                        [p[0], h, p[1]],
                        [p[0], h + 1.15, p[1]],
                        0.017 if u else 0.042,
                    )
            if j % 2 == 0 and s.occupied.distance(Point(crest[j] + n[j])) > 1.38:
                s.bush(crest[j] + n[j] * 1.18, y[j] + 0.61, 1.38, 7)
                s.count["hedge_clusters"] += 1


def streets(s):
    # Stone border at the carriageway / planting strip interface. Follow
    # the measured polygons including changes of width and lay-bys.
    green = shapely.union_all(
        [shapely.make_valid(g) for g in s.features["AR_VRD_AR_VRD_SUP"].values()]
    )
    for piece in shapely.get_parts(green.boundary.intersection(s.line.buffer(11))):
        if piece.geom_type != "LineString" or piece.length < 1:
            continue
        xy = shapely.get_coordinates(shapely.segmentize(piece, 1.55))
        ht = s.ground(xy)
        for j, (a, b) in enumerate(itertools.pairwise(xy)):
            mid = Point((a + b) * 0.5)
            if (
                s.roadplan.distance(mid) > 0.17
                or s.line.distance(mid) < 3
                or s.routes[0][1].distance(mid) < 13
                or abs(ht[j] - ht[j + 1]) > 0.32
                or np.linalg.norm(a - b) < 0.23
            ):
                continue
            s.groups["trim"].append(
                beam(xy[j : j + 2], ht[j : j + 2] - 0.037, 0.197, 0.193)
            )
            s.count["kerb_m"] += float(np.linalg.norm(a - b))
    B = s.box
    for j, z in enumerate(
        [
            39,
            103,
            196,
            295,
            390,
            476,
            565,
            691,
            776,
            914,
            972,
            1054,
            1170,
            1281,
            1378,
            1469,
            1551,
            1636,
        ]
    ):
        c, t, n = s.path(z)
        pts = c - n * np.arange(4.25, 9.75, 0.15)[:, None]
        clear = shapely.distance(s.roadplan, shapely.points(pts)) > 0.57
        if not clear.any():
            continue
        p = pts[clear][0]
        if s.occupied.distance(Point(p)) < 1:
            continue
        h = s.ground(p[None])[0]
        if abs(h - s.support(c[None])[0]) > 0.55:
            continue
        s.facade(p, t, n)
        s.y = h
        s.rod("iron", (0, -0.17, 0), (0, 5.84, 0), 0.071)
        s.colliders.append(s.groups["iron"][-1])
        for y, r in [(0.21, 0.158), (0.59, 0.109), (4.86, 0.107), (5.59, 0.094)]:
            s.rod("iron", (0, y - 0.21, 0), (0, y + 0.21, 0), r)
        s.rod("iron", (0, 5.79, 0), (0, 6.17, 1.53), 0.048)
        s.rod("iron", (0, 4.87, 0), (0, 6.04, 1.14), 0.034)
        s.rod("iron", (0, 5.93, 1.53), (0, 6.17, 1.53), 0.059)
        for y, r, k in [
            (5.94, 0.26, "iron"),
            (5.83, 0.38, "iron"),
            (5.72, 0.24, "white"),
        ]:
            s.rod(k, (0, y - 0.063, 1.53), (0, y + 0.063, 1.53), r)
        if j % 3 == 1:
            B("iron", 0, 2.37, 0, 0.76, 0.49, 0.079)
            s.label(
                "VIALE DELLE MURA",
                0,
                2.37,
                0.05,
                0.74,
                0.47,
                (32, 57, 79),
                (248, 241, 207),
                100,
            )
        s.count["lamps"] += 1
    s.y = 0.0
    # Benches on broader promenade sections, with paired cast frames.
    for z, side in [
        (56, -8.7),
        (165, -9.6),
        (469, -9.1),
        (528, -9.45),
        (658, -8.88),
        (892, -10.3),
        (1175, -7.9),
        (1428, -9.16),
        (1502, -6.84),
        (1579, -7.34),
    ]:
        p, t, n = s.path(z, side)
        h = s.ground(p[None])[0]
        if (
            abs(h - s.support(s.path(z)[0][None])[0]) > 0.45
            or s.roadplan.distance(Point(p)) < 0.8
        ):
            continue
        s.facade(p, t, n)
        for x in [-0.71, 0.71]:
            B("iron", x, h + 0.21, 0, 0.11, 0.58, 0.5, True)
            s.rod("iron", (x, h + 0.4, -0.23), (x, h + 0.96, -0.34), 0.043)
        for d in np.arange(-0.21, 0.26, 0.115):
            B("wood", 0, h + 0.51, d, 1.96, 0.07, 0.106)
        for i in range(3):
            B("wood", 0, h + 0.64 + i * 0.124, -0.24 - i * 0.03, 1.96, 0.113, 0.08)
        s.count["benches"] += 1
    # Cypresses on the upper garden slopes, distinct from the avenue crowns.
    for z in [
        97,
        112,
        164,
        203,
        251,
        282,
        308,
        489,
        509,
        515,
        589,
        1097,
        1118,
        1154,
        1160,
        1182,
        1215,
        1253,
        1284,
        1468,
        1510,
        1576,
    ]:
        p, _, _ = s.path(z, 11.67)
        if s.occupied.distance(Point(p)) < 1.17 or not green.covers(Point(p)):
            continue
        h = s.ground(p[None])[0]
        s.cylinder("bark", [p[0], h - 0.41, p[1]], [p[0], h + 7, p[1]], 0.16)
        for i in range(7):
            r = 1.48 - 0.12 * i
            g = trimesh.creation.icosphere(subdivisions=1)
            g.apply_scale([r, 2.21, r])
            g.apply_translation([p[0], h + 2.86 + i * 1.41, p[1]])
            s.groups["leaf"].append(g)
            s.bush(p, h + 2.56 + i * 1.42, r, 4)
        s.count["cypresses"] += 1


def plant(s, ids):
    for fid in map(int, ids):
        p = s.features["ALBERO"][fid]
        xy = np.array(p.coords[0])
        y = s.ground(xy[None])[0]
        s.report["trees"].append(fid)
        close = p.distance(s.line) < 17
        size = s.rng.uniform(0.85, 1.22)
        height = 8.82 * size
        base = np.array([xy[0], y, xy[1]])
        s.cylinder(
            "bark", base - [0, 0.43, 0], base + [0, height * 0.64, 0], 0.227 * size
        )
        if close and p.distance(s.line) > 3.36:
            s.colliders.append(s.groups["bark"][-1])
        for a in np.linspace(
            0, 2 * np.pi, 5 if close else 4, endpoint=False
        ) + s.rng.uniform(0, 2):
            tip = (
                base
                + np.array(
                    [np.sin(a) * 1.84, s.rng.uniform(5.54, 7.15), np.cos(a) * 1.84]
                )
                * size
            )
            s.cylinder("bark", base + [0, height * 0.4, 0], tip, 0.104 * size)
            s.bush(tip[[0, 2]], tip[1], 1.96 * size, 5 if close else 3)
        s.bush(xy, y + height, 2.32 * size, 5)


def skyline(s):
    # Enhance the memorial clock, the tall campanile and the nearby cupola.
    # Keep the original measured building shells below the silhouettes.
    for fid in [7198, 7092, 3111]:
        plan = s.skyline[fid]
        p = np.array(plan.minimum_rotated_rectangle.centroid.coords[0])
        q = shapely.get_coordinates(plan.minimum_rotated_rectangle)
        t, n = frame(q[0], q[1])
        B = s.box
        if fid == 3111:
            h = -75.41
            g = trimesh.creation.icosphere(subdivisions=2)
            g.apply_scale([8.18, 7.98, 8.18])
            g.apply_translation([p[0], h, p[1]])
            s.groups["sage"].append(g)
            s.cylinder("stone", [p[0], h + 6.97, p[1]], [p[0], h + 10.91, p[1]], 1.61)
            continue
        if fid == 7198:
            h = s.dtm(p[None])[0]
            for a, b in [(t, n), (n, -t), (-t, -n), (-n, t)]:
                s.facade(p, a, b)
                d = np.ptp(q @ b) * 0.5 + 0.43
                B("sand", 0, h + 21, d, 2 * (d + 0.08), 34, 0.2)
                s.rod("stone", (0, h + 30, d), (0, h + 30, d + 0.48), 2.65)
                s.rod("white", (0, h + 30, d + 0.49), (0, h + 30, d + 0.78), 2.28)
                for x, y in [(1.34, 30.77), (-0.38, 31.82)]:
                    s.rod("iron", (0, h + 30, d + 0.87), (x, h + y, d + 0.87), 0.21)
                for x in [-1.6, 0, 1.6]:
                    B("shadow", x, h + 42.14, 0.62 * d, 0.99, 3.8, 0.4)
        else:
            s.facade(p, t, n)
            h = -49.14
            B("stone", 0, h - 2, 0, 7.4, 1.1, 7.4)
            for a, b in [(t, n), (n, -t), (-t, -n), (-n, t)]:
                s.facade(p, a, b)
                B("shadow", 0, h - 6.37, 3.41, 3.79, 6.45, 0.41)
                s.arch(0, h - 3.52, 1.91, 1.22, 3.67, "trim", 0.33)
                for x in [-2.5, 2.5]:
                    B("trim", x, h - 5.8, 3.39, 0.68, 7.41, 0.63)
                s.patch("sage", [(-3, h, 3), (3, h, 3), (0, h + 8.23, 0)])
            s.rod("brass", (0, h + 7, 0), (0, h + 10, 0), 0.21)
            s.rod("brass", (-1, h + 9, 0), (1, h + 9, 0), 0.19)

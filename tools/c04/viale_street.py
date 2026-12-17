# SPDX-License-Identifier: GPL-3.0-only
"""Viale roadside assembly on the existing departure shells and floor."""

import itertools
from collections import Counter
from pathlib import Path

import numpy as np
import shapely
import trimesh
from PIL import Image
from shapely.geometry import LineString, Point
from shapely.ops import substring

from tools.c04 import corridor_viale_objects as obj
from tools.c04.corridor_overlay import append_faces
from tools.c04.funicolare import frame, material, projected, proxy
from tools.c04.roadside_geometry import beam, face_keys
from tools.c04.roadside_pass import add, glb, pinned, verified_scene

STREET = "street-material-preview.glb"


def surface_pass(site, parent, out, ref, pins):
    for k, h in pins.items():
        pinned(ref / (k + ".jpg"), h)
    arm = Image.open(ref / "arm.jpg")
    asphalt = material(
        "Asphalt 02 • Rob Tuytel • Poly Haven CC0",
        baseColorTexture=Image.open(ref / "Diffuse.jpg"),
        normalTexture=Image.open(ref / "nor_gl.jpg"),
        metallicRoughnessTexture=arm,
        occlusionTexture=arm,
        metallicFactor=0,
        roughnessFactor=1.0,
    )
    mats = {"asphalt": asphalt, **{k: proxy(k) for k in ["slab", "moss", "masonry"]}}
    area = substring(site.line, 95, 801).buffer(31, cap_style="flat")
    shapely.prepare(area)
    site.report["surface"] = {}
    for part, _, _ in site.parts:
        rel = Path(part["id"]) / STREET
        old = verified_scene(parent / rel, part["street_sha256"])
        target = trimesh.Scene()
        groups = {k: [] for k in mats}
        for tag, g in old.geometry.items():
            kind = tag.split()[0]
            if kind not in {
                "road",
                "unclassified",
                "pedestrian",
                "planted",
                "wall_evidence",
            }:
                add(target, g, tag)
                continue
            pts = shapely.points(g.triangles_center[:, [0, 2]])
            active = shapely.covers(area, pts)
            # Paving labels also include the steep survey collar on the uphill
            # side. Only change the visual finish outside the riding strip.
            steep = (np.abs(g.face_normals[:, 1]) < 0.938) & (
                shapely.distance(pts, site.line) > 3.2
            )
            finish = {
                "road": "asphalt",
                "pedestrian": "slab",
                "wall_evidence": "masonry",
            }.get(kind, "moss")
            for name, mask in [
                (finish, active & ~steep),
                ("masonry" if kind == "road" else "moss", active & steep),
            ]:
                if mask.any():
                    groups[name].append(
                        obj.surface(
                            g.triangles[mask].reshape(-1, 3),
                            np.arange(mask.sum() * 3).reshape(-1, 3),
                        )
                    )
            if (~active).any():
                keep = g.copy()
                keep.update_faces(~active)
                keep.remove_unreferenced_vertices()
                add(target, keep, tag)
        counts = {}
        for name, meshes in groups.items():
            if meshes:
                g = trimesh.util.concatenate(meshes)
                counts[name] = len(g.faces)
                add(
                    target,
                    projected(g, mats[name], 3.0 if name == "asphalt" else 3.8),
                    "Viale " + name,
                )
        if not counts.get("asphalt"):
            raise ValueError(f"No road for {rel}")
        result = glb(out / rel, target)
        new = verified_scene(out / rel, result["sha256"])

        def keys(scene):
            return Counter(
                k for g in scene.geometry.values() for k in face_keys(g.triangles)
            )

        if keys(old) != keys(new):
            raise ValueError("ground face multiset mismatch")
        site.report["surface"][part["id"]] = dict(
            result, faces=counts, identical_faces=True
        )
        part["street_sha256"] = result["sha256"]


def facade_edges(site):
    # Recover each surveyed quad, including both top levels. The original
    # exporter makes adjacent triangle pairs, even along segmented façades.
    ids = site.departure["building_fids"]
    edges = shapely.STRtree([site.volume[i].boundary for i in ids])
    shapely.prepare(site.occupied)
    for k in ["plaster", "pale_plaster", "warm_plaster"]:
        for first, second in site.old.geometry[k].triangles.reshape(-1, 2, 3, 3):
            a, b = first[:2, [0, 2]]
            c = (a + b) * 0.5
            size = np.linalg.norm(b - a)
            if size < 2.6:
                continue
            p = Point(c)
            s = site.line.project(p)
            if not 103 < s < 711 or site.line.distance(p) > 35:
                continue
            fid = ids[edges.nearest(p)]
            if site.volume[fid].boundary.distance(p) > 0.003:
                raise ValueError("shell registration")
            t, n = frame(a, b)
            if site.occupied.covers(Point(c + 0.18 * n)):
                n = -n
            if site.occupied.covers(Point(c + 0.18 * n)):
                continue
            # Include visible returns around corners, reject rear elevations.
            if (np.array(site.line.interpolate(s).coords[0]) - c) @ n < -2.5:
                continue
            if fid in [2136, 22676, 1358, 16449]:
                continue
            low = max(first[:2, 1])
            top = min(first[2, 1], second[2, 1])
            if top - low < 3.2:
                continue
            yield fid, s, a, b, c, t, n, low, top


def residence(site, edge):
    fid, s, a, b, c, t, n, low, top = edge
    length = np.linalg.norm(b - a)
    site.facade(c, t, n)
    B = site.box
    near = site.line.distance(Point(c)) < 18
    service = fid in {7088, 16063, 10404, 11606, 15874, 23727, 19051, 10390}
    pitch = 3.45 if fid in {2089, 23193, 6440, 8592, 6875, 23088} else 3.04
    levels = max(1, min(6, int((top - low - 0.27) / pitch)))
    bays = max(1, int(length / (3.4 if service else pitch - 0.22)))
    step = (top - low - 0.32) / levels
    site.report["detailed_edges"].append(
        [fid, round(s, 2), round(length, 2), bays, levels]
    )
    # Small changes of trim and finish are inferred. Keep the actual roof.
    for y, h, d, k in [
        (top - 0.4, 0.17, 0.27, "trim"),
        (top - 0.23, 0.16, 0.46, "wood"),
        (top - 0.098, 0.12, 0.56, "roof"),
        (low + 0.39, 0.77, 0.13, "stone"),
    ]:
        B(k, 0, y, 0.045, length + 0.09, h, d)
    if levels > 1:
        B("trim", 0, low + step, 0.084, length, 0.145, 0.27)
    for side in [-1, 1]:
        x = side * (length * 0.5 - 0.16)
        B("trim", x, (low + top) * 0.5, 0.061, 0.295, top - low, 0.142)
        if side == 1 and near:
            site.rod("wood", (x, low, 0.23), (x, top - 0.25, 0.23), 0.052)
    for i in range(bays):
        x = ((i + 0.5) / bays - 0.5) * length
        for j in range(levels):
            y = low + step * (j + 0.53)
            if not j and (service or (bays > 1 and i == bays // 2 and near)):
                w = min(3.28 if service else 1.75, length / bays - 0.44)
                h = min(2.84, step - 0.4)
                B("trim", x, low + h * 0.5, 0.1, w + 0.31, h + 0.29, 0.21)
                B("shadow", x, low + h * 0.5, 0.218, w + 0.08, h + 0.1, 0.061)
                B("wood" if fid % 2 else "gate", x, low + h * 0.5, 0.258, w, h, 0.054)
                if service:
                    for z in np.arange(0.22, h, 0.29):
                        B("iron", x, low + z, 0.29, w, 0.027, 0.023)
                else:
                    for side in [-1, 1]:
                        B(
                            "glass",
                            x + side * w * 0.24,
                            low + h * 0.72,
                            0.3,
                            w * 0.39,
                            h * 0.42,
                            0.044,
                        )
                        B(
                            "brass",
                            x + side * 0.11,
                            low + 1.02,
                            0.332,
                            0.045,
                            0.23,
                            0.053,
                        )
                continue
            if near and j < 3 and length / bays > 2.65:
                site.window(x, y, i + fid, j)
            else:
                B("trim", x, y, 0.084, 1.37, 2.01, 0.176)
                B("sky" if (i + j) % 3 else "glass", x, y, 0.191, 1.1, 1.77, 0.066)
                B("white", x, y, 0.25, 0.055, 1.79, 0.042)
                B("trim", x, y - 0.97, 0.153, 1.48, 0.126, 0.346)
                if fid % 4:
                    for dx in [-0.89, 0.89]:
                        B(
                            "gate" if fid % 2 else "sage",
                            x + dx,
                            y,
                            0.14,
                            0.53,
                            1.84,
                            0.11,
                        )
            if j == 1 and bays > 2 and i == bays // 2 and not service:
                B("trim", x, y - 1.11, 0.45, 2.46, 0.19, 1.02)
                B("iron", x, y + 0.01, 0.89, 2.38, 0.074, 0.066)
                for dx in np.linspace(-1.16, 1.16, 17):
                    B("iron", x + dx, y - 0.53, 0.89, 0.033, 1.07, 0.037)
                for side in [-1, 1]:
                    B("iron", x + side * 1.16, y + 0.01, 0.48, 0.052, 0.072, 0.84)


def replace_context(site, out, m, edges):
    # Remove only legacy decorations lying against a replacement edge.
    # The window boxes were split by material at triangle granularity.
    lines = [LineString([e[2], e[3]]) for e in edges]
    lines.extend(site.volume[i].boundary for i in [2136, 22676, 1358, 16449])
    index = shapely.STRtree(lines)
    trunks = (
        site.old.geometry["tree_trunk"]
        .triangles_center[:, [0, 2]]
        .reshape(-1, 28, 2)
        .mean(axis=1)
    )
    treeline = shapely.line_locate_point(site.line, shapely.points(trunks))
    replace = (
        (treeline > 92)
        & (treeline < 777)
        & (shapely.distance(site.line, shapely.points(trunks)) < 32)
    )
    result = trimesh.Scene()
    for tag, g in site.old.geometry.items():
        xy = g.triangles_center[:, [0, 2]]
        keep = np.ones(len(xy), dtype=bool)
        if tag in {"glazing", "shutter", "stone_trim", "roadside kerbstone"}:
            ids, _ = index.query(shapely.points(xy), predicate="dwithin", distance=0.24)
            keep[ids] = False
        if tag.startswith("tree_"):
            stride = {"tree_trunk": 28, "tree_crown": 80, "tree_crown_shade": 160}[tag]
            keep = np.repeat(~replace, stride)
        if not keep.any():
            continue
        if not keep.all():
            g.update_faces(keep)
            g.remove_unreferenced_vertices()
        if tag == "vault":
            g = projected(g, proxy("masonry"), 3.65)
        if tag in {"plaster", "warm_plaster", "pale_plaster"}:
            along = shapely.line_locate_point(site.line, shapely.points(xy))
            selected = (along > 103) & (along < 711)
            if selected.any():
                tint = {
                    "plaster": [0.98, 0.83, 0.66, 1.0],
                    "warm_plaster": [0.96, 0.68, 0.5, 1.0],
                    "pale_plaster": [0.95, 0.99, 0.97, 1.0],
                }
                mat = proxy("plaster")
                mat.baseColorFactor = tint[tag]
                add(
                    result,
                    projected(obj.surface(g.vertices, g.faces[selected]), mat, 4.2),
                    "Viale " + tag,
                )
                g.update_faces(~selected)
                g.remove_unreferenced_vertices()
        if len(g.faces):
            add(result, g, tag)
    packet = glb(out / "funicolare-bassa.glb", result)
    m["departure_sha256"] = packet["sha256"]
    site.report["departure"] = packet
    return trunks[replace]


def trees(site, trunks):
    ids = list(site.features["ALBERO"])
    points = [site.features["ALBERO"][i] for i in ids]
    tree = shapely.STRtree(points)
    for xy in trunks:
        idx = tree.nearest(Point(xy))
        fid = ids[idx]
        if (
            points[idx].distance(Point(xy)) > 0.01
            or fid not in site.departure["tree_fids"]
        ):
            raise ValueError("tree alignment")
        site.report["trees"].append(fid)
        y = site.ground(xy[None])[0]
        height = 6.9 + fid % 9 * 0.43
        base = np.array([xy[0], y, xy[1]])
        site.cylinder("bark", base - [0, 0.18, 0], base + [0, height * 0.68, 0], 0.217)
        if points[idx].distance(site.line) < 12:
            site.colliders.append(site.groups["bark"][-1])
        for angle in site.rng.uniform(0, np.pi * 2, 5):
            tip = base + np.array(
                [
                    np.sin(angle) * 1.76,
                    height * 0.79 + site.rng.uniform(-0.63, 1.28),
                    np.cos(angle) * 1.76,
                ]
            )
            site.cylinder("bark", base + [0, height * 0.39, 0], tip, 0.104)
            site.bush(tip[[0, 2]], tip[1], 1.88, 4)
        site.bush(xy, y + height, 1.71, 4)
    site.leaf_cards()
    site.cards = []


def collision(site, parent, out, m):
    geo = trimesh.util.concatenate(site.colliders)
    tri = geo.triangles.astype("f4").astype(float)
    vertical = trimesh.triangles.cross(tri)[:, 1] == 0
    selected = tri[vertical]
    distances = shapely.distance(
        site.line, shapely.points(selected[:, :, [0, 2]].reshape(-1, 2))
    )
    if distances.min() < 2.6:
        raise ValueError("inside riding envelope")
    return {
        "added": append_faces(parent, out, m, selected),
        "min_vertex_offset_m": float(distances.min()),
        "sha256": m["castle_facade_sha256"],
    }


def verge(site, s, side):
    # Use the first road boundary on the relevant side. Where two stacked
    # levels share a paving polygon, bound the curb by the slope transition.
    centre, _t, n = site.path(s)
    ray = LineString([centre, centre + side * n * 14])
    pts = shapely.get_coordinates(site.roadplan.boundary.intersection(ray))
    width = min([abs((p - centre) @ n) for p in pts] + [14.0])
    if side < 0 and 241 < s < 440:
        width = min(width, 3.98)
    return width


def kerbs(site):
    # Narrow visible coping only, no additional support surfaces.
    for side in (-1, 1):
        previous = None
        for s in np.arange(96.0, 776.0, 1.25):
            width = verge(site, s, side)
            p = site.path(s, side * (width + 0.085))[0]
            y = site.ground(p[None])[0]
            if previous is not None and 2.7 < width < 9.5:
                a, h = previous
                run = np.linalg.norm(p - a)
                if 0.8 < run < 1.46 and abs(h - y) < 0.26:
                    xy = np.array([a, p])
                    heights = np.array([h, y])
                    site.groups["trim"].append(beam(xy, heights - 0.033, 0.154, 0.208))
                    site.groups["stone"].append(beam(xy, heights - 0.065, 0.15, 0.248))
                    site.count["kerbs"] += 1
            previous = p, y


def boundary(site, start, end, side, offset, height, rail=False, hedge=False):
    # Continuous sloped masonry between paired points grounded on both ends.
    # Bridge parapets track the road edge, well clear of the arch opening.
    points = []
    for s in np.linspace(start, end, 1 + int(np.ceil((end - start) / 2.15))):
        width = offset if offset else verge(site, s, side) + 1.85
        points.append(site.path(s, side * width)[0])
    points = np.array(points)
    base = site.ground(points)
    for i, (a, b) in enumerate(itertools.pairwise(points)):
        if np.linalg.norm(b - a) > 3 or abs(base[i] - base[i + 1]) > 1.0:
            continue
        middle = (a + b) * 0.5
        if site.occupied.distance(Point(middle)) < 0.32:
            continue
        pair = points[i : i + 2]
        y = base[i : i + 2]
        crest = y + height
        body = beam(pair, crest - (height + 0.57) / 2, height + 0.57, 0.43)
        site.groups["masonry"].append(body)
        site.colliders.append(body)
        site.groups["stone"].append(beam(pair, crest + 0.035, 0.12, 0.527))
        site.groups["trim"].append(beam(pair, crest + 0.112, 0.071, 0.545))
        site.count["wall_sections"] += 1
        t, n = frame(a, b)
        site.facade(middle, t, n)
        length = np.linalg.norm(b - a)
        if height > 1.4:
            site.box("shadow", 0, y.mean() + 0.54, -side * 0.22, 0.095, 0.13, 0.025)
            if i % 3 == 0:
                site.box(
                    "masonry",
                    0,
                    y.mean() + height * 0.5,
                    -side * 0.23,
                    0.49,
                    height + 0.39,
                    0.26,
                )
                site.box(
                    "roof", 0, crest.mean() + 0.23, -side * 0.14, 0.57, 0.125, 0.73
                )
        if rail:
            for dy in [0.26, 1.04]:
                site.groups["iron"].append(beam(pair, crest + dy, 0.047, 0.061))
            for u in np.arange(0, 1, 0.1):
                site.box(
                    "iron",
                    length * (u - 0.5),
                    crest @ np.array([1 - u, u]) + 0.61,
                    0,
                    0.065 if not u else 0.026,
                    0.94,
                    0.045,
                )
        if hedge:
            site.bush(
                middle + n * side * 0.66,
                crest.mean() + 0.54,
                0.98 if height < 2 else 1.32,
                6,
            )


def lighting(site):
    # Pendant fixtures and feeder wires like those in the gate photograph.
    for s in [121, 166, 212, 257, 307, 359, 412, 466, 521, 572, 619, 669, 716]:
        width = verge(site, s, 1) + 0.67
        c, t, n = site.path(s, width)
        if site.occupied.distance(Point(c)) < 0.45:
            continue
        site.facade(c, t, -n)
        y = site.ground(c[None])[0]
        site.rod("iron", (0, y - 0.14, 0), (0, y + 6.59, 0), 0.067)
        site.colliders.append(site.groups["iron"][-1])
        site.rod("iron", (0, y - 0.07, 0), (0, y + 0.61, 0), 0.127)
        reach = min(3.13, width - 0.35)
        site.rod("iron", (0, y + 6.44, 0), (0, y + 6.86, reach), 0.052)
        site.rod("iron", (0, y + 5.66, 0), (0, y + 6.72, reach * 0.68), 0.032)
        site.rod("iron", (0, y + 6.46, reach), (0, y + 6.86, reach), 0.054)
        site.rod("iron", (0, y + 6.35, reach), (0, y + 6.47, reach), 0.304)
        site.rod("white", (0, y + 6.22, reach), (0, y + 6.35, reach), 0.225)
        site.count["lamps"] += 1
    # Suspended light on the final approach.
    c, t, n = site.path(766)
    site.facade(c, n, -t)
    y = site.ground(c[None])[0] + 7.24
    for side in [-1, 1]:
        site.rod("iron", (0, y, 0), (side * 11, y + 0.52, 0), 0.016)
    site.rod("iron", (0, y, 0), (0, y - 0.31, 0), 0.049)
    site.rod("iron", (0, y - 0.45, 0), (0, y - 0.3, 0), 0.31)
    site.rod("white", (0, y - 0.55, 0), (0, y - 0.45, 0), 0.213)


def gates_and_signs(site):
    B = site.box
    for s, width in [(149, 4.52), (175, 4.32), (290, 4.75), (488, 4.83), (562, 5.16)]:
        c, t, n = site.path(s, -width)
        y = site.ground(c[None])[0]
        site.facade(c, t, n)
        B("shadow", 0, y + 1.23, 0, 3.91, 2.77, 0.16, True)
        for side in [-1, 1]:
            B("masonry", side * 2.03, y + 1.37, 0, 0.48, 3.32, 0.68, True)
            B("trim", side * 2.03, y + 3.09, 0, 0.61, 0.18, 0.84)
            B("gate", side * 0.9, y + 0.49, 0.1, 1.77, 1.53, 0.1)
        for x in np.linspace(-1.74, 1.74, 27):
            B("iron", x, y + 1.82, 0.15, 0.047, 1.6 - 0.158 * x * x, 0.06)
        for h in [0.22, 1.15, 2.08]:
            B("iron", 0, y + h, 0.184, 3.6, 0.062, 0.08)
        B("brass", 0.15, y + 0.94, 0.248, 0.18, 0.069, 0.094)
    # Right-hand guide posts and museum board visible in g2/g3.
    for s in np.arange(757.3, 776.5, 2.02):
        d = np.interp(s, [757, 769, 776], [4.13, 3.61, 2.98])
        c, t, n = site.path(s, d)
        y = site.ground(c[None])[0]
        site.facade(c, n, -t)
        site.rod("iron", (0, y - 0.12, 0), (0, y + 0.94, 0), 0.079)
        site.colliders.append(site.groups["iron"][-1])
        for h, r, k in [
            (0.04, 0.13, "black"),
            (0.71, 0.086, "white"),
            (0.86, 0.102, "black"),
            (0.94, 0.094, "iron"),
        ]:
            site.rod(k, (0, y + h, 0), (0, y + h + 0.072, 0), r)
        site.count["bollards"] += 1
    c, t, n = site.path(774.1, 4.12)
    site.facade(c, n, -t)
    y = site.ground(c[None])[0]
    B("iron", 0, y + 0.91, 0, 0.68, 2.03, 0.185, True)
    site.label(
        "Porta S. Agostino",
        0,
        y + 1.55,
        0.105,
        0.62,
        0.31,
        (28, 34, 41),
        (241, 231, 201),
        98,
    )
    for h in [1.32, 0.82]:
        B("sky", 0, y + h - 0.139, 0.111, 0.52, 0.264, 0.021)
        for j in range(3):
            B(
                "trim",
                -0.04,
                y + h - 0.314 - 0.042 * j,
                0.108,
                0.41 - j * 0.06,
                0.014,
                0.025,
            )
    # Crossing sign and traffic head from the oblique villa view.
    for s, side in [(245, -1), (239, 1)]:
        c, t, n = site.path(s, side * 4.68)
        site.facade(c, n * side, -t * side)
        y = site.ground(c[None])[0]
        site.rod("stone", (0, y - 0.16, 0), (0, y + 3.14, 0), 0.058)
        site.colliders.append(site.groups["stone"][-1])
        B("white", 0, y + 3.05, 0, 0.68, 0.68, 0.075)
        B("blue", 0, y + 3.05, 0.045, 0.62, 0.62, 0.021)
        site.patch(
            "white",
            [(-0.276, y + 2.84, 0.06), (0.276, y + 2.84, 0.06), (0, y + 3.31, 0.06)],
        )
        for a, b in [
            ((0, 0.09), (0, -0.06)),
            ((0, 0.035), (-0.084, -0.01)),
            ((0, -0.06), (0.082, -0.15)),
            ((0, -0.06), (-0.064, -0.15)),
        ]:
            site.rod(
                "black",
                (a[0], y + 3.05 + a[1], 0.071),
                (b[0], y + 3.05 + b[1], 0.071),
                0.021,
            )
        site.rod("black", (0, y + 3.18, 0.06), (0, y + 3.18, 0.087), 0.038)
        B("iron", 0, y + 2.32, 0.09, 0.26, 0.68, 0.21)
        for i, k in enumerate(["gate", "wood", "wine"]):
            site.rod(
                k, (0, y + 2.12 + i * 0.2, 0.2), (0, y + 2.12 + i * 0.2, 0.235), 0.084
            )
    strips = []
    for x in np.arange(-3.23, 3.85, 0.78):
        strips.append(
            LineString([site.path(s, x)[0] for s in [240.5, 243.5]]).buffer(
                0.2, cap_style="flat"
            )
        )
    for s in np.arange(754, 775, 2.65):
        strips.append(
            LineString([site.path(s, -5.7)[0], site.path(s + 1.43, -3.37)[0]]).buffer(
                0.215, cap_style="flat"
            )
        )
    for side in [-1, 1]:
        pts = [
            site.path(s, side * np.interp(s, [747, 763, 777], [4.4, 3.62, 2.63]))[0]
            for s in np.arange(747, 778, 1)
        ]
        strips.append(LineString(pts).buffer(0.065, cap_style="flat"))
    obj.drape_paint(strips, site.road, site.groups)
    site.groups["white"].extend(site.groups.pop("paint"))


def public_realm(site):
    kerbs(site)
    lighting(site)
    gates_and_signs(site)
    for a, b, d, h in [
        (107, 147, 4.97, 2.47),
        (151, 173, 4.8, 2.68),
        (177, 194, 4.67, 1.63),
        (195, 240, 4.63, 3.54),
        (244, 288, 4.91, 4.16),
        (292, 369, 4.99, 3.55),
        (370, 434, 5.12, 3.31),
        (439, 486, 5.13, 2.36),
        (490, 501, 5.29, 1.77),
        (524, 539, 6.52, 1.74),
        (545, 560, 5.29, 1.87),
        (564, 598, 5.35, 2.17),
        (616, 629, 5.22, 1.42),
        (633, 650, 5.49, 1.51),
        (676, 712, 5.6, 0.89),
    ]:
        boundary(site, a, b, -1, d, h, rail=h < 3, hedge=True)
    for a, b, d in [
        (106, 174, 8.36),
        (184, 211, 8.36),
        (215, 254, 8.02),
        (258, 354, 8.64),
        (374, 399, 7.88),
        (412, 477, 7.92),
        (496, 514, 12.65),
        (532, 542, 8.83),
        (561, 576, 10.36),
        (593, 605, 8.2),
        (671, 719, 7.33),
    ]:
        boundary(site, a, b, 1, d, 0.68, rail=True, hedge=True)
    boundary(site, 739, 775, -1, 0, 0.79)
    bridge(site)
    garden_rows(site)
    site.leaf_cards()
    site.cards = []


def bridge(site):
    # The physical collar slopes down before the DBGT pavement edge.
    # Place the parapet inside this limit. No second approximation of a deck.
    stations = np.arange(739, 778, 1.0)
    xy = np.array(
        [
            site.path(s, np.interp(s, [739, 766, 774, 777], [5.3, 4.91, 4.62, 6.96]))[0]
            for s in stations
        ]
    )
    y = site.ground(np.array([site.path(s)[0] for s in stations]))
    for i in range(len(xy) - 1):
        segment = xy[i : i + 2]
        top = y[i : i + 2] + 0.68
        wall = beam(segment, top - 2.53, 5.06, 0.53)
        site.groups["masonry"].append(wall)
        site.colliders.append(wall)
        site.groups["trim"].append(beam(segment, top + 0.051, 0.143, 0.61))
        if i % 4 == 0:
            site.facade(segment.mean(axis=0), *frame(*segment))
            site.box("stone", 0, top.mean() - 0.42, 0, 0.45, 1.17, 0.71)
            site.box("trim", 0, top.mean() + 0.18, 0, 0.51, 0.1, 0.76)
    for s, side in [(744, 1), (760, 1), (761, -1), (770, -1), (774, 1)]:
        c, t, n = site.path(s, side * 11.6)
        y = site.ground(c[None])[0]
        site.facade(c, t, n)
        site.rod("bark", (0, y - 0.3, 0), (0, y + 7.8, 0), 0.24)
        for a in np.linspace(0, 2 * np.pi, 8, endpoint=False):
            xz = c + 2.67 * np.array([np.cos(a), np.sin(a)])
            site.cylinder(
                "bark", site.point(0, y + 4.4, 0), [xz[0], y + 8.1, xz[1]], 0.112
            )
            site.bush(xz, y + 8.4, 2.37, 8)
        site.bush(c, y + 10.52, 2.17, 11)


def garden_rows(site):
    # Survey lines give the extent of vegetation. Species, height and
    # individual plants are estimated from the orthophoto.
    for fid in [472, 672, 1290, 608, 1972]:
        line = site.features["FIL_AL"][fid]
        for s in np.arange(0, line.length, 1.82):
            c = np.array(line.interpolate(s).coords[0])
            if (
                site.line.distance(Point(c)) > 16
                or site.occupied.distance(Point(c)) < 0.32
            ):
                continue
            y = site.ground(c[None])[0]
            site.bush(c, y + 0.97, 1.19, 7)
            if int(s / 1.82) % 3 == 0:
                site.cylinder(
                    "bark", [c[0], y - 0.12, c[1]], [c[0], y + 4.68, c[1]], 0.143
                )
                site.bush(c, y + 4.9, 2.25, 18)
                site.bush(c, y + 6.6, 1.62, 12)
            site.count["garden_clusters"] += 1


def roofs(site, ids):
    # Modest tile hips only on simple convex portions with a reliable eave.
    # Use the exact edge heights and a common crest, no speculative roof scan.
    if not hasattr(site, "roof_ids"):
        site.roof_ids = set()
    g = site.old.geometry["terracotta"]
    points = g.vertices[:, [0, 2]]
    for fid in sorted(ids - site.roof_ids):
        poly = site.volume[fid]
        if poly.area < 35 or poly.area / poly.convex_hull.area < 0.89:
            continue
        middle = poly.centroid
        if not poly.contains(middle):
            continue
        ring = shapely.get_coordinates(poly)
        if len(ring) != len(shapely.get_coordinates(poly.convex_hull)) and not all(
            poly.buffer(0.001).covers(LineString([middle, p])) for p in ring
        ):
            continue
        boundary = shapely.get_parts(poly)
        if len(boundary) != 1 or len(boundary[0].interiors):
            continue
        h = []
        for xy in ring:
            elevations = g.vertices[np.linalg.norm(points - xy, axis=1) < 0.001, 1]
            if not len(elevations):
                break
            h.append(max(elevations))
        if len(h) != len(ring) or np.ptp(h) > 2.3:
            continue
        contour = np.column_stack([ring[:, 0], np.array(h) + 0.015, ring[:, 1]])
        peak = [middle.x, max(h) + min(2.06, poly.area**0.5 * 0.136), middle.y]
        tris = np.array(
            [
                [a, b, peak]
                for a, b in itertools.pairwise(contour)
                if np.linalg.norm(a - b) > 0.03
            ]
        )
        roof = obj.surface(
            tris.reshape(-1, 3), np.arange(tris.size // 3).reshape(-1, 3)
        )
        site.groups["roof"].append(roof)
        site.roof_ids.add(fid)
        site.count["roof_caps"] += 1

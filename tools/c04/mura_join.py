# SPDX-License-Identifier: GPL-3.0-only
"""Dress the pinned Colle Aperto arrival and the exposed retaining foot."""

from collections import Counter

import numpy as np
import shapely
import trimesh
from shapely.geometry import LineString, Point

from tools.c04 import viale_street as street
from tools.c04.funicolare import frame, projected, proxy
from tools.c04.roadside_geometry import beam, face_keys
from tools.c04.roadside_pass import add, glb, verified_scene


def arrival(s, base, out, m, asphalt):
    part = next(p for p in m["parts"] if p["id"] == "colle-aperto")
    old = verified_scene(base / part["id"] / street.STREET, part["street_sha256"])
    new = trimesh.Scene()
    zone = s.line.buffer(47).union(Point(90, 95).buffer(48))
    mats = {
        "road": asphalt,
        "pedestrian": proxy("cobbles"),
        "unclassified": proxy("moss"),
        "wall_evidence": proxy("masonry"),
        "conflict": proxy("slab"),
    }
    wall = proxy("plaster")
    wall.baseColorFactor = [0.93, 0.78, 0.62, 1.0]
    vertices = old.geometry["tree_trunk"].vertices.reshape(-1, 18, 3)
    xy = vertices.mean(axis=1)[:, [0, 2]]
    replace = shapely.covers(zone, shapely.points(xy))
    for tag, g in old.geometry.items():
        if tag.startswith("Ground_"):
            kind = tag.removeprefix("Ground_")
            active = shapely.covers(zone, shapely.points(g.triangles_center[:, [0, 2]]))
            if active.any():
                for selected, mat in [(True, mats[kind]), (False, None)]:
                    keep = g.copy()
                    keep.update_faces(active == selected)
                    keep.remove_unreferenced_vertices()
                    if len(keep.faces):
                        add(
                            new,
                            projected(keep, mat, 3 if kind == "road" else 3.65)
                            if selected
                            else keep,
                            tag + (" Mura" if selected else ""),
                        )
                continue
        if tag.startswith("UN_VOL_") and zone.intersects(
            shapely.box(*g.bounds[:, [0, 2]].ravel())
        ):
            fid = int(tag.split("_")[2])
            tower = fid == 26619
            roof = np.abs(g.face_normals[:, 1]) > 0.5
            sides = g.triangles[~roof]
            if len(sides) % 2:
                raise ValueError("arrival wall mesh")
            if roof.any():
                cap = trimesh.Trimesh(g.vertices.copy(), g.faces[roof], process=False)
                cap.vertices[:, 1] += 0.019
                s.groups["roof"].append(cap)
            for a, b in sides.reshape(-1, 2, 3, 3):
                start, end = a[:2, [0, 2]]
                c = (start + end) * 0.5
                length = np.linalg.norm(end - start)
                if length < 2.8:
                    continue
                t, n = frame(start, end)
                if s.occupied.covers(Point(c + 0.18 * n)):
                    n = -n
                if s.occupied.covers(Point(c + 0.18 * n)):
                    continue
                low = max(a[:2, 1])
                top = min(a[2, 1], b[2, 1])
                if tower:
                    s.facade(c, t, n)
                    for dx in [-0.27, 0.27]:
                        for j in range(5):
                            s.box(
                                "shadow",
                                length * dx,
                                top - 2.8 - j * 4.43,
                                0.04,
                                0.47,
                                0.95,
                                0.18,
                            )
                    for j in range(9):
                        s.box(
                            "shadow",
                            length * (j - 4) * 0.1,
                            top - 0.69,
                            0.04,
                            0.146,
                            0.19,
                            0.12,
                        )
                    s.box("stone", 0, top - 0.14, 0.035, length, 0.22, 0.33)
                elif (
                    top - low > 3.1
                    and zone.contains(Point(c))
                    and (np.array([134, 115]) - c) @ n > 0
                ):
                    street.residence(
                        s,
                        (fid, s.line.project(Point(c)), start, end, c, t, n, low, top),
                    )
            # The original shell already contains the caps.
            g = projected(g, proxy("masonry") if tower else wall, 3.8)
        if tag == "tree_trunk":
            for p in xy[replace]:
                h = s.ground(p[None])[0]
                s.cylinder(
                    "bark", [p[0], h - 0.19, p[1]], [p[0], h + 5.23, p[1]], 0.167
                )
                for angle in np.linspace(0, 2 * np.pi, 4, endpoint=False):
                    tip = p + np.array([np.sin(angle), np.cos(angle)]) * 1.52
                    s.cylinder(
                        "bark",
                        [p[0], h + 2.67, p[1]],
                        [tip[0], h + 5.72, tip[1]],
                        0.088,
                    )
                    s.bush(tip, h + 5.56, 1.87, 5)
                s.bush(p, h + 7.61, 1.98, 7)
                s.count["arrival_trees"] += 1
        if tag.startswith("tree_"):
            keep = g.copy()
            keep.update_faces(np.repeat(~replace, 32 if tag == "tree_trunk" else 80))
            keep.remove_unreferenced_vertices()
            if len(keep.faces):
                add(new, keep, tag)
        else:
            add(new, g, tag)
    path = out / "mura-arrival.glb"
    info = glb(path, new)

    def keys(scene):
        return Counter(
            k
            for tag, g in scene.geometry.items()
            if not tag.startswith("tree_")
            for k in face_keys(g.triangles)
        )

    if keys(
        verified_scene(base / part["id"] / street.STREET, part["street_sha256"])
    ) != keys(verified_scene(path, info["sha256"])):
        raise ValueError("Colle geometry")
    s.report["arrival"] = dict(
        info, unchanged_ground_and_shell_faces=True, source=part["street_sha256"]
    )
    m["mura_arrival_sha256"] = info["sha256"]
    # Dress the two returns visible from the last bend, using the mapped
    # endpoints of the retained landmark, independent of DBGT shell IDs.
    facade = s.colle.geometry["Marianna_mapped_footprint"]
    pts = facade.vertices[:, [0, 2]]
    for start, end in [
        ([109.36, 129.4], [125.3, 121.73]),
        ([125.3, 121.73], [116.66, 103.89]),
    ]:
        a, b = [pts[np.argmin(np.linalg.norm(pts - q, axis=1))] for q in (start, end)]
        t, n = frame(a, b)
        mid = (a + b) * 0.5
        s.facade(mid, t, n)
        length = np.linalg.norm(b - a)
        s.box("intonaco", 0, 12.58, 0.04, length, 9.81, 0.16)
        s.box("stone", 0, 8.48, 0.13, length, 1.67, 0.17)
        s.box("roof", 0, 17.41, 0.2, length + 0.4, 0.23, 0.54)
        for x in np.linspace(-length * 0.39, length * 0.39, 5):
            for y in (12.81, 15.82):
                s.box("trim", x, y, 0.17, 1.58, 2.38, 0.19)
                s.box("sky", x, y, 0.28, 1.32, 2.19, 0.08)
                s.box("white", x, y, 0.36, 0.069, 2.18, 0.06)
                for side in (-1, 1):
                    s.box("gate", x + side * 0.99, y, 0.19, 0.56, 2.16, 0.145)
            s.box("wood", x, 9.87, 0.22, 1.91, 2.56, 0.18)
            s.box("glass", x, 10.02, 0.34, 1.69, 2.24, 0.088)
    for z in np.arange(1570.0, 1660.0, 6.0):
        p, t, n = s.path(z, -8.4)
        if s.occupied.distance(Point(p)) < 0.8 or s.roadplan.distance(Point(p)) < 1:
            continue
        h = s.ground(p[None])[0]
        s.bush(p, h + 1.12, 1.89, 12)
        s.count["hedge_clusters"] += 1
    # The commercial frontage beneath the two mapped balconies.
    g = s.colle.geometry["Marianna_balcony_1"]
    c = g.bounds.mean(axis=0)
    t = np.array([0.432, 0.902])
    n = t[::-1] * [1, -1]
    s.facade(c[[0, 2]], t, n)
    for x in [-3.35, 0, 3.35]:
        s.box("wood", x, 9.96, -0.42, 3.04, 3.02, 0.16)
        s.box("glass", x, 9.95, -0.31, 2.77, 2.88, 0.16)
        s.box("brass", x, 9.95, -0.18, 0.075, 2.9, 0.064)
        s.patch(
            "wine",
            [
                (x - 1.6, 11.44, -0.45),
                (x + 1.6, 11.44, -0.45),
                (x + 1.6, 10.99, 1.16),
                (x - 1.6, 10.99, 1.16),
            ],
        )
    s.label(
        "LA MARIANNA", 0, 10.87, 1.18, 7.23, 0.42, (83, 30, 23), (247, 222, 182), 53
    )


def plinth(s):
    # At sheer banks a sloping collar may stand proud of the inferred wall.
    # Place a stone base at the actual first sharp rise of that section.
    for start, end in [(317, 460), (602, 686), (968, 1070), (1258, 1446), (1462, 1545)]:
        axes = [s.path(z) for z in np.arange(start, end, 1.0)]
        c = np.array([a[0] for a in axes])
        n = np.array([a[2] for a in axes])
        offsets = np.arange(3.55, 7.56, 0.075)
        samples = c[:, None] + n[:, None] * offsets[None, :, None]
        h = s.support(c)
        profile = s.ground(samples.reshape(-1, 2)).reshape(len(c), -1) - h[:, None]
        steep = profile > 0.28
        # The visible coping projects 19 cm out from the battered stone.
        pos = offsets[np.argmax(steep, axis=1)] - 0.19
        foot = c + n * pos[:, None]
        for j in range(len(c) - 1):
            sl = slice(j, j + 2)
            line = LineString(foot[sl])
            if (
                not steep[sl].any(axis=1).all()
                or profile[sl].max(axis=1).min() < 1.47
                or abs(pos[j] - pos[j + 1]) > 0.42
                or line.distance(s.line) < 3.42
                or line.distance(s.occupied) < 0.35
            ):
                continue
            if line.intersection(s.roadplan.buffer(-0.19)).length > 0.01:
                continue
            body = beam(foot[sl] + n[sl] * 0.098, h[sl] + 0.42, 1.28, 0.196)
            s.groups["masonry"].append(body)
            s.colliders.append(body)
            s.groups["stone"].append(
                beam(foot[sl] + n[sl] * 0.083, h[sl] + 1.11, 0.12, 0.27)
            )
            s.count["plinth_m"] += float(line.length)

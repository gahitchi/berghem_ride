# SPDX-License-Identifier: GPL-3.0-only
"""Cycle 06 • Lower station, in the surveyed frontage's right/up/out frame."""

import argparse
import itertools
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import shapely
import trimesh
from osgeo import ogr
from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import LineString, Point, shape
from shapely.ops import substring

from geo.archive import digest
from geo.world_mesh import decode
from tools.c04 import collision_condition as codec
from tools.c04 import corridor_viale_objects as obj
from tools.c04.corridor_departure import STATION, corridor_floor
from tools.c04.corridor_ground import ORIGIN, local
from tools.c04.corridor_heights import station_frame
from tools.c04.corridor_sources import DBGT, load_dtm, rows, write_json
from tools.c04.integrated_terrain import mesh_arrays, write_mesh
from tools.c04.roadside_geometry import beam, face_keys
from tools.c04.roadside_pass import DTM, add, glb, pinned, subset, verified_scene

BASE = Path("output/environment-realism-01/retained-branches")
SRC = Path("output/c04-primary-20261212")
PARENT = "2f72533d32c9286c6b8a543ebce7374e9550a1453ec16d7c6e2ec88019d28327"
MAPS = {
    "diff": "30e573c0240ee63e8c4eb6ad5d58247e501938664639888169211d96ab11c2bb",
    "nor_gl": "b574f8bfab6669250a1e8ad53e71c2c963cf3b0c2dec25f6472687966f1b84ef",
    "arm": "23859681f642cfc957a370c58970efdb68970c09d44460594ede4ee3772f7d92",
}
MID, T, N = station_frame()
FONT = "/usr/share/fonts/noto/NotoSans-Regular.ttf"
# Linear-light factors. A pale sunlit wall saturates quickly in the archived viewer.
COLORS = {
    "trim": (0.43, 0.37, 0.29),
    "shadow": (0.032, 0.023, 0.018),
    "iron": (0.037, 0.044, 0.043),
    "brass": (0.42, 0.235, 0.075),
    "gate": (0.045, 0.108, 0.073),
    "wine": (0.23, 0.037, 0.021),
    "stone": (0.26, 0.24, 0.21),
    "glass": (0.024, 0.047, 0.061),
    "sky": (0.105, 0.157, 0.18),
    "lit": (0.32, 0.19, 0.087),
    "white": (0.64, 0.61, 0.52),
    "roof": (0.23, 0.077, 0.037),
    "wood": (0.15, 0.082, 0.042),
    "blue": (0.012, 0.077, 0.32),
    "leaf": (0.045, 0.099, 0.022),
    "leaf2": (0.095, 0.148, 0.035),
    "leaf3": (0.155, 0.197, 0.052),
    "bark": (0.083, 0.058, 0.031),
    "sage": (0.083, 0.126, 0.098),
    "sand": (0.42, 0.29, 0.175),
    "red": (0.44, 0.018, 0.012),
    "black": (0.009, 0.012, 0.014),
}


def plan(x, d):
    return MID + T * x + N * d


def relative(xz):
    return (xz - MID) @ np.column_stack([T, N])


def frame(a, b):
    t = b - a
    t /= np.linalg.norm(t)
    return t, np.array([-t[1], t[0]])


def material(name, **kw):
    return trimesh.visual.material.PBRMaterial(name=name, doubleSided=True, **kw)


def textured(mesh, mat, uv):
    mesh.visual = trimesh.visual.TextureVisuals(uv=uv, material=mat)
    return mesh


def proxy(kind):
    folder = BASE / "material-library" / kind
    pins = json.loads((folder.parent / "provenance.json").read_bytes())[kind]
    images = []
    for f in ("albedo.png", "normal.png", "orm.png"):
        pinned(folder / f, pins["sha256"][f])
        images.append(Image.open(folder / f).resize((384, 384)))
    return material(
        "C06 " + kind,
        baseColorTexture=images[0],
        normalTexture=images[1],
        metallicRoughnessTexture=images[2],
        occlusionTexture=images[2],
        metallicFactor=0,
        roughnessFactor=1.0,
    )


def projected(mesh, mat, span):
    tri = mesh.triangles
    n = mesh.face_normals
    tangent = n[:, [2, 0]] * [1, -1]
    tangent /= np.maximum(np.linalg.norm(tangent, axis=1)[:, None], 1e-10)
    side = np.abs(n[:, 1:2]) < 0.7
    u = np.where(
        side, np.einsum("ijk,ik->ij", tri[:, :, [0, 2]], tangent), tri[:, :, 0]
    )
    v = np.where(side, tri[:, :, 1], -tri[:, :, 2])
    return textured(
        obj.surface(tri.reshape(-1, 3), np.arange(tri.size // 3).reshape(-1, 3)),
        mat,
        np.stack([u, v], -1).reshape(-1, 2) / span,
    )


class ArchitectureKit:
    """Metre-based façade frame, instanced shutter arrays, vegetation and material batches."""

    def facade(self, origin, t, n):
        self.o, self.t, self.n = origin, t, n

    def point(self, x, y, d):
        a, b = self.o + self.t * x + self.n * d
        return [a, self.y + y, b]

    def box(self, k, x, y, d, w, h, b, solid=False):
        g = obj.panel(self.o, self.t, self.n, (w, h, b), (x, self.y + y, d))
        self.groups[k].append(g)
        if solid:
            self.colliders.append(g)

    def label(self, text, x, y, d, w, h, bg, fg, sz=80):
        width = 1024
        height = max(64, round(width * h / w))
        legend = " " in text and x == -1.2
        im = (
            Image.new("RGBA", (width, height), (*fg, 0))
            if legend
            else Image.new("RGB", (width, height), bg)
        )
        draw = ImageDraw.Draw(im)
        font = ImageFont.truetype(FONT, sz)
        draw.text((width / 2, height / 2), text, anchor="mm", font=font, fill=fg)
        pts = [
            self.point(x + i * w / 2, y + j * h / 2, d)
            for i, j in [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        ]
        g = obj.surface(pts, [[0, 1, 2], [0, 2, 3]])
        mat = material(
            text, baseColorTexture=im, metallicFactor=0, roughnessFactor=0.87
        )
        if legend:
            mat.alphaMode = "MASK"
            mat.alphaCutoff = 0.35
        add(self.scene, textured(g, mat, [[0, 0], [1, 0], [1, 1], [0, 1]]), text)

    def cylinder(self, k, a, b, r):
        self.groups[k].append(
            trimesh.creation.cylinder(radius=r, segment=[a, b], sections=9)
        )

    def window(self, x, y, i, j):
        self.count["bays"] += 1
        B = self.box
        B("trim", x, y, 0.054, 1.42, 2.05, 0.14)
        B("black", x, y, 0.127, 1.18, 1.805, 0.048)
        B("glass" if (i + j) % 3 else "sky", x, y, 0.16, 1.053, 1.687, 0.034)
        B("white", x, y, 0.195, 0.054, 1.739, 0.045)
        B("white", x, y + 0.32, 0.195, 1.08, 0.044, 0.046)
        B("trim", x, y - 0.998, 0.121, 1.59, 0.125, 0.36)
        B("stone", x, y + 1.04, 0.135, 1.56, 0.078, 0.33)
        for side in [-1, 1]:
            dx = 0.309 if (i + 3 * j) % 7 == 1 else 0.882
            xx = x + side * dx
            k = "sage" if j % 2 else "gate"
            B(k, xx, y, 0.24, 0.53, 1.763, 0.071)
            if j < 3:
                v = np.array(self.model["vertices"])
                points = (
                    self.o + (v[:, :1] + xx) * self.t + (0.302 - v[:, 1:2]) * self.n
                )
                self.groups[k].append(
                    obj.surface(
                        np.column_stack(
                            [points[:, 0], v[:, 2] + y + self.y - 0.594, points[:, 1]]
                        ),
                        self.model["faces"],
                    )
                )
                self.count["shutter_arrays"] += 1

    def bush(self, xy, y, r, count):
        # Irregular branch clusters with a second layer of masked leaf sprays.
        for _ in range(count):
            center = np.array([xy[0], y, xy[1]]) + self.rng.normal(size=3) * r * [
                0.59,
                0.48,
                0.59,
            ]
            g = trimesh.creation.icosphere(subdivisions=0)
            g.vertices *= self.rng.uniform(0.36, 0.69, (len(g.vertices), 1)) * r
            g.apply_translation(center)
            key = self.rng.choice(["leaf", "leaf2", "leaf3"], p=[0.44, 0.41, 0.15])
            self.groups[key].append(g)
            for theta in self.rng.uniform(0, np.pi * 2, 5):
                axis = np.array([np.sin(theta), 0.19, np.cos(theta)]) * r
                up = np.array([0.18, 0.97, -0.13]) * r
                self.cards.append(
                    [
                        center + axis * i + up * j
                        for i, j in [(-1, -1), (1, -1), (1, 1), (-1, 1)]
                    ]
                )

    def leaf_cards(self):
        im = Image.new("RGBA", (192, 192), (63, 92, 37, 0))
        draw = ImageDraw.Draw(im)
        for i in range(245):
            x, y = self.rng.normal(96, 36, 2)
            if (x - 96) ** 2 + (y - 96) ** 2 > 86**2:
                continue
            green = int(self.rng.uniform(44, 119))
            draw.ellipse(
                [x - 5, y - 3, x + 5, y + 4],
                fill=(int(green * 0.68), green, int(green * 0.37), 255),
            )
        v = np.asarray(self.cards).reshape(-1, 3)
        f = np.arange(len(self.cards))[:, None] * 4 + np.array([0, 1, 2, 0, 2, 3])
        m = material(
            "Foliage",
            baseColorTexture=im,
            alphaMode="MASK",
            alphaCutoff=0.45,
            metallicFactor=0,
            roughnessFactor=0.9,
        )
        add(
            self.scene,
            textured(
                obj.surface(v, f.reshape(-1, 3)),
                m,
                np.tile([[0, 0], [1, 0], [1, 1], [0, 1]], (len(self.cards), 1)),
            ),
            "Leaf sprays",
        )

    def batch(self, prefix="C06 "):
        refs = self.root / "refs"
        for name, h in MAPS.items():
            pinned(refs / (name + ".jpg"), h)
        arm = Image.open(refs / "arm.jpg")
        masonry = material(
            "Castle Wall Variation • Poly Haven CC0",
            baseColorTexture=Image.open(refs / "diff.jpg"),
            normalTexture=Image.open(refs / "nor_gl.jpg"),
            metallicRoughnessTexture=arm,
            occlusionTexture=arm,
            metallicFactor=0,
            roughnessFactor=1.0,
        )
        plaster = proxy("plaster")
        plaster.baseColorFactor = [0.93, 0.98, 1.0, 1.0]
        for k, batch in self.groups.items():
            mesh = trimesh.util.concatenate(batch)
            if k in ["masonry", "intonaco"]:
                mesh = projected(mesh, masonry if k == "masonry" else plaster, 3.6)
            else:
                reflective = k in ("glass", "sky", "iron", "brass")
                m = material(
                    k,
                    baseColorFactor=[*COLORS[k], 1.0],
                    metallicFactor=0.27 if reflective else 0,
                    roughnessFactor=0.43 if reflective else 0.86,
                )
                mesh.visual = trimesh.visual.TextureVisuals(material=m)
            add(self.scene, mesh, prefix + k)


class Site(ArchitectureKit):
    def __init__(self, root, manifest):
        self.root = root
        self.model = json.loads((root / "model.json").read_bytes())
        self.groups = defaultdict(list)
        self.colliders = []
        self.count = Counter()
        self.rng = np.random.default_rng(20261216)
        self.scene = trimesh.Scene()
        pinned(SRC / "dbgt.gpkg", DBGT)
        pinned(
            SRC / "aerial-01/orthophoto.png",
            "f36262452490ab6183567ed0b9dd2f4748c4e52193790800f1e8aa91623e2fca",
        )
        dtm = Path("cache/dtm-probe/source-mosaic.tif")
        pinned(dtm, DTM)
        start = shape(
            json.loads((BASE / "route.geojson").read_bytes())["features"][0]["geometry"]
        )
        self.line = local(start)
        area = start.interpolate(35).buffer(80)
        self.ground, self.road, self.parts = corridor_floor(BASE, manifest, area)
        self.dtm = load_dtm(dtm, area.bounds)
        self.y = float(self.ground(plan(0, 0.45)[None])[0]) + 0.035
        ds = ogr.Open(str(SRC / "dbgt.gpkg"))
        self.features = {}
        for layer in ("UN_VOL", "AC_PED", "AC_VEI", "ALBERO", "MN_MAU_MN_MAU_SUP"):
            self.features[layer] = {
                fid: (local(shapely.force_2d(g)), attrs)
                for fid, g, attrs in rows(ds, layer, area.bounds)
            }
        for fid in STATION | {7626}:
            g, attrs = self.features["UN_VOL"][fid]
            (poly,) = shapely.get_parts(g)
            self.features["UN_VOL"][fid] = (poly, attrs)
        self.survey = {
            i: float(self.features["UN_VOL"][i][1]["UN_VOL_QE"])
            for i in sorted(STATION | {7626})
        }
        if (
            np.max(
                np.abs(
                    np.array([self.survey[i] for i in [24961, 24610, 16260]])
                    - [10.51, 7.589, 6.569]
                )
            )
            > 0.001
        ):
            raise ValueError("station extrusion changed")
        self.facade(MID, T, N)

    def station(self):
        B = self.box
        # Keep each surveyed plan. Separate the bank datum from the street level.
        for fid in [24961, 24610, 16260, 7626]:
            poly = self.features["UN_VOL"][fid][0]
            roof = self.survey[fid] - (0.55 if fid == 7626 else 0)
            xy = shapely.get_coordinates(poly.exterior)
            for a, b in itertools.pairwise(xy):
                t, n = frame(a, b)
                c = (a + b) * 0.5
                if poly.contains(Point(c + n * 0.05)):
                    n = -n
                self.facade(c, t, n)
                length = np.linalg.norm(b - a)
                x, d = relative(c)
                if fid == 24961 and abs(d) < 0.4:
                    continue
                k = "intonaco" if fid != 7626 else "sand"
                B(k, 0, roof / 2 - 1, -0.12, length + 0.01, roof + 2, 0.24, fid == 7626)
                B("trim", 0, roof - 0.18, 0.015, length + 0.12, 0.21, 0.23)
                B("iron", 0, roof - 0.035, 0.02, length + 0.12, 0.065, 0.27)
                if fid in (24610, 16260) and n @ T > 0.65 and length > 3:
                    self.shop(length, roof, fid == 24610)
            triangles = (
                shapely.get_coordinates(shapely.constrained_delaunay_triangles(poly))
                .reshape(-1, 4, 2)[:, :3]
                .reshape(-1, 2)
            )
            v = np.column_stack(
                [
                    triangles[:, 0],
                    np.full(len(triangles), self.y + roof),
                    triangles[:, 1],
                ]
            )
            self.groups["roof" if fid == 7626 else "stone"].append(
                obj.surface(v, np.arange(len(v)).reshape(-1, 3))
            )
        self.facade(MID, T, N)
        # Recessed entrance, paired grilles, transom and ticket office.
        B("intonaco", -1.19, 8.305, -0.18, 14.8, 4.41, 0.36)
        for x, w in [(-6.62, 3.94), (4.255, 3.91)]:
            B("intonaco", x, 2.4, -0.17, w, 7.4, 0.34)
            B("stone", x, 0.26, 0.025, w, 0.7, 0.09)
        B("black", -1.175, 3.01, -0.87, 6.96, 6.2, 0.09)
        # Compressed sightline into the non-playable stair hall. The original
        # chassis wall stays at the turnstiles, with no second riding surface.
        for x in [-4.56, 2.21]:
            B("stone", x, 2, -0.41, 0.19, 4.1, 0.89)
        for i in range(7):
            B("stone", -1.19, 0.113 + i * 0.214, -0.036 - i * 0.102, 2.79, 0.235, 0.137)
            B("trim", -1.19, 0.235 + i * 0.214, -0.036 - i * 0.102, 2.84, 0.037, 0.148)
        B("sky", -1.19, 2.49, -0.796, 2.89, 2.04, 0.04)
        for x in [-2.46, 0.06]:
            self.cylinder(
                "trim", self.point(x, 0.85, 0.042), self.point(x, 2.24, -0.68), 0.044
            )
            for d in [0, -0.55]:
                self.cylinder(
                    "iron",
                    self.point(x, -2 * d, d),
                    self.point(x, 0.85 - 2 * d, d),
                    0.039,
                )
        for x in [-2.21, -1.89, -0.48, -0.16]:
            B("iron", x, 2.59, -0.744, 0.044, 2.15, 0.048)
        for i in range(10):
            B("shadow", -1.19, 1.58 + i * 0.154, -0.77, 2.34, 0.057, 0.044)
        for x in [-3.61, 1.28]:
            B("sand", x, 2.13, -0.54, 1.81, 3.98, 0.14)
            B("masonry", x, 0.55, -0.33, 1.81, 1.21, 0.19)
            B("white", x, 2.23, -0.27, 0.68, 0.94, 0.037)
            B("wood", x, 2.47, -0.244, 0.5, 0.136, 0.021)
            for y in np.arange(1.95, 2.35, 0.072):
                B("iron", x, y, -0.244, 0.48, 0.015, 0.025)
        self.label(
            "FUNICOLARE     CITTÀ    ALTA",
            -1.175,
            3.52,
            0.244,
            6.34,
            0.432,
            (211, 204, 182),
            (35, 31, 26),
            62,
        )
        for i in range(10):
            x = -4.3 + i * 0.695
            B(
                "sky" if i in (0, 1, 6, 9) else "glass",
                x,
                5.27,
                -0.052,
                0.681,
                1.58,
                0.044,
            )
            B("iron", x - 0.342, 5.25, 0.006, 0.052, 1.7, 0.089)
            if i in (0, 1, 2, 7, 8, 9):
                B("gate", x - 0.34, 1.98, 0.088, 0.055, 4, 0.09)
        for y in [3.26, 3.78, 4.46, 6.1]:
            B("iron", -1.175, y, 0.066, 7.04, 0.068, 0.12)
        for x in [-4.02, 1.68]:
            for dx in np.arange(-0.55, 0.56, 0.14):
                B("gate", x + dx, 2, 0.16, 0.027, 3.96, 0.045)
            for y in [0.31, 1.49, 2.49, 3.9]:
                B("gate", x, y, 0.17, 1.22, 0.047, 0.05)
            B("brass", x, 1.77, 0.2, 0.65, 0.45, 0.04)
        for x in [-2.7, -1.56, -0.42, 0.72]:
            B("stone", x, 0.56, 0.32, 0.14, 1.12, 0.18)
            B("brass", x, 1.05, 0.34, 0.19, 0.3, 0.22)
            B("iron", x + 0.27, 0.84, 0.34, 0.59, 0.049, 0.048)
        B("iron", 4.28, 2, 0.056, 3.05, 3.96, 0.13)
        for x in [3.59, 4.96]:
            B("glass", x, 2.24, 0.146, 1.3, 3.37, 0.09)
            B("sky", x, 3.12, 0.198, 1.22, 1.45, 0.02)
        self.label(
            "BIGLIETTI",
            3.65,
            3.12,
            0.22,
            1.15,
            0.38,
            (125, 160, 169),
            (30, 40, 44),
            153,
        )
        # Profiled parapet, pilasters, clay drip tiles, split legend.
        for x in [-6.19, 3.72]:
            B("intonaco", x, 10.72, -0.16, 1.66, 0.47, 0.42)
            B("trim", x, 10.98, -0.14, 1.75, 0.09, 0.55)
        for y, w, h, d in [
            (10.5, 14.96, 0.1, 0.19),
            (10.05, 14.96, 0.07, 0.094),
            (9.42, 10.12, 0.18, 0.27),
            (9.59, 10.35, 0.13, 0.42),
            (6.97, 10.2, 0.052, 0.09),
            (6.19, 7.16, 0.145, 0.16),
        ]:
            B("trim", -1.2, y, d / 2, w, h, d)
        for x in np.arange(-6.33, 4, 0.205):
            self.cylinder(
                "roof", self.point(x, 9.72, 0.005), self.point(x, 9.655, 0.44), 0.074
            )
        for y, s in [(8.6, "F U N I C O L A R E"), (7.86, "C I T T À    A L T A")]:
            self.label(
                s, -1.2, y, 0.027, 5.55, 0.725, (188, 178, 158), (32, 30, 26), 109
            )
        for x in [-4.75, 2.4]:
            B("trim", x, 3, 0.045, 0.19, 6.15, 0.22)
        for x in [-3.05, 3.25]:
            B("iron", x, 2.12, 2.76, 0.096, 4.42, 0.096)
        B("stone", -0.045, 4.23, 1.63, 12.53, 0.24, 3.42)
        B("iron", -0.045, 4.37, 3.32, 12.72, 0.16, 0.18)
        for x in np.arange(-6, 6, 0.86):
            B("trim", x, 4.09, 1.66, 0.066, 0.094, 3.24)
        for x in [-5.64, 2.58]:
            B("trim", x, 2, 1.15, 0.42, 4.31, 0.44, True)
            B("stone", x, 0.33, 1.15, 0.49, 0.93, 0.51)
        self.cylinder(
            "iron", self.point(3, 5.6, 0.04), self.point(3, 7.25, 1.21), 0.026
        )
        for j, k in enumerate(["gate", "white", "red"]):
            B(k, 3 + 0.146 * j, 6.61 - 0.044 * j, 1.17 + 0.09 * j, 0.16, 0.88, 0.04)
        self.facade(plan(9.38, 1.69), T, N)
        self.shop(6.31, 7.589, True)
        self.facade(MID, T, N)
        self.label(
            "Tabacchi       Funicolare",
            9.4,
            3.41,
            1.97,
            5.94,
            0.69,
            (51, 39, 30),
            (216, 167, 84),
            81,
        )
        for x in np.arange(6.6, 10, 0.37):
            self.bush(plan(x, 1.27), self.y + 7.98, 0.49, 3)
        # Enclose the existing raised bank rather than altering playable support.
        B("masonry", 8.43, 0.388, 2.95, 5.51, 1.49, 2.12, True)
        B("trim", 8.43, 1.19, 2.95, 5.64, 0.15, 2.22)
        B("stone", 7.83, 1.34, 2.54, 3.86, 0.52, 1.36)
        for x in np.arange(6, 11, 0.26):
            self.bush(plan(x, 2.95), self.y + 1.53 + 0.29 * np.cos(x - 7.5), 0.484, 4)
        self.palazzo()

    def shop(self, w, h, awning):
        B = self.box
        B("masonry", 0, 1.65, 0.041, w, 4.72, 0.17)
        count = max(1, round(w / 3))
        pitch = w / count
        for i in range(count):
            x = (i + 0.5) * pitch - w / 2
            B("wood", x, 1.84, 0.15, pitch - 0.31, 3.77, 0.099)
            B("glass", x, 1.81, 0.21, pitch - 0.52, 3.16, 0.07)
            for j in range(3):
                B(
                    "lit" if j == 1 else "wood",
                    x,
                    0.74 + j * 0.47,
                    0.255,
                    pitch - 0.57,
                    0.13,
                    0.025,
                )
            B("iron", x, 1.79, 0.27, 0.055, 3.28, 0.071)
            B("shadow", x, 5.37, 0.04, pitch - 0.44, 1.93, 0.11)
            for dx in [-0.27, 0.27]:
                B("sky", x + pitch * dx * 0.76, 5.39, 0.12, pitch * 0.39, 1.68, 0.065)
            B("trim", x, 4.46, 0.17, pitch - 0.21, 0.14, 0.4)
        for y in [4.57, 5.29]:
            B("iron", 0, y, 0.49, w, 0.048, 0.049)
        for x in np.arange(-w / 2, w / 2, 0.165):
            B("iron", x, 4.92, 0.49, 0.023, 0.765, 0.023)
        B("trim", 0, h - 0.23, 0.24, w + 0.13, 0.19, 0.52)
        # Continuous stone sill and raised display cases on the sloping return.
        if self.n @ T > 0.65:
            B("masonry", 0, 0.32, 0.49, w, 1.71, 1.0, True)
            B("trim", 0, 1.22, 0.49, w + 0.1, 0.12, 1.14)
            for x in np.arange(-w / 2 + 0.24, w / 2, 0.43):
                B("gate", x, 1.48, 0.61, 0.3, 0.43, 0.28)
        if awning:
            B("trim", 0, 4.15, 0.88, w + 0.12, 0.2, 1.8)
            B("iron", 0, 4.23, 1.76, w + 0.12, 0.13, 0.14)

    def palazzo(self):
        # AC_PED 1956 side. Align bays across collinear cadastral subdivisions.
        poly = self.features["UN_VOL"][7626][0]
        ring = shapely.get_coordinates(poly.exterior)
        for a, b, bays in [
            (ring[2], ring[5], 9),
            (ring[0], ring[-2], 6),
            (ring[5], ring[7], 3),
        ]:
            t, n = frame(a, b)
            c = (a + b) * 0.5
            if poly.contains(Point(c + n * 0.15)):
                n = -n
            self.facade(c, t, n)
            length = np.linalg.norm(a - b)
            B = self.box
            for y, h, dep in [
                (0.41, 2.76, 0.15),
                (3.67, 0.27, 0.24),
                (4, 0.09, 0.19),
                (16.43, 0.15, 0.21),
                (19.27, 0.42, 0.49),
                (19.72, 0.13, 0.58),
            ]:
                B("stone" if y < 1 else "trim", 0, y, dep * 0.48, length, h, dep)
            for i in range(bays):
                x = ((i + 0.5) / bays - 0.5) * length
                B("trim", x, 1.37, 0.13, 2.31, 3.99, 0.18)
                B("wood" if i == bays // 2 else "glass", x, 1.36, 0.24, 1.94, 3.66, 0.1)
                B("iron", x, 1.36, 0.3, 0.07, 3.62, 0.06)
                B("iron", x, 2.55, 0.3, 1.99, 0.074, 0.06)
                for j in range(5):
                    self.window(x, 5.47 + j * 3.06, i, j)
                if i % 3 == 1:
                    B("trim", x, 4.53, 0.54, 2.63, 0.18, 1.16)
                    B("iron", x, 5.54, 1.09, 2.59, 0.066, 0.065)
                    for dx in np.linspace(-1.25, 1.25, 17):
                        B("iron", x + dx, 5.03, 1.09, 0.033, 0.98, 0.034)
            for x in [-length / 2 + 0.24, length / 2 - 0.24]:
                self.cylinder(
                    "wood", self.point(x, -0.45, 0.25), self.point(x, 19.5, 0.25), 0.061
                )
            B("roof", 0, 19.89, -1.87, length, 0.24, 4.86)
            for x in np.arange(-length / 2 + 1, length / 2, 6.7):
                B("sand", x, 20.53, -1.77, 0.77, 1.45, 0.69)
                B("roof", x, 21.32, -1.77, 0.95, 0.18, 0.87)
        self.facade(MID, T, N)

    def wall(self, a, b, h):
        t, n = frame(a, b)
        length = np.linalg.norm(b - a)
        self.facade((a + b) * 0.5, t, n)
        floor = self.ground(np.array([a, b])) - self.y
        self.box(
            "masonry",
            0,
            floor.mean() + h * 0.5 - 0.25,
            0,
            length + 0.036,
            h + 0.5,
            0.42,
            True,
        )
        self.box("trim", 0, floor.mean() + h + 0.037, 0, length + 0.06, 0.115, 0.53)
        self.box("stone", 0, floor.mean() + h - 0.106, 0, length + 0.035, 0.085, 0.48)
        self.count["wall_sections"] += 1
        return floor.mean()

    def banks(self):
        a, b = plan(-6.19, 0.02), plan(-8.52, 10.36)
        y = self.wall(a, b, 5.46)
        B = self.box
        # Garage portals facing the paved forecourt.
        for x in [-2.46, 2.38]:
            B("trim", x, y + 1.79, -0.245, 4.27, 3.98, 0.24)
            B("shadow", x, y + 1.74, -0.39, 3.85, 3.81, 0.17)
            for i in range(8):
                B("iron", x, y + 0.16 + i * 0.43, -0.477, 3.68, 0.407, 0.057)
                if i in (4, 6):
                    for j in np.arange(-1.48, 1.52, 0.59):
                        B("sky", x + j, y + 0.16 + i * 0.43, -0.514, 0.49, 0.204, 0.034)
        B("stone", 0, y + 4.1, -0.28, 10.7, 0.3, 0.49)
        # Bank toe follows the rear edge of AC_PED 2286 past MN_MAU 20.
        wall = self.features["MN_MAU_MN_MAU_SUP"][20][0]
        if wall.distance(self.line) > 9:
            raise ValueError("wall registration")
        path = LineString(
            [
                plan(x, d)
                for x, d in [
                    (20.75, -9.59),
                    (26.9, -17.5),
                    (34.5, -28.2),
                    (40.1, -33.1),
                    (46, -38.2),
                ]
            ]
        )
        chain = np.linspace(0, path.length, 24)
        points = shapely.get_coordinates(shapely.line_interpolate_point(path, chain))
        levels = self.ground(points)
        bank = self.dtm(points)
        self.count["wall_dtm_delta_range_m"] = [
            float(np.min(bank - levels)),
            float(np.max(bank - levels)),
        ]
        for i, (a, b) in enumerate(itertools.pairwise(points)):
            height = 2.24 if i < 17 else 1.57
            y = self.wall(a, b, height)
            w = np.linalg.norm(b - a)
            if i % 4 == 0:
                B("trim", 0, y + height * 0.48, 0.18, 0.31, height + 0.246, 0.23)
            B("shadow", 0, y + 0.34, 0.216, 0.103, 0.154, 0.03)
            for delta in [0.29, 1.12]:
                B("iron", 0, y + height + delta, 0, w + 0.03, 0.043, 0.053)
            for dx in np.linspace(-w / 2, w / 2, 10, endpoint=False):
                B("iron", dx, y + height + 0.61, 0, 0.024, 1.037, 0.024)
            p = (a + b) * 0.5 - self.n * 0.69
            self.bush(p, self.y + y + height + 0.64, 0.99, 6)
        self.facade(MID, T, N)
        for i in range(12):
            p = plan(-9.45, 0.81 * i)
            self.bush(p, max(self.ground(p[None])[0], self.y + 5.25) + 0.49, 1.57, 9)

    def trees(self):
        trees = set(json.loads((BASE / "departure.json").read_bytes())["tree_fids"])
        for fid, (pt, _) in self.features["ALBERO"].items():
            if fid not in trees:
                continue
            if pt.distance(Point(MID)) > 77 or pt.distance(self.line) < 3.7:
                continue
            if pt.distance(self.features["UN_VOL"][7626][0]) < 0.6:
                continue
            if pt.distance(Point(MID)) > 33 and pt.distance(self.line) > 16:
                continue
            xy = shapely.get_coordinates(pt)[0]
            y = self.ground(xy[None])[0]
            height = 5.1 + fid % 7 * 0.41

            def pos(h, xy=xy, y=y):
                return np.array([xy[0], y + h, xy[1]])

            self.cylinder("bark", pos(-0.16), pos(height * 0.75), 0.19)
            for angle in self.rng.uniform(0, 6.28, 6):
                tip = (
                    pos(height * 0.86)
                    + np.array([np.sin(angle), self.rng.random(), np.cos(angle)]) * 1.52
                )
                self.cylinder("bark", pos(height * 0.46), tip, 0.085)
                self.bush(tip[[0, 2]], tip[1], 1.38, 4)
            self.count["trees"] += 1
        self.leaf_cards()

    def public_space(self):
        B = self.box
        for x, d in [(4.34, 3.55), (9.25, 4.86)]:
            y = self.ground(plan(x, d)[None])[0] - self.y
            for z in [d - 0.19, d, d + 0.19]:
                B("trim", x, y + 0.47, z, 2.34, 0.115, 0.18, True)
            for dx in [-0.79, 0.79]:
                B("stone", x + dx, y + 0.215, d, 0.31, 0.43, 0.48, True)
        for x, d in [
            (-5.96, 4.4),
            (-6.92, 7.88),
            (-6.07, 11.8),
            (-3.3, 18.55),
            (-0.98, 15.03),
            (1.54, 11.91),
            (4.38, 9.12),
            (7.22, 6.25),
            (11.8, 5.16),
        ]:
            y = self.ground(plan(x, d)[None])[0] - self.y
            for k, lo, hi, r in [
                ("iron", -0.025, 0.81, 0.083),
                ("white", 0.54, 0.675, 0.087),
                ("iron", 0.81, 0.875, 0.111),
            ]:
                self.cylinder(k, self.point(x, y + lo, d), self.point(x, y + hi, d), r)
            self.colliders.append(self.groups["iron"][-2])
        for x, d in [(-5.14, 1.99), (5.96, 4.37)]:
            y = self.ground(plan(x, d)[None])[0] - self.y
            self.cylinder("iron", self.point(x, y, d), self.point(x, y + 1, d), 0.254)
            self.colliders.append(self.groups["iron"][-1])
            self.cylinder(
                "stone", self.point(x, y + 0.9, d), self.point(x, y + 0.95, d), 0.265
            )
        for x, d in [(10.5, 5.21), (25.93, -11.81), (31.11, -9.1)]:
            p = plan(x, d)
            y = self.ground(p[None])[0] - self.y
            t, n = frame(plan(0, 0), plan(0.8, 0.6))
            self.facade(p, t, n)
            self.cylinder(
                "stone", self.point(0, y - 0.12, 0), self.point(0, y + 2.86, 0), 0.044
            )
            self.colliders.append(self.groups["stone"][-1])
            if x < 12:
                self.cylinder(
                    "red",
                    self.point(0, y + 2.56, -0.02),
                    self.point(0, y + 2.56, 0.04),
                    0.318,
                )
                B("white", 0, y + 2.56, 0.057, 0.48, 0.101, 0.027)
            else:
                B("white", 0, y + 2.58, 0, 0.703, 0.703, 0.069)
                B("blue", 0, y + 2.58, 0.04, 0.651, 0.651, 0.033)
                self.groups["white"].append(
                    obj.surface(
                        [
                            self.point(dx, y + h, 0.061)
                            for dx, h in [(-0.28, 2.35), (0.28, 2.35), (0, 2.84)]
                        ],
                        [[0, 1, 2]],
                    )
                )
                for dx, h in [(0, 2.62), (-0.051, 2.505), (0.051, 2.505)]:
                    B("black", dx, y + h, 0.071, 0.061, 0.109, 0.016)
                self.cylinder(
                    "black",
                    self.point(0.013, y + 2.73, 0.062),
                    self.point(0.013, y + 2.73, 0.092),
                    0.038,
                )
        self.facade(MID, T, N)
        # Segment the shared paved boundary into stone lengths with flush ends.
        walks = self.features["AC_PED"]
        roads = self.features["AC_VEI"]
        road = shapely.union_all([roads[f][0] for f in [293, 2025, 1269]])
        edge = shapely.union_all(
            [walks[i][0] for i in [2286, 1956, 1358]]
        ).boundary.intersection(road.boundary.buffer(0.019))
        lines = [
            LineString(
                [
                    plan(x, d)
                    for x, d in [
                        (-4.4, 19.92),
                        (2.65, 11.22),
                        (8.14, 11.46),
                        (12.46, 5.98),
                    ]
                ]
            )
        ]
        for part in shapely.get_parts(edge.intersection(Point(MID).buffer(73))):
            if part.length > 0.45:
                lines.append(part)
        v, f = self.parts[0][1:]
        footprint = shapely.union_all(
            shapely.polygons(v[f[: self.parts[0][0]["ground_count"], :3]][:, :, [0, 2]])
        ).buffer(-0.05)
        for line in shapely.get_parts(shapely.intersection(lines, footprint)):
            if line.length < 0.28:
                continue
            pts = shapely.get_coordinates(
                shapely.line_interpolate_point(
                    line, np.linspace(0, line.length, int(line.length / 0.96) + 2)
                )
            )
            heights = self.ground(pts)
            for i, pair in enumerate(itertools.pairwise(pts)):
                a, b = pair
                if np.linalg.norm(b - a) < 0.15:
                    continue
                h = heights[i : i + 2]
                if abs(h[0] - h[1]) > 0.19:
                    continue
                self.groups["stone" if i % 4 == 0 else "trim"].append(
                    beam(np.array([a, b * 0.986 + a * 0.014]), h + 0.012, 0.044, 0.194)
                )
                self.count["kerbs"] += 1
        # Plant the isolated central reserve beyond the pedestrian crossing.
        for along in [48, 52, 56, 60, 64]:
            a, b = shapely.get_coordinates(
                shapely.line_interpolate_point(self.line, [along, along + 0.5])
            )
            t, n = frame(a, b)
            p = a + n * 5.63
            if road.distance(Point(p)) < 0.7:
                continue
            self.bush(p, self.ground(p[None])[0] + 0.34, 0.63, 7)
        # Match the existing AGEA crossing, with a preceding stop line and margins.
        strips = []
        for start, end, offset in [(18, 38, -2.62), (43, 64, -2.66), (43, 65, 3.92)]:
            strips.append(
                substring(self.line, start, end)
                .offset_curve(offset)
                .buffer(0.059, cap_style="flat")
            )
        a, b = shapely.get_coordinates(
            shapely.line_interpolate_point(self.line, [37.4, 37.9])
        )
        t, n = frame(a, b)
        strips.append(
            LineString([a + n * 0.13, a + n * 3.48]).buffer(0.18, cap_style="flat")
        )
        paint = defaultdict(list)
        obj.drape_paint(strips, self.road, paint)
        self.groups["white"].extend(paint["paint"])

    def context(self):
        # Break up the visible backing shells. Use the actual edge and roof
        # levels, exclude party walls and already populated primary façades.
        old = verified_scene(
            BASE / "funicolare-bassa.glb",
            json.loads((BASE / "manifest.json").read_bytes())["departure_sha256"],
        )
        occupied = shapely.union_all([g for g, _ in self.features["UN_VOL"].values()])
        for k in ["plaster", "pale_plaster", "warm_plaster"]:
            for tri in old.geometry[k].triangles[::2]:
                a, b = tri[:2, [0, 2]]
                c = (a + b) * 0.5
                length = np.linalg.norm(b - a)
                _x, _d = relative(c)
                if length < 4 or np.linalg.norm(c - MID) > 99:
                    continue
                t, n = frame(a, b)
                if occupied.covers(Point(c + n * 0.2)):
                    n = -n
                if occupied.covers(Point(c + n * 0.2)):
                    continue
                if (MID - c) @ n < 0.1:
                    continue
                y = min(tri[:, 1]) - self.y
                top = max(tri[:, 1]) - self.y
                if top - y < 4:
                    continue
                self.facade(c, t, n)
                self.box("trim", 0, top - 0.69, 0.156, length, 0.23, 0.47)
                self.box("roof", 0, top - 0.48, 0.16, length, 0.17, 0.55)
                if np.any(
                    np.linalg.norm(
                        old.geometry["shutter"].triangles_center[:, [0, 2]] - c, axis=1
                    )
                    < length * 0.45
                ):
                    continue
                for j in np.arange(y + 2.35, top - 1.42, 3.3):
                    count = int(length / 3)
                    for i in range(count):
                        off = ((i + 0.5) / count - 0.5) * length
                        self.box("gate", off, j, 0.071, 1.94, 1.89, 0.16)
                        self.box("sky", off, j, 0.17, 0.98, 1.76, 0.08)
                        self.box("trim", off, j - 0.94, 0.18, 1.33, 0.142, 0.27)
                        self.box("white", off, j, 0.22, 0.059, 1.79, 0.042)
        self.facade(MID, T, N)

    def backcloth(self, m, out):
        # The coarse LiDAR panorama is a second, non-rideable landscape.
        # Remove only distant faces already covered by canonical ground.
        path = "bergamo-terrain.glb"
        previous = self.root / "candidate" / path
        if previous.is_file() and previous.parent != out:
            pinned(
                previous,
                "198908b9cc0e7599ec364b1c165ce14a69ede0820608d662ae23c2c26252d095",
            )
            (out / path).symlink_to(os.path.relpath(previous, out))
            self.count["covered_distant_faces"] = 16
            m["panorama_terrain_sha256"] = digest(previous)
            return json.loads((previous.parent / "cycle06.json").read_bytes())[
                "backcloth"
            ]
        sc = verified_scene(BASE / path, m["panorama_terrain_sha256"])
        v, f = self.parts[0][1:]
        footprint = shapely.union_all(
            shapely.polygons(v[f[: self.parts[0][0]["ground_count"], :3]][:, :, [0, 2]])
        )
        shapely.prepare(footprint)
        target = trimesh.Scene()
        for k, g in sc.geometry.items():
            near = np.linalg.norm(g.triangles_center[:, [0, 2]] - MID, axis=1) < 23
            mask = near.copy()
            mask[near] = shapely.covers(
                footprint, shapely.polygons(g.triangles[near][:, :, [0, 2]])
            )
            self.count["covered_distant_faces"] += int(mask.sum())
            if mask.any():
                keep = np.flatnonzero(~mask)
                # Retain exact UVs, colors and indexed normal field.
                g.update_faces(keep)
            add(target, g, k)
        result = glb(out / path, target)
        m["panorama_terrain_sha256"] = result["sha256"]
        return result

    def scenery(self, m, out):
        self.cards = []
        self.station()
        self.banks()
        self.trees()
        self.public_space()
        self.context()
        self.batch()
        path = "funicolare-bassa.glb"
        old = verified_scene(BASE / path, m["departure_sha256"])
        for k, g in old.geometry.items():
            if k in {
                "geometry_0",
                "station_roof",
                "station_plaster",
                "stone_base",
                "canopy",
                "frame",
            }:
                continue
            xy = g.triangles_center[:, [0, 2]]
            dist = np.linalg.norm(xy - MID, axis=1)
            if k in ["lamp", "lamp_glass", "glazing", "roadside kerbstone"]:
                g = subset(g, dist > 9)
            if k.startswith("tree_"):
                # Keep whole original tree components outside the detailed area.
                n = {"tree_trunk": 28, "tree_crown": 80, "tree_crown_shade": 160}[k]
                ctr = xy.reshape(-1, n, 2).mean(axis=1)
                active = (np.linalg.norm(ctr - MID, axis=1) < 32) | (
                    (np.linalg.norm(ctr - MID, axis=1) < 77)
                    & (shapely.distance(self.line, shapely.points(ctr)) < 16)
                )
                # A submesh of an untextured glTF primitive can lose its PBR factor.
                mat = g.visual.material
                g = subset(g, np.repeat(~active, n))
                g.visual = trimesh.visual.TextureVisuals(material=mat)
            add(self.scene, g, k)
        result = glb(out / path, self.scene)
        m["departure_sha256"] = result["sha256"]
        return result

    def apron_material(self, uv, zone):
        # Bake mapped material boundaries without changing any ground edge.
        size = 1536
        low = uv.min(0) - 0.12
        span = np.ptp(uv, axis=0) + 0.24
        coords = (relative(shapely.get_coordinates(zone)) - low) / span
        mask = Image.new("L", (size, size))
        draw = ImageDraw.Draw(mask)
        ring = [(float(x * size), float((1 - y) * size)) for x, y in coords]
        draw.polygon(ring, fill=255)
        draw.line(ring, fill=132, width=7)
        labels = np.array(mask)
        y, x = np.mgrid[0:size, 0:size].astype("f4") / size
        x = low[0] + span[0] * x
        y = low[1] + span[1] * (1 - y)

        def tile(kind, u, v, period):
            im = np.array(proxy(kind).baseColorTexture)
            return im[
                np.int32((-v / period % 1) * 383), np.int32((u / period % 1) * 383)
            ]

        asphalt = tile("asphalt", x, y, 3.2)
        paving = tile("setts", 0.707 * (x + y), 0.707 * (y - x), 2.6)
        color = np.where(
            (labels == 255)[:, :, None], paving * [0.91, 0.89, 0.86], asphalt
        )
        color[labels == 132] = [154, 149, 136]
        # Thin contrasting courses across the apron.
        color[(labels == 255) & (((x + y * 0.6) % 5.62) < 0.055)] *= 1.24
        mat = material(
            "Apron • coursed setts",
            baseColorTexture=Image.fromarray(np.uint8(np.clip(color, 0, 255))),
            roughnessFactor=0.87,
            metallicFactor=0,
        )
        return mat, (uv - low) / span

    def ground_view(self, m, out):
        part = next(p for p in m["parts"] if p["id"] == m["start_part"])
        rel = Path(part["id"]) / "street-material-preview.glb"
        old = verified_scene(BASE / rel, part["street_sha256"])
        scene = trimesh.Scene()
        groups = defaultdict(list)
        apron = self.features["AC_VEI"][1269][0]
        # Texture-space partition on the original triangles. Match the stone
        # kerb with a continuous edge instead of selecting the closest face.
        zone = shapely.Polygon(
            [
                plan(x, d)
                for x, d in [
                    (-8, -2),
                    (12, -2),
                    (12.46, 5.98),
                    (8.14, 11.46),
                    (2.65, 11.22),
                    (-4.4, 19.92),
                    (-9, 18),
                ]
            ]
        )
        if zone.intersection(apron).area < 40:
            raise ValueError("AC_VEI registration")
        for k, g in old.geometry.items():
            p = g.triangles_center[:, [0, 2]]
            xy = shapely.points(p)
            active = (np.linalg.norm(p - MID, axis=1) < 82) & (
                shapely.distance(self.line, xy) < 26
            )
            if k in (
                "road",
                "road asphalt",
                "pedestrian",
                "pedestrian slab",
                "unclassified",
            ):
                court = active & shapely.intersects(
                    zone, shapely.polygons(g.triangles[:, :, [0, 2]])
                )
                near = active & ~court
                ground = "slab" if k.startswith("pedestrian") else "asphalt"
                if k == "unclassified":
                    ground = "moss"
                    verge = (
                        near
                        & (relative(p)[:, 0] < 12)
                        & (relative(p)[:, 1] > 7)
                        & (relative(p)[:, 0] > -4)
                    )
                    if verge.any():
                        groups["asphalt"].append(
                            obj.surface(g.vertices, g.faces[verge])
                        )
                    near = near & ~verge
                for key, mask in [("setts", court), (ground, near)]:
                    if mask.any():
                        groups[key].append(obj.surface(g.vertices, g.faces[mask]))
                if active.all():
                    continue
                if active.any():
                    g = subset(g, ~active)
            add(scene, g, k)
        for k, gs in groups.items():
            mesh = trimesh.util.concatenate(gs)
            mesh.remove_unreferenced_vertices()
            mat = proxy(k)
            uv = relative(mesh.vertices[:, [0, 2]])
            if k == "setts":
                mat, uv = self.apron_material(uv, zone)
            add(
                scene,
                textured(mesh, mat, uv if k == "setts" else uv / 3.2),
                "C06 " + k,
            )
        data = glb(out / rel, scene)
        new = verified_scene(out / rel, data["sha256"])
        a, b = [
            Counter(key for g in sc.geometry.values() for key in face_keys(g.triangles))
            for sc in [old, new]
        ]
        if a != b:
            raise ValueError("changed street triangles")
        part["street_sha256"] = data["sha256"]
        return data

    def collision(self, m, out):
        path = "castle-facades.brmesh"
        pinned(BASE / path, m["castle_facade_sha256"])
        old = decode((BASE / path).read_bytes())
        v, f = mesh_arrays(old)
        mesh = trimesh.util.concatenate(self.colliders)
        added = mesh.vertices.astype("f4").astype(float)
        faces = mesh.faces[codec.crosses(added[mesh.faces])[:, 1] == 0]
        used, idx = np.unique(faces, return_inverse=True)
        v2 = np.vstack([v, added[used]])
        f2 = np.vstack(
            [
                f,
                np.column_stack(
                    [idx.reshape(-1, 3) + len(v), np.zeros((len(faces), 2), int)]
                ),
            ]
        )
        if np.any(
            np.linalg.norm(codec.crosses(codec.quantized(v2)[f2[len(f) :, :3]]), axis=1)
            <= codec.MIN_CROSS
        ):
            raise ValueError("unsafe new collider")
        blob = write_mesh(ORIGIN, v2, f2, 2)
        decoded = decode(blob)
        if (
            decoded.vertices[: len(v)] != old.vertices
            or decoded.triangles[: len(f)] != old.triangles
        ):
            raise ValueError("lost existing structure geometry")
        (out / path).write_bytes(blob)
        m["castle_facade_sha256"] = digest(out / path)
        return {
            "previous": len(f),
            "added": len(faces),
            "sha256": m["castle_facade_sha256"],
        }


def build(root, out):
    pinned(BASE / "manifest.json", PARENT)
    m = json.loads((BASE / "manifest.json").read_bytes())
    site = Site(root, m)
    out.mkdir(exist_ok=False)
    skip = {
        "manifest.json",
        "bergamo-terrain.glb",
        "funicolare-bassa.glb",
        "castle-facades.brmesh",
        m["start_part"] + "/street-material-preview.glb",
    }
    for path in BASE.rglob("*"):
        rel = path.relative_to(BASE)
        if path.is_dir():
            (out / rel).mkdir()
        elif str(rel) not in skip:
            (out / rel).symlink_to(os.path.relpath(path, (out / rel).parent))
    receipt = {
        "source": PARENT,
        "survey": site.survey,
        "entrance_asl": site.y + ORIGIN[2],
        "maps": MAPS,
        "geometry": site.scenery(m, out),
        "backcloth": site.backcloth(m, out),
        "street": site.ground_view(m, out),
        "collision": site.collision(m, out),
        "counts": dict(site.count),
        "fit_rms_px": site.model["rms_px"],
        "authoring": digest(root / "model.json"),
        "references": {p.name: digest(p) for p in (root / "refs").glob("*.jpg")},
        "owner_accepted": False,
    }
    write_json(out / "cycle06.json", receipt)
    m["cycle06_sha256"] = digest(out / "cycle06.json")
    write_json(out / "manifest.json", m)
    print(receipt, digest(out / "manifest.json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.output.parent, args.output)

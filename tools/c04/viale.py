# SPDX-License-Identifier: GPL-3.0-only
"""Viale Vittorio Emanuele II. Incremental layers over accepted Funicolare."""

import itertools
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import shapely
import trimesh
from osgeo import ogr
from shapely.geometry import Point, shape

from geo.archive import digest
from tools.c04 import corridor_viale_objects as obj
from tools.c04 import viale_street as street
from tools.c04.corridor_departure import corridor_floor
from tools.c04.corridor_ground import local
from tools.c04.corridor_overlay import FACADE, stage
from tools.c04.corridor_sources import DBGT, rows, write_json
from tools.c04.funicolare import SRC, ArchitectureKit, frame
from tools.c04.roadside_pass import glb, pinned, verified_scene

PARENT = Path("output/cycle06/accepted")
SHA = "55a87db785a21d1d55e1792adb28fe6d93c3832a2a036b241154fe1d2002e37a"
REF = Path("output/cycle07/refs")
PHOTO = {k: d for k, d in [("gate", "g3.jpg"), ("villa", "l1.jpg")]}
ASPHALT = {
    "Diffuse": "1aa5ce99f58a625c71d48cfc3e68b65ca85ccb00f39e045c0a928608a0ea25ed",
    "nor_gl": "42a1c381b53204e83a982db2864479a30bc127bbdeebb1006f8ee51bff099df3",
    "arm": "56bd8e591a3db579846fcb5185f60b0651e0bd4ea85c3529c339e6746243c9cf",
}


def ring(g):
    (poly,) = shapely.get_parts(g)
    return shapely.get_coordinates(poly.exterior)


def unit(v):
    return v / np.linalg.norm(v)


class Avenue(ArchitectureKit):
    def __init__(self, m):
        self.root = Path("output/cycle06")
        self.model = json.loads((self.root / "model.json").read_bytes())
        pinned(
            self.root / "model.json",
            json.loads((PARENT / "cycle06.json").read_bytes())["authoring"],
        )
        self.count = Counter()
        self.colliders = []
        self.cards = []
        self.rng = np.random.default_rng(707)
        self.reset_batch()
        self.departure = json.loads((PARENT / "departure.json").read_bytes())
        self.old = verified_scene(
            PARENT / "funicolare-bassa.glb", m["departure_sha256"]
        )
        pinned(SRC / "dbgt.gpkg", DBGT)
        pinned(
            SRC / "aerial-01/orthophoto.png",
            "f36262452490ab6183567ed0b9dd2f4748c4e52193790800f1e8aa91623e2fca",
        )
        route = shape(
            json.loads((PARENT / "route.geojson").read_bytes())["features"][0][
                "geometry"
            ]
        )
        self.line = local(route)
        area = route.buffer(45)
        self.ground, self.road, self.parts = corridor_floor(PARENT, m, area)
        ds = ogr.Open(str(SRC / "dbgt.gpkg"))
        self.features = {}
        for name in [
            "UN_VOL",
            "AC_PED",
            "AC_VEI",
            "ALBERO",
            "FIL_AL",
            "MN_MAU_MN_MAU_SUP",
        ]:
            self.features[name] = {
                i: local(shapely.force_2d(g))
                for i, g, _ in rows(ds, name, area.bounds)
                if area.intersects(g)
            }
        self.roadplan = shapely.union_all(list(self.features["AC_VEI"].values()))
        self.ped = shapely.union_all(list(self.features["AC_PED"].values()))
        self.volume = self.features["UN_VOL"]
        self.occupied = shapely.union_all(list(self.volume.values()))
        self.report = {"cameras": {}, "detailed_edges": [], "trees": []}
        self.y = 0.0

    def reset_batch(self):
        self.groups = defaultdict(list)
        self.scene = trimesh.Scene()

    def flush(self, out, m, name):
        # Creases in the rusticated gate must not share smoothed box normals.
        if name == "architecture":
            for k in ["stone", "trim", "sand"]:
                for mesh in self.groups[k]:
                    mesh.unmerge_vertices()
        self.batch("Viale ")
        result = glb(out / f"viale-{name}.glb", self.scene)
        m[f"viale_{name}_sha256"] = result["sha256"]
        self.report[name] = result
        print(name, result, flush=True)
        self.reset_batch()

    def path(self, s, side=0):
        centre = np.array(self.line.interpolate(s).coords[0])
        t, n = frame(
            np.array(self.line.interpolate(s - 0.35).coords[0]),
            np.array(self.line.interpolate(s + 0.35).coords[0]),
        )
        return centre + n * side, t, n

    def photo_frame(self, key):
        self.report["cameras"][key] = {
            "origin": [self.o[0], self.y, self.o[1]],
            "right": self.t.tolist(),
            "out": self.n.tolist(),
            "photo": PHOTO[key],
        }

    def patch(self, k, points):
        v = [self.point(*p) for p in points]
        self.groups[k].append(
            obj.surface(v, [[0, i, i + 1] for i in range(1, len(v) - 1)])
        )

    def rod(self, k, a, b, r):
        self.cylinder(k, self.point(*a), self.point(*b), r)

    def arch(self, x, h, r, rise, z, k, band, grille=False):
        B = self.box
        angles = np.linspace(0, np.pi, 19)
        for a, b in itertools.pairwise(angles):
            section = [
                (x + (r + dr) * np.cos(t), h + (rise + dr) * np.sin(t), z)
                for dr, t in [(0, a), (band, a), (band, b), (0, b)]
            ]
            self.patch(k, section)
            if grille:
                self.patch("sky", [(x, h, z - 0.04), section[0], section[-1]])
        if grille:
            B("glass", x, h - 1.11, z - 0.04, 2 * r, 2.24, 0.045)
            for u in np.linspace(-0.9, 0.9, 9):
                top = h + rise * np.sqrt(1 - u * u)
                B(
                    "iron",
                    x + u * r,
                    (h - 2.22 + top) / 2,
                    z + 0.017,
                    0.032,
                    top - h + 2.22,
                    0.04,
                )
            for v in np.arange(-2, rise, 0.38):
                w = 2 * r * np.sqrt(1 - (max(v, 0) / rise) ** 2)
                B("iron", x, h + v, z + 0.02, w, 0.033, 0.039)

    def villa(self):
        # The 23.8 m survey edge is the lower arcade. The upper block steps back.
        pts = ring(self.volume[2136])
        a, b = pts[8], pts[15]
        if not 23 < np.linalg.norm(b - a) < 25:
            raise ValueError("Villa Leidi datum")
        t, n = frame(a, b)
        self.facade((a + b) * 0.5, t, n)
        self.y = -58.0
        self.photo_frame("villa")
        B = self.box
        B("masonry", 0, -2.62, 0.24, 23.98, 15.78, 0.65)
        B("trim", 0, 5.25, 0.48, 24.24, 0.21, 0.9)
        for i in range(5):
            x = -7.65 + 3.99 * i
            self.arch(x, 2.74, 1.56, 1.76, 0.66, "stone", 0.16, True)
            for dx in [-1.64, 1.64]:
                B("trim", x + dx, 1.61, 0.69, 0.14, 2.21, 0.19)
            B("trim", x, 0.51, 0.73, 3.54, 0.18, 0.39)
        for x in np.linspace(-11.5, 11.5, 9):
            B("masonry", x, 5.84, 0.49, 0.79, 1.14, 0.62)
            B("roof", x, 6.45, 0.49, 0.88, 0.13, 0.73)
        for y in [5.53, 5.88, 6.23]:
            B("wood", 0, y, 0.72, 23.72, 0.091, 0.11)
        B("intonaco", 0.36, 8.36, -2.5, 21.56, 6.1, 1.49)
        B("trim", 0.36, 11.41, -2.21, 21.95, 0.28, 2.53)
        B("roof", 0.36, 11.61, -2.2, 22.17, 0.145, 2.62)
        for i in range(5):
            x = -7.39 + 3.97 * i
            B("trim", x, 7.99, -1.69, 1.76, 2.97, 0.23)
            B("gate", x, 8, -1.54, 1.58, 2.8, 0.14)
            for off in np.arange(-0.63, 0.67, 0.129):
                B("sage", x + off, 8, -1.448, 0.036, 2.72, 0.04)
            B("shadow", x, 10.72, -1.69, 0.84, 0.21, 0.2)
            self.rod("iron", (x - 1.83, 6.51, -0.99), (x - 1.83, 10.38, -0.99), 0.03)
            B("gate", x, 6.52, -0.35, 3.39, 0.14, 1.3)
        B("iron", 0.31, 9.96, -1, 20.44, 0.092, 0.093)
        for x in np.arange(-9.45, 10.4, 0.155):
            B("iron", x, 7.05, -0.62, 0.028, 1.02, 0.028)
        B("iron", 0.45, 7.59, -0.62, 20.3, 0.069, 0.055)
        # Right return in front of the arcade and its rooftop pergola.
        B("masonry", 11.24, 1.16, 3.72, 5.91, 8.52, 6.33)
        B("intonaco", 11.24, 8.41, 3.76, 5.91, 6.27, 6.39)
        for i in range(4):
            d = 1.17 + i * 1.77
            B("trim", 8.23, 9.21, d, 0.17, 4.52, 0.265)
            B("white", 8.23, 12.41, d, 0.126, 2.53, 0.129)
            B("white", 11.13, 13.66, d, 6.04, 0.135, 0.13)
        B("trim", 11.2, 11.46, 3.76, 6.21, 0.27, 6.62)
        B("white", 8.23, 13.66, 3.79, 0.138, 0.14, 5.51)
        # Screen the exposed plinth with the two stepped garden terraces.
        B("masonry", 11.24, -6.14, 3.72, 5.91, 7.1, 6.33)
        B("masonry", 0, -9.41, 1.22, 24, 8.48, 2.4)
        B("stone", 0, -5.11, 1.19, 24.3, 0.24, 2.81)
        B("leaf", 0, -0.52, 1.22, 21.7, 1.82, 1.62)
        for x in np.linspace(-10.52, 10.52, 17):
            self.bush(self.o + x * t + 2 * n, self.y - 0.65, 0.85, 6)
            self.bush(self.o + x * t + 2.6 * n, self.y - 4.58, 1.37, 7)
        for x in np.linspace(-11.5, 11.5, 7):
            B("masonry", x, -5.18, 2.58, 0.85, 1.56, 0.64)
            B("roof", x, -4.34, 2.58, 0.97, 0.15, 0.78)
        for x in [-11.4, 8.5, 10.3]:
            for j in range(7):
                self.bush(
                    self.o + x * t + 3.1 * n,
                    self.y + j * 1.52 - 3.1,
                    1.72 - 0.11 * j,
                    9,
                )
        for x in np.arange(-8.84, 10.08, 1.56):
            self.bush(self.o + x * t - 0.91 * n, self.y + 9.84, 0.49, 4)
        self.leaf_cards()
        self.cards = []
        # Close only the visible upper shell at the DBGT footprint, outside riding support.
        upper = ring(self.volume[1465])
        for a, b in itertools.pairwise(upper):
            size = np.linalg.norm(a - b)
            if size < 0.01:
                continue
            self.facade((a + b) * 0.5, *frame(a, b))
            B("intonaco", 0, 6.71, 0, size, 10.42, 0.24)
            B("trim", 0, 11.85, 0, size + 0.18, 0.26, 0.54)
        self.y = 0.0

    def relief(self):
        # Warm stone bas-relief, modelled in shallow depth on the central tablet.
        def oval(x, y, rx, ry, z):
            g = trimesh.creation.icosphere(subdivisions=1)
            g.apply_scale([rx, ry, 0.084])
            g.apply_transform(
                np.array(
                    [
                        [self.t[0], 0, self.n[0], 0],
                        [0, 1, 0, 0],
                        [self.t[1], 0, self.n[1], 0],
                        [0, 0, 0, 1],
                    ]
                )
            )
            g.apply_translation(self.point(x, y, z))
            self.groups["trim"].append(g)

        oval(0.11, 8.73, 0.91, 0.29, 0.959)
        oval(-0.83, 8.98, 0.33, 0.41, 0.999)
        oval(-1.04, 8.92, 0.17, 0.17, 1.069)
        for x in [-0.81, -0.52, 0.54, 0.87]:
            self.rod("trim", (x, 8.68, 0.99), (x - 0.08, 8.18, 0.99), 0.089)
            oval(x - 0.13, 8.17, 0.145, 0.064, 1.01)
        for i in range(8):
            self.rod(
                "trim",
                (-0.32, 8.8, 0.97),
                (0.3 + i * 0.126, 9.37 - i * 0.043, 0.98),
                0.051,
            )
        for a, b in itertools.pairwise(
            [(1, 8.72), (1.3, 8.83), (1.36, 9.23), (1.16, 9.36), (0.99, 9.28)]
        ):
            self.rod("trim", (*a, 0.984), (*b, 0.984), 0.043)
        self.box("sand", -1.21, 8.43, 0.97, 0.45, 0.48, 0.12)

    def gate(self):
        B = self.box
        gate = self.features["MN_MAU_MN_MAU_SUP"][22]
        a, b = self.departure["gate"]["chainage_m"]
        near, far = [np.array(self.line.interpolate(s).coords[0]) for s in [a, b]]
        if gate.boundary.distance(Point(near)) > 0.01:
            raise ValueError("gate plan")
        forward = unit(far - near)
        across = forward[::-1] * [-1, 1]
        self.facade(near, across, -forward)
        self.y = self.ground((near + 0.15 * forward)[None])[0]
        self.photo_frame("gate")
        # Preserve the three old through-clearances. Front rustication runs
        # up the piers, around the arches and under the attic storey.
        for x, w in [(-7.35, 2.18), (-3.515, 1.82), (3.515, 1.82), (7.35, 2.18)]:
            B("masonry", x, 3.56, 0.36, w, 7.56, 0.68)
            for j in range(16):
                B(
                    "stone" if j % 3 else "trim",
                    x,
                    j * 0.44 + 0.21,
                    0.77,
                    1.035 if j > 1 else 1.18,
                    0.421,
                    0.214 if j % 2 else 0.26,
                )
            for y, width, h in [
                (0.15, 1.29, 0.3),
                (5.05, 1.15, 0.135),
                (6.16, 1.24, 0.173),
                (6.36, 1.34, 0.194),
                (6.59, 1.52, 0.221),
            ]:
                B("trim", x, y, 0.84, width, h, 0.37)
        for x, r, spring, rise in [
            (-5.34, 0.91, 2.45, 0.91),
            (0, 2.6, 2.44, 1.66),
            (5.34, 0.91, 2.45, 0.91),
        ]:
            self.arch(x, spring, r, rise, 0.75, "trim", 0.157)
            for u, v in itertools.pairwise(np.linspace(0, np.pi, 25)):
                y = spring + rise
                ll = x + r * np.cos(u)
                rr = x + r * np.cos(v)
                self.patch(
                    "stone",
                    [
                        (ll, spring + rise * np.sin(u), 0.69),
                        (rr, spring + rise * np.sin(v), 0.69),
                        (rr, y + 0.22, 0.69),
                        (ll, y + 0.22, 0.69),
                    ],
                )
                self.patch(
                    "shadow",
                    [
                        (ll, spring + rise * np.sin(u), 0.695),
                        (rr, spring + rise * np.sin(v), 0.695),
                        (rr, spring + rise * np.sin(v), 0),
                        (ll, spring + rise * np.sin(u), 0),
                    ],
                )
            B("stone", x, (y + 7.61) / 2, 0.4, 2 * r, 7.18 - y, 0.59)
            for j in range(-4, 5):
                c = x + j * r * 0.211
                self.patch(
                    "trim" if j % 2 else "stone",
                    [
                        (c - 0.099 * r, 5.14, 0.78),
                        (c + 0.099 * r, 5.14, 0.78),
                        (c + 0.115 * r + j * 0.029, 6.06, 0.78),
                        (c - 0.116 * r + j * 0.029, 6.06, 0.78),
                    ],
                )
            if x:
                B("shadow", x, 4.28, 0.701, 1.51, 1.03, 0.024)
                B("stone", x, 4.28, 0.729, 1.42, 0.94, 0.045)
        B("shadow", 0, 4.92, 0.75, 3.68, 1.28, 0.19)
        B("sand", 0, 4.92, 0.86, 3.5, 1.11, 0.132)
        for y in [4.38, 4.56, 5.45]:
            B("trim", 0, y, 0.946, 3.63, 0.084, 0.173)
        for y, h, w, d, k in [
            (6.86, 0.39, 17.19, 1.59, "stone"),
            (7.13, 0.14, 17.63, 1.88, "trim"),
            (8.13, 1.88, 16.09, 1.32, "intonaco"),
            (9.12, 0.166, 16.32, 1.43, "roof"),
        ]:
            B(k, 0, y, 0.04, w, h, d)
        B("stone", 0, 8.61, 0.55, 5.19, 2.61, 0.44)
        B("wood", 0, 8.66, 0.794, 4.05, 1.94, 0.085)
        B("sand", 0, 8.66, 0.846, 3.92, 1.76, 0.061)
        self.relief()
        for sign in [-1, 1]:
            B("trim", sign * 2.39, 8.58, 0.81, 0.41, 2.61, 0.34)
            for j in range(7):
                x = 2.61 + j * 0.46
                h = 1.76 * (1 - j / 7) ** 2
                B("stone", sign * x, 7.17 + h / 2, 0.757, 0.479, h + 0.17, 0.24)
            B("stone", sign * 7.82, 7.55, 0.61, 0.739, 0.85, 0.86)
            for j in range(8):
                size = 0.655 - 0.069 * j
                B("trim", sign * 7.82, 8.12 + j * 0.209, 0.61, size, 0.211, size)
            self.rod(
                "stone", (sign * 7.82, 9.74, 0.61), (sign * 7.82, 9.98, 0.61), 0.086
            )
            self.rod("stone", (0, 11.37, 0.85), (sign * 2.95, 10.21, 0.85), 0.155)
            self.rod("trim", (0, 11.19, 0.88), (sign * 2.79, 10.12, 0.88), 0.067)
        self.patch(
            "stone", [(-2.95, 10.19, 0.75), (2.95, 10.19, 0.75), (0, 11.37, 0.75)]
        )
        B("trim", 0, 10.06, 0.64, 5.94, 0.28, 0.69)
        B("stone", 0, 9.78, 0.75, 5.46, 0.25, 0.38)
        # Recessed stone courses and chamfered lateral frames.
        for sign in [-1, 1]:
            for dx in [4.8, 5.9]:
                B("trim", sign * dx, 4.27, 0.782, 0.19, 1.13, 0.14)
            B("stone", sign * 5.34, 4.84, 0.81, 1.44, 0.14, 0.15)
            for j in range(6):
                B("trim", sign * 5.34, 4.72 - j * 0.144, 0.771, 0.93, 0.133, 0.05)
            for dx in [2.85, 4.18, 6.49, 7.91]:
                for j in range(12):
                    B("stone", sign * dx, j * 0.417 + 0.22, 0.716, 0.376, 0.39, 0.14)
        # Ground the outside piers into the sloping escarpment without
        # narrowing or filling the pedestrian passage.
        for sign in [-1, 1]:
            B("masonry", sign * 7.42, -2.62, 0.21, 2.26, 5.27, 1.02, True)
            B("masonry", sign * 11.42, -1.92, -0.52, 6.1, 10.48, 1.47, True)
            B("trim", sign * 11.42, 3.37, -0.52, 6.18, 0.18, 1.64)
        # Plain city-side plaster surround in the reverse view.
        self.facade(far, -across, forward)
        self.y = self.ground((far - 0.15 * forward)[None])[0]
        B("intonaco", 0, 5.59, 0.48, 16.98, 2.89, 0.59)
        for x in [-6, 0, 6]:
            B("stone", x, 5.86, 0.85, 1.74, 1.26, 0.28)
            B("gate", x, 5.86, 1.03, 1.42, 1.03, 0.12)
            for j in [-0.5, -0.25, 0, 0.25, 0.5]:
                B("iron", x + j, 5.86, 1.13, 0.033, 1.04, 0.066)
        self.y = 0.0


def build(out):
    pinned(PARENT / "manifest.json", SHA)
    manifest = json.loads((PARENT / "manifest.json").read_bytes())
    site = Avenue(manifest)
    changes = {
        FACADE,
        "funicolare-bassa.glb",
        *(p["id"] + "/" + street.STREET for p, _, _ in site.parts),
    }
    stage(PARENT, out, SHA, changes)
    site.villa()
    site.gate()
    site.flush(out, manifest, "architecture")
    edges = list(street.facade_edges(site))
    trunks = street.replace_context(site, out, manifest, edges)
    for start, end, tag in [
        (103, 260, "lower"),
        (260, 440, "terraces"),
        (440, 712, "upper"),
    ]:
        for edge in edges:
            if start <= edge[1] < end:
                street.residence(site, edge)
        street.roofs(site, {e[0] for e in edges if start <= e[1] < end})
        site.flush(out, manifest, tag)
    street.public_realm(site)
    site.flush(out, manifest, "streetscape")
    for tag, group in zip(["grove", "gardens"], np.array_split(trunks, 2), strict=True):
        street.trees(site, group)
        site.flush(out, manifest, tag)
    site.report["collision"] = street.collision(site, PARENT, out, manifest)
    street.surface_pass(site, PARENT, out, REF, ASPHALT)
    site.report.update(
        parent=SHA,
        owner_accepted=False,
        scope="Viale Vittorio Emanuele II through Porta Sant’Agostino",
        references={p.name: digest(p) for p in sorted(REF.glob("*.jpg"))},
        asphalt_imported=True,
        counts=dict(site.count),
    )
    write_json(out / "viale.json", site.report)
    manifest["viale_receipt_sha256"] = digest(out / "viale.json")
    write_json(out / "manifest.json", manifest)
    print(digest(out / "manifest.json"))


if __name__ == "__main__":
    build(Path(sys.argv[1]))

# SPDX-License-Identifier: GPL-3.0-only
"""Cycle 08 scenic delta on the accepted Cycle 07 package."""

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import shapely
import trimesh
from osgeo import ogr
from PIL import Image
from shapely.geometry import LineString, Point

from geo.archive import digest
from tools.c04 import mura_join
from tools.c04 import mura_landmarks as landmarks
from tools.c04 import mura_promenade as promenade
from tools.c04 import viale_street as street
from tools.c04.corridor_ground import local
from tools.c04.corridor_hills import load_parts
from tools.c04.corridor_mura import floor_view
from tools.c04.corridor_mura_objects import levels
from tools.c04.corridor_mura_panorama import source_bounds
from tools.c04.corridor_overlay import FACADE, stage
from tools.c04.corridor_sources import DBGT, load_dtm, rows, write_json
from tools.c04.corridor_viale_objects import surface
from tools.c04.funicolare import frame, material, projected, proxy
from tools.c04.roadside_corridor import routes
from tools.c04.roadside_geometry import face_keys
from tools.c04.roadside_pass import add, glb, pinned, verified_scene
from tools.c04.viale import ASPHALT, REF, SRC, Avenue

PARENT = Path("output/cycle07/review")
SHA = "be04d98f4dcdf368f897fbf7013141ec5cc2ad30ca6728ff7e929a77ec8f16a0"
PHOTO = Path("output/cycle08/refs")
LANDMARK = "ceb7a0c8c71c7f110655dde00aa72d295d3f04bcd1970733797b9577dce5c6d5"
CONTEXT = "viale-delle-mura.glb"
STATIONS = [
    18,
    96,
    212,
    345,
    488,
    629,
    748,
    807,
    824,
    872,
    984,
    1094,
    1190,
    1315,
    1435,
    1510,
    1610,
    1683,
]


def read(path):
    return json.loads(path.read_bytes())


class Mura(Avenue):
    def __init__(self, m):
        self.root = Path("output/cycle06")
        pinned(self.root / "model.json", read(PARENT / "cycle06.json")["authoring"])
        self.model = read(self.root / "model.json")
        self.count = Counter()
        self.colliders = []
        self.cards = []
        self.rng = np.random.default_rng(808)
        self.reset_batch()
        self.context = read(PARENT / "mura.json")
        self.old = verified_scene(PARENT / CONTEXT, m["mura_sha256"])
        self.colle = verified_scene(
            PARENT / "colle-aperto/landmarks-provisional.glb", LANDMARK
        )
        pinned(SRC / "dbgt.gpkg", DBGT)
        pinned(
            SRC / "aerial-01/orthophoto.png",
            "f36262452490ab6183567ed0b9dd2f4748c4e52193790800f1e8aa91623e2fca",
        )
        pinned(PARENT / "route.geojson", self.context["route_sha256"])
        self.routes = routes(PARENT)
        props, self.line = self.routes[1]
        if (
            props["name"] != "viale_delle_mura"
            or abs(self.line.length - 1697.14) > 0.01
        ):
            raise ValueError("route scope")
        area = self.line.buffer(90)
        self.dtm = load_dtm(
            Path("cache/dtm-probe/source-mosaic.tif"),
            source_bounds((-200, -200, 1400, 1750)),
        )
        self.parts = load_parts(PARENT, m)
        self.support, self.road = floor_view(self.parts)
        self.ground = lambda xy: levels(self.support, self.dtm, xy)
        ds = ogr.Open(str(SRC / "dbgt.gpkg"))
        self.features = {}
        for name in [
            "UN_VOL",
            "AC_PED",
            "AC_VEI",
            "AR_VRD_AR_VRD_SUP",
            "ALBERO",
            "FIL_AL",
            "MN_MAU_MN_MAU_SUP",
            "EL_STR",
        ]:
            self.features[name] = {
                i: local(shapely.force_2d(g))
                for i, g, _ in rows(ds, name, source_bounds(area.bounds))
            }
        self.skyline = {
            i: local(shapely.force_2d(g))
            for i, g, _ in rows(ds, "UN_VOL", source_bounds((585, 1290, 1010, 1430)))
            if i in (7198, 7092, 3111)
        }
        self.roadplan = shapely.union_all(list(self.features["AC_VEI"].values()))
        self.volume = self.features["UN_VOL"]
        self.occupied = shapely.union_all(
            [shapely.make_valid(p) for p in self.volume.values()]
        )
        self.report = {
            "parent": SHA,
            "owner_accepted": False,
            "cameras": {},
            "detailed_edges": [],
            "trees": [],
            "layers": {},
            "stations": STATIONS,
            "route_m": self.line.length,
        }
        self.y = 0.0

    def flush_layer(self, out, m, name):
        if self.cards:
            self.leaf_cards()
            self.cards = []
        self.batch("Mura ")
        path = f"mura-{name}.glb"
        result = glb(out / path, self.scene)
        self.report["layers"][name] = result
        m["mura_layers"][name] = result["sha256"]
        self.reset_batch()
        print(path, result, flush=True)


def elevations(s):
    ids = s.context["building_fids"]
    edges = shapely.STRtree([s.volume[i].boundary for i in ids])
    shapely.prepare(s.occupied)
    for k in ["plaster", "warm_plaster", "pale_plaster"]:
        for first, second in s.old.geometry[k].triangles.reshape(-1, 2, 3, 3):
            a, b = first[:2, [0, 2]]
            c = (a + b) * 0.5
            p = Point(c)
            if np.linalg.norm(b - a) < 2.57 or s.line.distance(p) > 44:
                continue
            fid = ids[edges.nearest(p)]
            if s.volume[fid].boundary.distance(p) > 0.003:
                raise ValueError("unregistered wall")
            t, n = frame(a, b)
            if s.occupied.covers(Point(c + 0.18 * n)):
                n = -n
            station = s.line.project(p)
            if (
                s.occupied.covers(Point(c + 0.18 * n))
                or (s.path(station)[0] - c) @ n < -3
            ):
                continue
            if fid == 17923 and c[0] > 472 and c[1] > 663:
                continue
            low = max(first[:2, 1])
            top = min(first[2, 1], second[2, 1])
            if top - low < 3.2:
                continue
            yield fid, station, a, b, c, t, n, low, top


def rebuild_context(s, out, m, edges):
    # Keep every shell vertex and existing kerb, paint, deck and coping.
    # Retire only old tree models, superseded gate faces and window boxes.
    lines = [LineString([e[2], e[3]]) for e in edges]
    lines.append(LineString([[472.6, 681.14], [474.81, 672.82], [476.69, 662.96]]))
    index = shapely.STRtree(lines)
    result = trimesh.Scene()
    for tag, g in s.old.geometry.items():
        if tag in {
            "gate_stone",
            "gate_marble",
            "vault",
            "tree_crown",
            "tree_crown_shade",
            "crown_light",
            "cypress",
        }:
            continue
        if tag == "tree_trunk":
            # 487 seven-sided cylinders follow the timber bench boards.
            boards = len(g.faces) - 28 * len(s.context["tree_fids"])
            if boards < 0 or boards % 12:
                raise ValueError("unexpected trunks")
            g.update_faces(np.arange(len(g.faces)) < boards)
            g.remove_unreferenced_vertices()
        if tag in {
            "glazing",
            "shutter",
            "stone_trim",
            "roadside kerbstone",
            "lamp",
            "lamp_glass",
        }:
            xy = g.triangles_center[:, [0, 2]]
            keep = np.ones(len(xy), dtype=bool)
            if not tag.startswith("lamp"):
                ids, _ = index.query(
                    shapely.points(xy), predicate="dwithin", distance=0.38
                )
                keep[ids] = False
            if tag.startswith("lamp") or tag in {"stone_trim", "roadside kerbstone"}:
                keep &= ~shapely.dwithin(
                    s.features["MN_MAU_MN_MAU_SUP"][42], shapely.points(xy), 1.1
                ) | (g.triangles_center[:, 1] < -22)
            g.update_faces(keep)
            g.remove_unreferenced_vertices()
        if not len(g.faces):
            continue
        if tag in {"bastion_masonry", "roadside masonry"}:
            s.groups["masonry"].append(surface(g.vertices, g.faces))
            s.count["fortification_faces"] += len(g.faces)
            continue
        if tag in {"plaster", "warm_plaster", "pale_plaster"}:
            mat = proxy("plaster")
            mat.baseColorFactor = {
                "plaster": [0.98, 0.83, 0.66, 1.0],
                "warm_plaster": [0.96, 0.68, 0.5, 1.0],
                "pale_plaster": [0.95, 0.99, 0.97, 1.0],
            }[tag]
            g = projected(g, mat, 4.2)
        add(result, g, tag)
    info = glb(out / CONTEXT, result)
    m["mura_sha256"] = info["sha256"]
    s.report["context"] = info


def road_material():
    for k, h in ASPHALT.items():
        pinned(REF / (k + ".jpg"), h)
    arm = Image.open(REF / "arm.jpg")
    return material(
        "Asphalt 02 • Rob Tuytel • Poly Haven CC0",
        baseColorTexture=Image.open(REF / "Diffuse.jpg"),
        normalTexture=Image.open(REF / "nor_gl.jpg"),
        metallicRoughnessTexture=arm,
        occlusionTexture=arm,
        metallicFactor=0,
        roughnessFactor=1.0,
    )


def floor_finish(s, out, m, changed):
    asphalt = road_material()
    mats = {"asphalt": asphalt, **{k: proxy(k) for k in ["cobbles", "masonry", "moss"]}}
    s.report["floor"] = {}
    for part in m["parts"]:
        rel = Path(part["id"]) / street.STREET
        if str(rel) not in changed:
            continue
        old = verified_scene(PARENT / rel, part["street_sha256"])
        new = trimesh.Scene()
        groups = {k: [] for k in mats}
        for tag, g in old.geometry.items():
            label = tag.split()[0]
            if label not in {
                "mura_road",
                "mura_paving",
                "mura_stone",
                "planted",
                "road",
                "pedestrian",
            }:
                add(new, g, tag)
                continue
            pts = shapely.points(g.triangles_center[:, [0, 2]])
            active = shapely.dwithin(pts, s.line, 23)
            if not label.startswith("mura"):
                active &= ~shapely.dwithin(pts, s.routes[0][1], 12)
            kind = {
                "mura_road": "asphalt",
                "road": "asphalt",
                "mura_paving": "cobbles",
                "pedestrian": "cobbles",
                "mura_stone": "masonry",
                "planted": "moss",
            }[label]
            steep = (np.abs(g.face_normals[:, 1]) < 0.90) & (
                shapely.distance(pts, s.line) > 3.4
            )
            for k, mask in [
                (kind, active & ~steep),
                ("masonry" if kind != "moss" else "moss", active & steep),
            ]:
                if mask.any():
                    groups[k].append(surface(g.vertices, g.faces[mask]))
            if (~active).any():
                keep = g.copy()
                keep.update_faces(~active)
                keep.remove_unreferenced_vertices()
                add(new, keep, tag)
        counts = {}
        for k, batch in groups.items():
            if batch:
                mesh = trimesh.util.concatenate(batch)
                counts[k] = len(mesh.faces)
                add(
                    new,
                    projected(mesh, mats[k], 3 if k == "asphalt" else 3.65),
                    "Mura " + k,
                )
        if not counts:
            (out / rel).symlink_to((PARENT / rel).resolve())
            continue
        info = glb(out / rel, new)

        def keys(sc):
            return Counter(
                k for g in sc.geometry.values() for k in face_keys(g.triangles)
            )

        if keys(old) != keys(verified_scene(out / rel, info["sha256"])):
            raise ValueError("floor drift")
        part["street_sha256"] = info["sha256"]
        s.report["floor"][part["id"]] = dict(info, unchanged_faces=True, finish=counts)
        print(rel, counts, flush=True)


def build(out):
    ogr.UseExceptions()
    pinned(PARENT / "manifest.json", SHA)
    s = Mura(read(PARENT / "manifest.json"))
    changes = {FACADE, CONTEXT}
    for part, v, f in s.parts:
        xy = v[:, [0, 2]]
        if (
            part["id"] != "colle-aperto"
            and s.line.distance(shapely.box(*xy.min(axis=0), *xy.max(axis=0))) < 23
        ):
            changes.add(part["id"] + "/" + street.STREET)
    m = stage(PARENT, out, SHA, changes)
    m["mura_layers"] = {}
    edges = list(elevations(s))
    print("elevations", len(edges), flush=True)
    rebuild_context(s, out, m, edges)
    promenade.curtains(s)
    s.flush_layer(out, m, "ramparts")
    for start, end, tag in [
        (0, 315, "east"),
        (315, 630, "andrea"),
        (630, 896, "palazzi"),
        (896, 1230, "grata"),
        (1230, 1700, "west"),
    ]:
        block = [e for e in edges if start <= e[1] < end]
        for edge in block:
            street.residence(s, edge)
        street.roofs(s, {e[0] for e in block})
        if block:
            s.flush_layer(out, m, tag)
    promenade.streets(s)
    s.flush_layer(out, m, "promenade")
    for i, ids in enumerate(np.array_split(s.context["tree_fids"], 5)):
        promenade.plant(s, ids)
        s.flush_layer(out, m, f"grove{i}")
    s.report["collision"] = street.collision(s, PARENT, out, m)
    floor_finish(s, out, m, changes)
    finish(s, out, m)


def finish(s, out, m):
    s.rng = np.random.default_rng(809)
    s.colliders = []
    landmarks.giacomo(s)
    landmarks.palazzo(s)
    landmarks.alessandro(s)
    promenade.skyline(s)
    landmarks.finish(s)
    s.flush_layer(out, m, "monuments")
    mura_join.arrival(s, PARENT, out, m, road_material())
    mura_join.plinth(s)
    s.flush_layer(out, m, "join")
    # Bind the original prefix before appending the second set of faces.
    initial = s.report["collision"]
    added = street.collision(s, out, out, m)
    added["added"] += initial["added"]
    added["min_vertex_offset_m"] = min(
        initial["min_vertex_offset_m"], added["min_vertex_offset_m"]
    )
    s.report["collision"] = added
    s.report.update(
        counts=dict(s.count),
        references={p.name: digest(p) for p in sorted(PHOTO.glob("[0-9].jpg"))},
        fits=digest(PHOTO.parent / "cameras/fits.json"),
    )
    write_json(out / "cycle08.json", s.report)
    m["cycle08_sha256"] = digest(out / "cycle08.json")
    write_json(out / "manifest.json", m)
    print(digest(out / "manifest.json"))


if __name__ == "__main__":
    build(Path(sys.argv[1]))

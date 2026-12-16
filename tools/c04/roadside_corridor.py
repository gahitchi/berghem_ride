# SPDX-License-Identifier: GPL-3.0-only
"""Extend the C04 roadside material pass along the existing primary ride."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import shutil
import tempfile

import numpy as np
import shapely
from shapely.geometry import Point, shape
import trimesh

from geo.archive import digest
from tools.c04.corridor_ground import local
from tools.c04.corridor_hills import load_parts
from tools.c04.corridor_mura import floor_view
from tools.c04.corridor_sources import write_json
from tools.c04.roadside_geometry import coping_section, face_keys
from tools.c04.roadside_materials import texture
from tools.c04.roadside_pass import add, glb, pinned, subset, verified_scene

SAN_VIGILIO = "b9c30270da043351fc26db6f73988608e6059af38815ef278447748338322431"
TILE_MATERIALS = {"road": "asphalt", "mura_road": "asphalt",
                  "pedestrian": "slab", "mura_paving": "setts",
                  "hill_cobbles": "cobbles", "mura_stone": "masonry",
                  "wall_evidence": "masonry", "hill_cut": "soil"}
LAYERS = {
    "funicolare-bassa.glb": ("departure_sha256", {"stone_trim": "kerbstone", "gate_stone": "masonry"}),
    "viale-delle-mura.glb": ("mura_sha256", {"bastion_masonry": "masonry", "stone_trim": "kerbstone"}),
    "west-hills.glb": ("hills_sha256", {"bastion_masonry": "masonry", "hill_rubble": "masonry",
                                      "stone_trim": "kerbstone"}),
}
CAMERA_STATIONS = {
    "funicolare-bassa": (0, 11., 16., 1.1),
    "viale-vittorio-emanuele": (0, 353., 14., .9),
    "sant-agostino": (1, 12., 18., .85),
    "mura-east": (1, 36., 14., 1.4),
    "mura-san-giacomo": (1, 798., 16., 1.7),
    "mura-san-giovanni": (1, 1365., 12., 1.7),
    "colle-aperto-join": (2, 48., 11., 1.1),
    "beltrami": (3, 60., 11., .75),
    "cavagnis-hairpin": (4, 507., 10., .7),
    "san-vigilio": (5, 65., 12., 1.1),
}


def routes(base):
    return [(entry["properties"], local(shape(entry["geometry"])))
            for entry in json.loads((base / "route.geojson").read_bytes())["features"]]


def style(mesh):
    return getattr(getattr(mesh.visual, "material", None), "name", None)


def visual_ground(out, base, manifest, area, *, exclude):
    result = {}
    for part in manifest["parts"]:
        name = part["id"]
        # The validated Colle Aperto landmark/ground package has a runtime
        # presentation pin. The separately generated seam remains eligible.
        if name == "colle-aperto":
            continue
        path = Path(name) / "street-material-preview.glb"
        before = verified_scene(base / path, part["street_sha256"])
        target = trimesh.Scene()
        counts = defaultdict(int)
        for tag, mesh in before.geometry.items():
            kind = TILE_MATERIALS.get(style(mesh))
            if kind is None:
                add(target, mesh, tag)
                continue
            points = shapely.points(mesh.triangles_center[:, [0, 2]])
            active = shapely.covers(area, points) & ~shapely.covers(exclude, points)
            if active.any():
                wall = kind in {"masonry", "soil"}
                add(target, texture(subset(mesh, active), kind, wall=wall, resolution=512,
                                    double_sided=wall), tag + " " + kind)
                counts[kind] += int(active.sum())
            if (~active).any():
                add(target, subset(mesh, ~active) if active.any() else mesh, tag)
        if not counts:
            continue
        payload = glb(out / path, target)
        reopened = trimesh.load_scene(out / path, process=False)
        triangles = [Counter(key for mesh in scene.geometry.values() for key in face_keys(mesh.triangles))
                     for scene in (before, reopened)]
        if triangles[0] != triangles[1]:
            raise ValueError(f"{name}: ground geometry changed")
        part["street_sha256"] = payload["sha256"]
        result[name] = {**payload, "retextured_faces": dict(counts)}
    return result


def caps(mesh, walls, height, area):
    """Match thin original coping quads to the adjacent existing wall crest."""
    faces = mesh.faces
    remove = np.zeros(len(faces), dtype=bool)
    additions = []
    length = 0.
    for i in np.flatnonzero(np.abs(mesh.face_normals[:-1, 1]) > .93):
        if remove[i] or abs(mesh.face_normals[i + 1, 1]) < .93:
            continue
        a, b, c = faces[i]
        e, d, f = faces[i + 1]
        if e != b or f != c or d in (a, b, c):
            continue
        rims = mesh.vertices[[a, b, c, d]]
        longitudinal = np.linalg.norm(rims[1, [0, 2]] - rims[0, [0, 2]])
        width = np.linalg.norm(rims[2, [0, 2]] - rims[0, [0, 2]])
        if not (.18 < width < .69 and .40 < longitudinal < 3.8):
            continue
        # Search just beyond the trim overhang and compare the cap's actual
        # level to a nearby masonry triangle's recorded crest.
        point = Point(rims.mean(axis=0)[[0, 2]])
        if not area.covers(point):
            continue
        matches = walls.query(point, predicate="dwithin", distance=.37)
        y = float(np.max(rims[:, 1]))
        if not np.any(abs(height[matches] - y) < .16):
            continue
        additions.append(coping_section(rims[:2], rims[2:]))
        remove[i:i + 2] = True
        length += longitudinal
    return remove, additions, length


def visual_structures(out, base, m, area):
    result = {}
    for path, (slot, styles) in LAYERS.items():
        scene = verified_scene(base / path, m[slot])
        walls = [mesh.triangles for mesh in scene.geometry.values() if style(mesh) == "bastion_masonry"]
        if walls:
            triangles = np.concatenate(walls)
            highest = np.sort(triangles[:, :, 1], axis=1)[:, -1]
            xy = triangles[:, :, [0, 2]]
            edges = xy[:, [[0, 1], [1, 2], [2, 0]], :]
            edge = np.linalg.norm(np.diff(edges, axis=2), axis=-1).squeeze(2).argmax(axis=1)
            wall_index = shapely.STRtree(shapely.linestrings(edges[np.arange(len(edge)), edge]))
        target = trimesh.Scene()
        total_m = 0.
        finishes = defaultdict(list)
        counts = defaultdict(int)
        for tag, mesh in scene.geometry.items():
            kind = styles.get(style(mesh))
            if kind is None:
                add(target, mesh, tag)
                continue
            centers = shapely.points(mesh.triangles_center[:, [0, 2]])
            chosen = shapely.covers(area, centers)
            removed = np.zeros(len(mesh.faces), dtype=bool)
            if walls and kind == "kerbstone" and chosen.any():
                removed, additions, length = caps(mesh, wall_index, highest, area)
                finishes[kind].extend(additions)
                total_m += length
            chosen &= ~removed
            if chosen.any():
                finishes[kind].append(subset(mesh, chosen))
                counts[kind] += int(chosen.sum())
            retain = ~chosen & ~removed
            if retain.any():
                add(target, subset(mesh, retain) if not retain.all() else mesh, tag)
        if not counts:
            continue
        for kind, geometries in finishes.items():
            add(target, texture(trimesh.util.concatenate(geometries), kind, wall=True,
                                resolution=512, double_sided=True), "roadside " + kind)
        packet = glb(out / path, target)
        m[slot] = packet["sha256"]
        result[path] = {**packet, "retextured_faces": dict(counts), "coping_m": total_m,
                        "original_triangles": sum(len(mesh.faces) for mesh in scene.geometry.values())}
    return result


def viewpoints(lines, ground):
    result = {}
    for name, (section, station, look, offset) in CAMERA_STATIONS.items():
        line = lines[section]
        station = min(station, line.length - 1)
        eye, focus = shapely.get_coordinates(shapely.line_interpolate_point(line, [station, station + look]))
        if np.linalg.norm(focus - eye) < 1:
            continue
        tangent = focus - eye
        sideways = tangent[::-1] * [1, -1] / np.linalg.norm(tangent)
        y0, y1 = ground(np.array([eye, focus]))
        focus = focus + offset * sideways
        result[name] = {"eye": [eye[0], float(y0) + 1.58, eye[1]],
                        "target": [focus[0], float(y1) + 1.21, focus[1]], "lens": 25}
    return result


def build(base, output):
    pinned(base / "manifest.json", SAN_VIGILIO)
    manifest = json.loads((base / "manifest.json").read_bytes())
    pinned(base / "roadside-pass.json", manifest["roadside_pass_sha256"])
    saved = json.loads((base / "roadside-pass.json").read_bytes())
    primary = [line for meta, line in routes(base) if meta["role"] == "primary"]
    active = shapely.union_all(primary[:-1]).buffer(10.)
    castle = primary[-1].buffer(7.5)
    structure_area = shapely.union_all(primary[:-1]).buffer(20.).difference(primary[-1].buffer(7.5))
    ground, _ = floor_view(load_parts(base, manifest))
    if output.exists():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(prefix=".roadside-corridor-", dir=output.parent) as temp:
        out = Path(temp) / "candidate"
        shutil.copytree(base, out, ignore=lambda root, _: {"manifest.json", "review-cameras.json"} if Path(root) == base else set())
        tiles = visual_ground(out, base, manifest, active, exclude=castle)
        structures = visual_structures(out, base, manifest, structure_area)
        checks = {}
        for path, old_sha in saved["preserved_payloads"].items():
            if path not in structures:
                pinned(out / path, old_sha)
                checks[path] = old_sha
        route_length = sum(line.length for line in primary)
        common_camera = json.loads((base / "review-cameras.json").read_text())
        common_camera.update(viewpoints(primary, ground))
        write_json(out / "review-cameras.json", common_camera)
        report = {"baseline_manifest_sha256": SAN_VIGILIO, "original_castle_manifest_sha256": saved["baseline_manifest_sha256"],
                  "route_length_m": route_length, "sections": [meta["name"] for meta, _ in routes(base) if meta["role"] == "primary"],
                  "ground_visuals": {**saved["ground_visuals"], **tiles}, "scenery_files": [*structures, "san-vigilio-castle.glb"],
                  "corridor_ground": tiles, "corridor_structures": structures, "preserved_payloads": checks,
                  "san_vigilio_pass_sha256": manifest["roadside_pass_sha256"],
                  "production_admitted": False}
        write_json(out / "corridor-roadside-pass.json", report)
        manifest["corridor_roadside_pass_sha256"] = digest(out / "corridor-roadside-pass.json")
        write_json(out / "manifest.json", manifest)
        out.rename(output)
    print(json.dumps(report, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("san_vigilio", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.san_vigilio.resolve(), args.output.resolve())


if __name__ == "__main__":
    main()

# SPDX-License-Identifier: GPL-3.0-only
"""Stage Viale delle Mura on the pinned Viale Review 04 corridor."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import shutil

import numpy as np
from osgeo import ogr
from scipy.ndimage import gaussian_filter1d
import shapely
from shapely.geometry import shape
import trimesh

from geo.archive import digest
from geo.world_mesh import decode
from tools.c04.corridor_departure import collision_mesh, scenery_material
from tools.c04.corridor_ground import CELL, FOOTPRINT, centroid_slopes, local, pack
from tools.c04.corridor_heights import smooth
from tools.c04.corridor_mura_objects import streetscape
from tools.c04.corridor_mura_panorama import panorama
from tools.c04.corridor_sources import ORIGIN, load_dtm, road_surface, write_json
from tools.c04.corridor_viale_objects import surface
from tools.c04.integrated_terrain import ground_sampler, mesh_arrays

BASELINE = "fa9aebe003e32c576bc4c817efbd80f26849588f12547aeaef7322b5c787f2d3"


def frame(line, s):
    def xy(t):
        return shapely.get_coordinates(shapely.line_interpolate_point(line, t))

    middle = xy(s)
    tangent = xy(np.minimum(s + 2, line.length)) - xy(np.maximum(s - 2, 0))
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    return middle, tangent[:, ::-1] * [-1, 1]


def height_controls(line, dtm, road):
    s = np.linspace(0, line.length, 1 + int(np.ceil(line.length)))
    center, cross = frame(line, s)
    left, right = center - 1.15 * cross, center + 1.15 * cross
    z = np.column_stack([dtm(left), dtm(center), dtm(right)])
    contained = np.column_stack([shapely.covers(road, shapely.points(p)) for p in (left, center, right)])
    # Keep blind raster samples across retaining edges out of the road fit.
    z[:, 0] = np.where(contained[:, 0], z[:, 0], z[:, 1])
    z[:, 2] = np.where(contained[:, 2], z[:, 2], z[:, 1])
    center_z = gaussian_filter1d(np.median(z, axis=1), 1.35, mode="nearest")
    crossfall = gaussian_filter1d(np.clip((z[:, 2] - z[:, 0]) / 2.3, -.10, .10), 2., mode="nearest")
    return s, center_z, crossfall


def reconstruction(parts, line, inbound, road, dtm):
    stations, level, crossfall = height_controls(line, dtm, road)
    xy, inverse = np.unique(np.vstack([v[:, [0, 2]] for _, v, _ in parts]), axis=0, return_inverse=True)
    old = np.full(len(xy), np.inf)
    np.minimum.at(old, inverse, np.concatenate([v[:, 1] for _, v, _ in parts]))
    points = shapely.points(xy)
    distance = shapely.distance(points, line)
    seam = shapely.distance(points, FOOTPRINT)
    prior = shapely.distance(points, inbound)
    active = (distance < 41) & (seam > 8) & (prior > 11)
    p = points[active]
    s = shapely.line_locate_point(line, p)
    blend = smooth((s - 12) / 26) * smooth((line.length - s) / 25)
    blend *= smooth((41 - distance[active]) / 20) * smooth((seam[active] - 8) / 15)
    blend *= smooth((prior[active] - 11) / 10)
    ground = dtm(xy[active])
    middle, cross = frame(line, s)
    offset = np.sum((xy[active] - middle) * cross, axis=1)
    # The mapped pavement, bays and junctions already occupy the shared
    # subdivision. Use a road-level fit on the traffic strip and raw LiDAR
    # on the broader paved apron and on either side of the road.
    on_road = shapely.covers(road, p)
    road_weight = smooth((8.5 - distance[active]) / 3.2) * on_road
    plane = np.interp(s, stations, level) + offset * np.interp(s, stations, crossfall)
    ground += (plane - ground) * road_weight
    shift = np.zeros(len(xy))
    shift[active] = (ground - old[active]) * blend
    # The same delta applies to identical planar points in every part,
    # including the upper and lower endpoints of vertical ground faces.
    return np.split(shift[inverse], np.cumsum([len(v) for _, v, _ in parts])[:-1])


def floor_view(parts):
    vs, fs, streets = [], [], []
    offset = 0
    for part, vertices, faces in parts:
        ground = faces[:part["ground_count"]]
        vs.append(vertices)
        fs.append(ground[:, :3] + offset)
        streets.append(vertices[ground[ground[:, 4] == 1, :3]])
        offset += len(vertices)
    return ground_sampler(np.vstack(vs), np.vstack(fs)), np.vstack(streets)


def save_scene(path, groups):
    scene = trimesh.Scene()
    for name, meshes in groups.items():
        mesh = trimesh.util.concatenate(meshes)
        mesh.visual = scenery_material(mesh, name)
        scene.add_geometry(mesh, node_name=name, geom_name=name)
    path.write_bytes(trimesh.exchange.gltf.export_glb(scene, include_normals=True))
    return {"meshes": len(scene.geometry), "triangles": sum(len(g.faces) for g in scene.geometry.values())}


def build(args):
    baseline = args.session
    raw = baseline / "manifest.json"
    if digest(raw) != BASELINE:
        raise ValueError("Viale Review 04 manifest changed")
    m = json.loads(raw.read_bytes())
    for name, pin in (("route.geojson", "3201c1123d54d8dc24e575897d35b1c9f6c89e3a33b84904b730e7ad772cf48a"),
                      ("funicolare-bassa.glb", m["departure_sha256"]),
                      ("corridor-facades.brmesh", m["corridor_facade_sha256"])):
        if digest(baseline / name) != pin:
            raise ValueError(f"{name} identity changed")
    if digest(args.dbgt) != m["source_member_sha256"]:
        raise ValueError("DBGT identity changed")
    features = json.loads((baseline / "route.geojson").read_bytes())["features"]
    inbound, mura = [shape(f["geometry"]) for f in features[:2]]
    if features[1]["properties"]["name"] != "viale_delle_mura":
        raise ValueError("missing Viale delle Mura")
    line = local(mura)
    domain = shape(json.loads((args.audit / "domain.geojson").read_bytes()))
    ds = ogr.Open(str(args.dbgt))
    road_source, _ = road_surface(ds, mura.buffer(95), "AC_VEI")
    road = local(road_source)
    # Quantized ground pavement edges may move up to half a grid cell.
    road_fit = road.buffer(.018)
    dtm = load_dtm(args.dtm, mura.buffer(370).bounds)
    parts = []
    for part in m["parts"]:
        root = baseline / part["id"]
        for name, key in (("mesh.brmesh", "payload_sha256"), ("street-material-preview.glb", "street_sha256"),
                          ("ground-probes.f32", "probe_sha256")):
            if digest(root / name) != part[key]:
                raise ValueError(f"baseline part mismatch {root / name}")
        parts.append([part, *mesh_arrays(decode((root / "mesh.brmesh").read_bytes()))])
    old_ground, _ = floor_view(parts)
    deltas = reconstruction(parts, line, local(inbound), road_fit, dtm)
    modified, affected = [], []
    for (part, v, f), delta in zip(parts, deltas):
        if part["id"].startswith("colle-aperto") and np.any(delta):
            raise ValueError("protected Colle Aperto vertex changed")
        if np.any(delta):
            v = v.copy()
            v[:, 1] = (v[:, 1] + delta).astype("f4")
            affected.append(part["id"])
        modified.append([part, v, f])
    new_ground, street_tri = floor_view(modified)
    profile = {"before": centroid_slopes(line, dtm, old_ground), "after": centroid_slopes(line, dtm, new_ground)}
    shutil.copytree(baseline, args.output, ignore=lambda root, _: (
        {"manifest.json", *affected} if Path(root) == baseline else set()))
    previously_textured = json.loads((baseline / "departure.json").read_bytes())["textured_ground_parts"]
    new_parts = []
    for part, v, f in modified:
        name = part["id"]
        if name not in affected:
            new_parts.append(part)
            continue
        labels = f[:, 4]
        centroids = shapely.points(v[f[:, :3]].mean(axis=1)[:, [0, 2]])
        s = shapely.line_locate_point(line, centroids)
        styled = (s >= 22) & (s < line.length - 10) & shapely.dwithin(centroids, line, 47)
        styled &= ~shapely.dwithin(centroids, local(inbound), 12)
        street_labels = labels.astype(int)
        street_labels[styled] = np.array([5, 6, 7, 8, -1])[labels[styled]]
        normal = trimesh.triangles.cross(v[f[:, :3]])
        bank = np.linalg.norm(normal[:, [0, 2]], axis=1) > abs(normal[:, 1])*1.15
        street_labels[styled & bank & shapely.dwithin(centroids, line, 15) & (labels == 0)] = 8
        updated = pack(args.output / name, name, v, f[:, :3], labels, part["ground_count"],
                       street_labels=street_labels, texture_detail=name in previously_textured)
        if updated["conservative_codec_bad_faces"]:
            raise ValueError(f"native codec margin in {name}")
        new_parts.append(updated)
    m["parts"] = new_parts
    views = {}
    for name, station in (("mura-east", 36.), ("cento-piane", 590.), ("san-giacomo", 798.),
                          ("santa-grata", 1107.), ("san-giovanni", 1365.)):
        at, cross = frame(line, np.array([station]))
        x, z = np.floor(at[0]/CELL).astype(int)
        views[name] = {"start_part": f"ground-{x:+d}-{z:+d}",
                       "spawn": np.r_[at[0], cross[0, ::-1]*[1,-1]].tolist()}
    m["review_starts"] = views
    print("Mura ground staged", affected, flush=True)

    groups = defaultdict(list)
    colliders = []
    report = streetscape(ds, line, local(inbound), road, dtm, new_ground, street_tri, groups, colliders)
    local_file = args.output / "viale-delle-mura.glb"
    report["scenery"] = save_scene(local_file, groups)
    m["mura_sha256"] = digest(local_file)

    # Keep the original file and bind an aggregate containing its exact
    # triangles, plus the new structures, to the preview manifest.
    base_vertices, base_faces = mesh_arrays(decode((baseline / "corridor-facades.brmesh").read_bytes()))
    combined = args.output / "mura-facades.brmesh"
    report["combined_colliders"] = collision_mesh(combined, [surface(base_vertices, base_faces[:, :3]), *colliders])
    m["mura_facade_sha256"] = digest(combined)
    print("Wall and streetscape staged", report["scenery"], flush=True)

    report["panorama"] = panorama(ds, args.dtm, local(domain), line, args.output)
    m["panorama_sha256"] = digest(args.output / "bergamo-panorama.glb")
    m["panorama_terrain_sha256"] = digest(args.output / "bergamo-terrain.glb")
    report.update({"vertices_regraded": sum(int(np.count_nonzero(d)) for d in deltas),
                   "native_parts_changed": affected, "profile": profile, "route_length_m": line.length,
                   "baseline_manifest_sha256": BASELINE, "terrain_sha256": digest(args.dtm),
                   "route_sha256": digest(args.output / "route.geojson"), "production_admitted": False})
    write_json(args.output / "mura.json", report)
    write_json(args.output / "manifest.json", m)
    print("Bergamo backdrop staged", report["panorama"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("session", "dbgt", "dtm", "audit", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    ogr.UseExceptions()
    build(parser.parse_args())


if __name__ == "__main__":
    main()

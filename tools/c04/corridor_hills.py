# SPDX-License-Identifier: GPL-3.0-only
"""Reconstruct the westbound priority corridor on Mura Review 08."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import shutil

import numpy as np
from osgeo import ogr
from scipy.ndimage import gaussian_filter1d, median_filter
import shapely
from shapely.geometry import LineString, shape
from shapely.ops import substring
import trimesh

from geo.archive import digest
from geo.world_mesh import decode
from tools.c04.corridor_departure import collision_mesh, scenery_material
from tools.c04.corridor_ground import CELL, FOOTPRINT, centroid_slopes, local, pack
from tools.c04.corridor_heights import smooth
from tools.c04.corridor_mura import floor_view, frame
from tools.c04.corridor_mura_panorama import source_bounds
from tools.c04.corridor_sources import ORIGIN, load_dtm, road_surface, rows, write_json
from tools.c04.corridor_viale_objects import surface
from tools.c04.integrated_terrain import mesh_arrays

BASELINE = "a4d7c7003abbdd4691d0c96f5a97dc6bbe2ab0351b2e1443198ef6875225ad90"
ROUTE = "3201c1123d54d8dc24e575897d35b1c9f6c89e3a33b84904b730e7ad772cf48a"
WEST_REFERENCE = "13cd2acad2bdab26c8be569c9ad9e8a0cab0ce7ab91216afed85d4a725105d66"
SECTIONS = (3, 4, 5, 7, 8, 9, 10)
ATTRIBUTION = (
    "Regione Lombardia DBGT, CC BY 4.0, adapted road, building, wall and vegetation data.\n"
    "Comune di Bergamo municipal LiDAR DTM, CC BY 4.0, adapted terrain elevations.\n"
    "© OpenStreetMap contributors, ODbL 1.0, adapted mapped barrier lines and surface classifications.\n"
    "https://www.openstreetmap.org/copyright\n"
    "AGEA 2024 orthophotography and linked heritage references were used for visual comparison.\n"
)


def street_controls(line, road, dtm, survey):
    stations = np.linspace(0, line.length, 1 + int(np.ceil(line.length / .85)))
    middle, across = frame(line, stations)
    offsets = np.array([-1.5, -.8, 0., .8, 1.5])
    cross = middle[:, None, :] + across[:, None, :] * offsets[None, :, None]
    heights = dtm(cross.reshape(-1, 2)).reshape(cross.shape[:2])
    # The outer samples must stay on the same road shelf. Median estimated
    # cross-section heights suppress isolated raster breaks beside walls.
    gaps = ~shapely.covers(road, shapely.points(cross.reshape(-1, 2))).reshape(heights.shape)
    heights[gaps] = np.nan
    middle_z = np.nanmedian(heights, axis=1)
    if not np.isfinite(middle_z).all():
        raise ValueError("road alignment has no valid DTM sample across a cross section")
    center_z = gaussian_filter1d(median_filter(middle_z, 5, mode="nearest"), 2., mode="nearest")
    if survey is not None:
        surveyed_s, surveyed_z = survey
        weight = smooth((stations-surveyed_s[0])/13.) * smooth((surveyed_s[-1]-stations)/13.)
        center_z += weight * (np.interp(stations,surveyed_s,surveyed_z)-center_z)
    crossfall = np.zeros(len(stations))
    for near, far in ((1, 3), (0, 4)):
        derivative = (heights[:, far] - heights[:, near]) / (offsets[far] - offsets[near])
        use = np.isfinite(derivative)
        crossfall[use] = np.clip(derivative[use], -.12, .12)
    return stations, center_z, gaussian_filter1d(median_filter(crossfall, 5), 2.4, mode="nearest")


def fit_ground(parts, lines, road, dtm, protected, surveys):
    unique_xy, inverse = np.unique(np.vstack([v[:, [0, 2]] for _, v, _ in parts]), axis=0, return_inverse=True)
    base = np.full(len(unique_xy), np.inf)
    np.minimum.at(base, inverse, np.concatenate([v[:, 1] for _, v, _ in parts]))
    axis = shapely.union_all(list(lines.values()))
    points = shapely.points(unique_xy)
    protected_distance = shapely.distance(points, protected)
    axis_distance = shapely.distance(points, axis)
    active = (axis_distance < 35.) & (protected_distance > 0.)
    xy, pts = unique_xy[active], points[active]
    raw = dtm(xy)
    if not np.isfinite(raw).all():
        raise ValueError("hillside terrain contains LiDAR gaps")
    relative = np.zeros(len(xy))
    weights = np.zeros(len(xy))
    join_weight = shapely.distance(pts, road)
    for section, line in lines.items():
        d = shapely.distance(pts, line)
        close = (d < 8.) & (join_weight < 1.2)
        s = shapely.line_locate_point(line, pts[close])
        middle, cross = frame(line, s)
        offset = np.einsum("ij,ij->i", xy[close]-middle, cross)
        stations, height, camber = street_controls(line, road, dtm, surveys.get(section))
        fitted = np.interp(s, stations, height) + offset*np.interp(s, stations, camber)
        weight = smooth((8.-d[close])/3.) * np.exp(-.4*d[close])
        relative[close] += fitted * weight
        weights[close] += weight
    fitted = np.divide(relative, weights, out=raw.copy(), where=weights > 0.)
    road_blend = smooth((8.-axis_distance[active])/2.4)*smooth((1.2-join_weight)/1.2)
    target = raw + (fitted-raw)*road_blend
    fade = smooth((35.-axis_distance[active])/11.)*smooth(protected_distance[active]/13.)
    delta = np.zeros(len(unique_xy))
    delta[active] = (target - base[active])*fade
    return np.split(delta[inverse], np.cumsum([len(v) for _,v,_ in parts])[:-1])


def load_parts(baseline, manifest):
    parts = []
    for part in manifest["parts"]:
        root = baseline / part["id"]
        for name, key in (("mesh.brmesh", "payload_sha256"), ("street-material-preview.glb", "street_sha256"),
                          ("ground-probes.f32", "probe_sha256")):
            if digest(root / name) != part[key]:
                raise ValueError(f"baseline part mismatch {root / name}")
        parts.append([part, *mesh_arrays(decode((root/"mesh.brmesh").read_bytes()))])
    return parts


def material_labels(before, revised, faces, lines, cobbles, axis, protected):
    labels = faces[:, 4].astype(int)
    points = shapely.points(before[faces[:, :3]].mean(axis=1)[:, [0, 2]])
    s = shapely.line_locate_point(lines[1], points)
    valid = (s >= 22.) & (s < lines[1].length-10.) & shapely.dwithin(points, lines[1], 47.)
    valid &= ~shapely.dwithin(points, lines[0], 12.)
    materials = labels.copy()
    palette = np.array([5, 6, 7, 8, -1])
    materials[valid] = palette[labels[valid]]
    normal = trimesh.triangles.cross(before[faces[:, :3]])
    steep = np.linalg.norm(normal[:, [0, 2]], axis=1) > abs(normal[:, 1])*1.15
    materials[valid & steep & shapely.dwithin(points, lines[1], 15.) & (labels == 0)] = 8

    # Extend the detailed material set outside the protected areas. Keep the
    # engineering boundary in native collision while dropping its visual strip.
    hills = shapely.dwithin(points, axis, 47.) & ~shapely.covers(protected, points)
    materials[hills] = palette[labels[hills]]
    normal = trimesh.triangles.cross(revised[faces[:, :3]])
    bank = np.linalg.norm(normal[:, [0, 2]], axis=1) > abs(normal[:, 1])*1.22
    materials[hills & bank & shapely.dwithin(points, axis, 13.) & (labels == 0)] = 10
    materials[hills & (labels == 1) & shapely.dwithin(points, cobbles, 5.25)] = 9
    return materials


def scenery_parts(path, groups):
    # The inherited backdrop is already tiled. Keep new roadside batches
    # tight enough for frustum culling along separate hillside bends.
    tiles = defaultdict(lambda: defaultdict(list))
    for name, objects in groups.items():
        for mesh in objects:
            x, _, z = mesh.bounds.mean(axis=0)
            tile = tuple(np.floor([x/210., z/210.]).astype(int))
            tiles[tile][name].append(mesh)
    scene = trimesh.Scene()
    for (x, z), batch in sorted(tiles.items()):
        for kind, models in sorted(batch.items()):
            mesh = trimesh.util.concatenate(models)
            mesh.visual = scenery_material(mesh, kind)
            name = f"{kind} {x} {z}"
            scene.add_geometry(mesh, node_name=name, geom_name=name)
    path.write_bytes(trimesh.exchange.gltf.export_glb(scene, include_normals=True))
    if path.stat().st_size > 12*1024*1024:
        raise ValueError("hillside visuals exceed the preview loader limit")
    return {"batches": len(scene.geometry), "triangles": sum(len(mesh.faces) for mesh in scene.geometry.values()),
            "tiles": len(tiles), "bytes": path.stat().st_size}


def reconstruct(args):
    baseline = args.session.resolve()
    manifest_path = baseline / "manifest.json"
    if digest(manifest_path) != BASELINE or digest(baseline / "route.geojson") != ROUTE:
        raise ValueError("expected the Mura Review 08 baseline and pinned route")
    if digest(args.reference) != WEST_REFERENCE:
        raise ValueError("western source reference identity changed")
    m = json.loads(manifest_path.read_bytes())
    if digest(args.dbgt) != m["source_member_sha256"]:
        raise ValueError("DBGT identity changed")
    for file, field in (("mura-facades.brmesh", "mura_facade_sha256"), ("viale-delle-mura.glb", "mura_sha256"),
                        ("funicolare-bassa.glb", "departure_sha256"), ("bergamo-panorama.glb", "panorama_sha256"),
                        ("bergamo-terrain.glb", "panorama_terrain_sha256")):
        if digest(baseline/file) != m[field]:
            raise ValueError(f"baseline {file} identity")
    features = json.loads((baseline / "route.geojson").read_bytes())["features"]
    lines = [local(shape(f["geometry"])) for f in features]
    selected = {i: lines[i] for i in SECTIONS}
    axis = shapely.union_all(list(selected.values()))
    protected = shapely.union_all([FOOTPRINT.buffer(8.), lines[0].buffer(35.), lines[1].buffer(53.),
                                   lines[2].buffer(11.), substring(lines[6], 30., lines[6].length).buffer(5.5)])
    source_area = shapely.box(*source_bounds(axis.buffer(85.).bounds))
    dtm = load_dtm(args.dtm, source_bounds(axis.buffer(245.).bounds))
    ds = ogr.Open(str(args.dbgt))
    road_source, repaired = road_surface(ds, source_area, "AC_VEI")
    road = local(road_source)
    # This surveyed axis is the same narrow street below the funicular. The
    # centre observations distinguish its paved level from the adjacent bank.
    eastern = next(g for fid,g,_ in rows(ds,"EL_STR",source_area.bounds) if fid == 2697)
    points = shapely.get_coordinates(eastern, include_z=True)
    points[:, :2] = (points[:, :2]-ORIGIN[:2]) * [1.,-1.]
    coords = shapely.points(points[:, :2])
    chainage = shapely.line_locate_point(lines[9], coords)
    close = ((shapely.distance(coords, lines[9]) < .16) & np.isfinite(points[:,2]) & (points[:,2] > 350.)
             & (chainage >= 71.) & (chainage <= 128.))
    stations = chainage[close]
    order = np.argsort(stations)
    survey = {9: (stations[order], points[close, 2][order]-ORIGIN[2])}
    if len(stations) < 10 or np.ptp(stations) < 33.:
        raise ValueError("eastern San Vigilio survey does not match the retained road axis")
    parts = load_parts(baseline, m)
    before, _ = floor_view(parts)
    deltas = fit_ground(parts, selected, road.buffer(.018), dtm, protected, survey)
    if not all(np.isfinite(delta).all() for delta in deltas):
        raise ValueError("road height fit contains missing elevations")
    revised, affected = [], []
    for (part, v, f), delta in zip(parts, deltas):
        if np.any(delta):
            if part["id"].startswith("colle-aperto") or np.any(delta[shapely.covers(protected, shapely.points(v[:, [0, 2]]))]):
                raise ValueError("protected road or Colle Aperto vertex changed")
            v = v.copy()
            v[:, 1] = (v[:, 1] + delta).astype("f4")
            affected.append(part["id"])
        revised.append([part, v, f])
    after, road_tris = floor_view(revised)
    profiles = {
        features[i]["properties"]["name"]: {"before": centroid_slopes(lines[i], dtm, before),
                                             "after": centroid_slopes(lines[i], dtm, after)} for i in SECTIONS
    }
    report = {"baseline_manifest_sha256": BASELINE, "route_sha256": ROUTE,
              "terrain_sha256": digest(args.dtm), "western_reference_sha256": WEST_REFERENCE,
              "profiles": profiles, "eastern_approach_axis_fid": 2697, "changed_native_parts": affected, "repaired_source_roads": repaired,
              "vertices_regraded": sum(int(np.count_nonzero(d)) for d in deltas), "production_admitted": False}
    print("LiDAR profiles", {name: round(x["after"]["max_absolute_grade"], 3) for name, x in profiles.items()}, flush=True)
    if args.profile_only:
        args.output.mkdir(parents=True, exist_ok=False)
        write_json(args.output/"hills.json", report)
        return

    from tools.c04.corridor_hills_objects import build_streetscape, west_reference

    references = west_reference(args.reference)
    cobbles = shapely.union_all([g for _, g, tags in references if tags.get("surface") == "unhewn_cobblestone"
                                 and tags.get("name") == "Via San Vigilio"])
    shutil.copytree(baseline, args.output, ignore=lambda root, _: (
        {"manifest.json", *affected} if Path(root) == baseline else set()))
    textured = set(json.loads((baseline/"departure.json").read_bytes())["textured_ground_parts"])
    new_parts = []
    for (part, old, _), (_, v, f) in zip(parts, revised):
        name = part["id"]
        if name in affected:
            labels = material_labels(old, v, f, lines, cobbles, axis, protected)
            part = pack(args.output/name, name, v, f[:, :3], f[:, 4], part["ground_count"], street_labels=labels,
                        texture_detail=name in textured)
            if part["conservative_codec_bad_faces"]:
                raise ValueError(f"native codec margin in {name}")
        new_parts.append(part)
    m["parts"] = new_parts

    groups, colliders = defaultdict(list), []
    report["streetscape"] = build_streetscape(ds, axis, road, dtm, after, road_tris, protected,
                                            references, groups, colliders)
    report["scenery"] = scenery_parts(args.output/"west-hills.glb", groups)
    m["hills_sha256"] = digest(args.output/"west-hills.glb")
    prior_v, prior_f = mesh_arrays(decode((baseline/"mura-facades.brmesh").read_bytes()))
    collision_path = args.output/"west-hills-facades.brmesh"
    report["combined_chassis_triangles"] = collision_mesh(collision_path, [surface(prior_v, prior_f[:, :3]), *colliders])
    m["hills_facade_sha256"] = digest(collision_path)
    for name, section, chainage in (("beltrami", 3, 58.), ("beltrami-fork", 3, 447.),
                                   ("cavagnis-lower", 4, 243.), ("cavagnis-hairpin", 4, 510.),
                                   ("caravaggio", 4, 665.), ("cavagnis-upper", 4, 1000.),
                                   ("san-vigilio-join", 4, 1298.), ("san-vigilio-upper", 5, 196.)):
        xy, n = frame(lines[section], np.array([chainage]))
        ix, iz = np.floor(xy[0]/CELL).astype(int)
        m["review_starts"][name] = {"start_part": f"ground-{ix:+d}-{iz:+d}",
                                    "spawn": np.r_[xy[0], n[0, ::-1]*[1,-1]].tolist()}
    write_json(args.output/"hills.json", report)
    m["hills_receipt_sha256"] = digest(args.output/"hills.json")
    write_json(args.output/"manifest.json", m)
    (args.output/"ATTRIBUTION.txt").write_text(ATTRIBUTION, encoding="utf-8")
    print("Hillside scene", report["scenery"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("session", "dbgt", "dtm", "reference", "output"):
        parser.add_argument("--"+name, required=True, type=Path)
    parser.add_argument("--profile-only", action="store_true")
    ogr.UseExceptions()
    reconstruct(parser.parse_args())


if __name__ == "__main__":
    main()

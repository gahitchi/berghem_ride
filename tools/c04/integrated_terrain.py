# SPDX-License-Identifier: GPL-3.0-only
"""Reconstruct the owner-reviewed C04 ground and its surveyed western apron."""
import argparse
from collections import defaultdict
import csv
import io
import json
from pathlib import Path

import numpy as np
from osgeo import gdal, ogr
from scipy.interpolate import RegularGridInterpolator
from scipy.ndimage import gaussian_filter
import shapely
from shapely.affinity import affine_transform
from shapely.geometry import LineString, box, mapping
from shapely.strtree import STRtree
import trimesh

from geo.world_mesh import Mesh, decode, encode
from tools.c04 import collision_condition as codec, road_grade_reconstruction as grade, street_preview as street
from tools.c04 import ride_session

APRON = "AC_VEI:6127"
NEIGHBOR_APRON = "AC_VEI:714"
WALLS = (34, 38)
SURVEY_GEOMETRY = "a972ef1efb4d44a60f16dc2cfdec7827b2af0fed19c83f18deee2dcd8508ecda"
AERIAL = "5252dffb8e8262d8a0900e9bd776c365543025d346f3407da03dd5d5853b804a"
LEVEL_LAYERS = ("MU_DIV_MU_DIV_SUP", "SCARPT_SCARPT_SUP_L", "EL_DIV")
LIMIT = 4 * 1024 * 1024


def local(geom):
    return affine_transform(geom, [1, 0, 0, -1, -street.ORIGIN[0], street.ORIGIN[1]])


def source_layer(path, name, bounds=None):
    dataset = ogr.Open(str(path))
    layer = dataset.GetLayerByName(name)
    if layer.GetSpatialRef().GetAuthorityCode(None) != "7791":
        raise ValueError(f"{name} must be in EPSG:7791")
    if bounds is not None:
        layer.SetSpatialFilterRect(*bounds)
    rows = []
    for row in layer:
        geom = row.GetGeometryRef().Clone()
        geom.SetMeasured(False)
        rows.append((shapely.from_wkb(bytes(geom.ExportToIsoWkb())), row.items()))
    return rows


def paved_classes(root, faces, parcel=APRON):
    _, paved = street.mesh(root / "c04-paved/mesh.brmesh", street.PAVED, 1795, 2241)
    manifest = json.loads(street.pinned(root / "c04-paved/manifest.json", street.PAVED_META, LIMIT))
    cells = [manifest["cells"][i] for i in paved[:, 4]]
    valid = faces[:, 4] != 0xffffffff
    labels = np.full(len(faces), "unclassified", dtype="<U16")
    labels[valid] = np.array([c["classification"] for c in cells])[faces[valid, 4]]
    apron = np.zeros(len(faces), dtype=bool)
    apron[valid] = np.array([parcel in c["source_ids"] for c in cells])[faces[valid, 4]]
    return labels, apron


def mesh_arrays(mesh):
    return np.asarray(mesh.vertices, dtype=float)[:, :3], np.asarray(mesh.triangles, dtype=np.uint32)


def write_mesh(origin, vertices, faces, version):
    rows = tuple((*map(float, p), i) for i, p in enumerate(vertices))
    return encode(Mesh(origin, rows, tuple(tuple(map(int, f)) for f in faces), version))


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def surface(vertices, faces, labels, apron, neighbor, sample, wall_polys, barriers):
    xy = vertices[:, [0, 2]]
    polys = shapely.polygons(xy[faces[:, :3]])
    road = shapely.union_all(polys[labels == "road"])
    parcel = shapely.union_all(polys[apron])
    fit, rms, controls = next(grade.road_fits(sample, road, xy, (5.,)))
    # West apron controls are on the lower surface in the aerial and checked
    # separately against the two withheld transport spot heights.
    local_fits = []
    for mask, area, margin, count, source_id in ((apron, parcel, 5, 271, APRON),
            (neighbor, shapely.union_all(polys[neighbor]), 2, 249, NEIGHBOR_APRON)):
        interior = controls[shapely.contains(area.buffer(-margin), shapely.points(controls))]
        if len(interior) != count:
            raise ValueError(f"{source_id} apron controls changed")
        observed = sample(interior)
        design = np.column_stack([interior, np.ones(len(interior))])
        plane = np.linalg.lstsq(design, observed, rcond=None)[0]
        z = np.column_stack([xy, np.ones(len(xy))]) @ plane
        local_fits.append((mask, area, z, {"source": source_id, "control_count": count,
                          "plane_east_south_slopes": plane[:2].tolist(),
                          "raster_rmse_m": float(np.sqrt(np.mean((design @ plane - observed)**2)))}))
    points = shapely.points(xy)
    road_distance = shapely.distance(points, road)
    apron_distance = shapely.distance(points, parcel)
    # Share the road field across adjacent pavement. Use local DTM controls
    # for the remaining verge and keep the original terrain near surveyed
    # breaks and away from the street. Filter raster steps only in that verge.
    collar = smooth((10 - road_distance) / 9)
    barrier_distance = shapely.distance(points, barriers)
    barrier_weight = smooth(barrier_distance / 3)
    collar *= np.maximum(barrier_weight, smooth(1 - road_distance))
    dtm = sample(xy)
    axis = np.arange(221)
    verge = RegularGridInterpolator((axis, axis), gaussian_filter(sample(grade.grid(1)).reshape(221, 221), 1.25))
    base = vertices[:, 1] + (verge(xy[:, ::-1]) - vertices[:, 1]) * smooth((18 - road_distance) / 8) * barrier_weight
    y = base + (fit - base) * collar
    # Restore the surveyed embankment's raster-side levels around the apron,
    # including the wall-side ground independently of the lower apron plane.
    wall_distance = shapely.distance(points, shapely.union_all(list(wall_polys.values())))
    west_collar = smooth((8 - apron_distance) / 5)
    wall_weight = west_collar * smooth((5 - wall_distance) / 4)
    y += (dtm - y) * wall_weight
    for _, area, z, _ in local_fits:
        low_weight = smooth((3 - shapely.distance(points, area)) / 3)
        y += (z - y) * low_weight
    # Hard-bind every driving face outside the terrace to the interior road
    # fit, irrespective of how close other survey features approach it.
    road_vertices = np.unique(faces[(labels == "road") & ~(apron | neighbor), :3])
    y[road_vertices] = fit[road_vertices]
    for mask, _, z, _ in local_fits:
        ids = np.unique(faces[mask, :3])
        y[ids] = z[ids]
    return y, road, {"interior_road_raster_rmse_m": rms, "western_aprons": [row[-1] for row in local_fits]}


def edges_for(faces):
    uses = defaultdict(list)
    for i, (a, b, c) in enumerate(faces[:, :3].tolist()):
        for edge in ((a, b), (b, c), (c, a)):
            uses[tuple(sorted(edge))].append((i, edge))
    return uses


def survey_rings(geom):
    return [LineString([p[:3] for p in ring.coords]) for poly in shapely.get_parts(geom) for ring in [poly.exterior, *poly.interiors]]


def retaining_faces(vertices, faces, labels, apron, walls, rings, sample):
    uses = edges_for(faces)
    xy = vertices[:, [0, 2]]
    boundary = [(key, next(edge for face, edge in refs if apron[face]), next(face for face, _ in refs if not apron[face]))
                for key, refs in uses.items() if len(refs) == 2 and apron[refs[0][0]] != apron[refs[1][0]]]
    seam = {}
    for key, ordered, high_face in boundary:
        line = LineString(xy[list(key)])
        # Full edge, including the midpoint, must coincide within source
        # precision after the millimetre-scale Jolt conditioning.
        matching = [fid for fid, wall in walls.items() if wall.boundary.buffer(.004).covers(line)]
        if matching:
            seam[key] = (ordered, high_face, matching[0])
    neighbors = defaultdict(list)
    for key in seam:
        a, b = key
        neighbors[a].append(b)
        neighbors[b].append(a)
    if not seam or max(map(len, neighbors.values())) != 2:
        raise ValueError("wall boundary must form open chains")
    # Keep only contiguous surveyed wall runs. An isolated match may be a
    # crossing or a tiny piece of a polygon ring.
    chains = []
    remaining = set(seam)
    while remaining:
        group = set()
        queue = list(min(remaining))
        while queue:
            node = queue.pop()
            for other in neighbors[node]:
                key = tuple(sorted((node, other)))
                if key not in group:
                    group.add(key)
                    queue.append(other)
        remaining -= group
        length = sum(np.linalg.norm(xy[a] - xy[b]) for a, b in group)
        if length >= 2:
            chains.append(group)
    kept = set().union(*chains)
    retained = {}
    extra = []
    output = faces.copy()
    for chain in chains:
        nodes = sorted(set().union(*map(set, chain)))
        endpoints = [i for i in nodes if sum(tuple(sorted((i, j))) in chain for j in neighbors[i]) == 1]
        if len(endpoints) != 2:
            raise ValueError("wall chain requires two endpoints")
        for i in nodes:
            incident = [e for e in chain if i in e]
            point = shapely.Point(xy[i])
            candidates = [r for e in incident for r in rings[seam[e][2]]]
            ring = min(candidates, key=lambda g: g.distance(point))
            upper = ring.interpolate(ring.project(point)).z - street.ORIGIN[2]
            # Wall continues beyond the evidenced common boundary in places.
            # Terminate only this reconstructed span with a closed end.
            weight = float(smooth(min(np.linalg.norm(xy[i] - xy[j]) for j in endpoints) / 1.5))
            if weight == 0:
                continue
            if not np.isfinite(upper) or upper - vertices[i, 1] <= .15:
                raise ValueError("survey ring does not support a raised wall side")
            new_id = len(vertices) + len(extra)
            extra.append([vertices[i, 0], vertices[i, 1] + weight * (upper - vertices[i, 1]), vertices[i, 2]])
            retained[i] = new_id
            pending = [seam[e][1] for e in incident]
            visited = set()
            while pending:
                face = pending.pop()
                if face in visited:
                    continue
                if apron[face]:
                    raise ValueError("raised wall fan crossed onto apron")
                visited.add(face)
                output[face, :3][faces[face, :3] == i] = new_id
                for j in faces[face, :3]:
                    edge = tuple(sorted((i, int(j))))
                    if j != i and edge not in kept:
                        pending.extend(k for k, _ in uses[edge])
    wall_faces = []
    wall_rows = []
    for key in sorted(kept):
        (a, b), _, fid = seam[key]
        ah, bh = retained.get(a, a), retained.get(b, b)
        for t in ((b, a, ah), (b, ah, bh)):
            if len(set(t)) == 3:
                wall_faces.append((*t, 0, 0xffffffff))
        wall_rows.append({"survey_fid": fid, "edge": [a, b], "upper_edge": [ah, bh],
                          "length_m": float(np.linalg.norm(xy[a] - xy[b]))})
    if not wall_faces:
        raise ValueError("no wall geometry")
    result = np.vstack([vertices, extra])
    # Continue the high side independently across the wall footprint. Its
    # inside metre follows the survey ring profile, then rejoins the DTM.
    # This avoids sending tiny high-side faces back down to the apron level.
    protected = set(np.unique(faces[(labels == "road") | apron, :3])) | set(neighbors)
    available = np.array([i for i in range(len(vertices)) if i not in protected])
    wall_edges = [row["upper_edge"] for row in wall_rows]
    profile = shapely.linestrings(result[wall_edges][:, :, [0, 2]])
    points = shapely.points(xy[available])
    i, j = STRtree(profile).query_nearest(points, max_distance=4, all_matches=False)
    adjusted = available[i]
    start, end = result[wall_edges][j].transpose(1, 0, 2)
    vector = (end - start)[:, [0, 2]]
    t = np.clip(np.sum((xy[adjusted] - start[:, [0, 2]]) * vector, axis=1)
                / np.sum(vector**2, axis=1), 0, 1)
    upper = start[:, 1] + t * (end[:, 1] - start[:, 1])
    distance = shapely.distance(points[i], profile[j])
    dtm = sample(xy[adjusted])
    target = dtm + (upper - dtm) * smooth((3 - distance) / 2.5)
    weight = smooth(4 - distance)
    result[adjusted, 1] += weight * (target - result[adjusted, 1])
    return result, np.vstack([output, np.asarray(wall_faces, dtype=np.uint32)]), wall_rows


def qualify_mesh(vertices, faces, ground_count):
    # Projected support uses a welded XY copy. The physical mesh retains
    # the distinct vertices and vertical wall faces at the shared boundary.
    _, ids, inv = np.unique(vertices[:, [0, 2]], axis=0, return_index=True, return_inverse=True)
    ground = faces[:ground_count].copy()
    ground[:, :3] = inv[ground[:, :3]]
    _, coverage = codec.coverage(vertices[ids], ground)
    for values in (vertices, codec.quantized(vertices)):
        normals = codec.crosses(values[faces[:, :3]])
        if np.any(normals[:ground_count, 1] <= 0) or np.any(normals[ground_count:, 1] != 0):
            raise ValueError("invalid floor or wall orientation")
        if np.min(np.linalg.norm(normals, axis=1)) <= codec.MIN_CROSS:
            raise ValueError("floor or wall lacks Jolt codec margin")
    for (a, b), refs in edges_for(faces).items():
        if len(refs) == 2 and refs[0][1] == refs[1][1]:
            raise ValueError("inconsistent wall winding")
        if len(refs) == 1 and not box(0, 0, 220, 220).boundary.covers(LineString(vertices[[a, b]][:, [0, 2]])):
            raise ValueError("open physical interior edge")
        if len(refs) > 2:
            raise ValueError("non-manifold physical edge")
    return coverage


def load_scene(path, digest):
    raw = ride_session.read(path, digest)
    return trimesh.load(io.BytesIO(raw), file_type="glb", force="scene", process=False)


def visual(folder, vertices, faces, labels, tree_height):
    scene = load_scene(folder / "street-material-preview.glb", ride_session.STREET)
    for name in tuple(scene.geometry):
        if name.startswith("Ground_"):
            scene.delete_geometry(name)
    for label in sorted(set(labels)):
        name = "Ground_" + label
        ids, inv = np.unique(faces[labels == label, :3], return_inverse=True)
        street.attach(scene, name, vertices[ids], inv.reshape(-1, 3), label)
    for name in ("tree_trunk", "tree_crown"):
        trees = scene.geometry[name]
        # The existing GLB concatenates equal-sized, source-ordered proxies.
        template = trimesh.creation.cylinder(radius=.15, height=3, sections=8) if name == "tree_trunk" else trimesh.creation.icosphere(subdivisions=1)
        size = len(template.vertices)
        xyz = np.asarray(trees.vertices).copy().reshape(-1, size, 3)
        center = (xyz.min(1) + xyz.max(1)) / 2
        y = tree_height(center[:, [0, 2]])
        xyz[:, :, 1] += (y - center[:, 1] + (1.5 if name == "tree_trunk" else 4.))[:, None]
        trees.vertices = xyz.reshape(-1, 3)
    blob = trimesh.exchange.gltf.export_glb(scene, include_normals=True)
    reopened = trimesh.load(io.BytesIO(blob), file_type="glb", force="scene", process=False)
    for label in sorted(set(labels)):
        m = reopened.geometry["Ground_" + label]
        expected = vertices[faces[labels == label, :3]]
        if not np.array_equal(m.vertices[m.faces], expected):
            raise ValueError(f"{label} visual and collision geometry diverged")
    return blob


def ground_sampler(vertices, ground):
    triangles = vertices[ground[:, :3]]
    tree = STRtree(shapely.polygons(triangles[:, :, [0, 2]]))
    # These callers sample roads and existing trees, away from intentional
    # discontinuities. The sampler rejects two different heights at one XY.
    def at(coords):
        i, j = tree.query(shapely.points(coords), predicate="covered_by")
        heights = codec.height(triangles[j], coords[i])
        lo = np.full(len(coords), np.inf)
        hi = np.full(len(coords), -np.inf)
        np.minimum.at(lo, i, heights)
        np.maximum.at(hi, i, heights)
        if not np.isfinite(lo).all() or np.max(hi - lo) > .001:
            raise ValueError("missing or ambiguous ground sample")
        return lo
    return at


def geographic(args, vertices, faces, labels, old_at, revised, new_faces, new_labels, new_at,
               road, survey, survey_report, fit, original_by_face):
    osm = args.reference / "osm-reference.gpkg"
    street.pinned(osm, street.OSM, LIMIT)
    street.pinned(args.aerial, AERIAL, 4 * LIMIT)
    ortho = gdal.Open(str(args.aerial))
    if (ortho.GetSpatialRef().GetAuthorityCode(None) != "7791"
            or (ortho.RasterXSize, ortho.RasterYSize) != (600, 540)
            or ortho.GetGeoTransform()[1:3] != (.5, 0.)):
        raise ValueError("unexpected AGEA reference")
    old_xy, new_xy = vertices[:, [0, 2]], revised[:, [0, 2]]
    old_polys = shapely.polygons(old_xy[faces[:, :3]])
    new_polys = shapely.polygons(new_xy[new_faces[:, :3]])
    footprint, classes = {}, {}
    for label in sorted(set(labels)):
        before, after = labels == label, new_labels == label
        prior = shapely.union_all(old_polys[before])
        current = shapely.union_all(new_polys[after])
        footprint[label] = prior.symmetric_difference(current).area
        classes[label] = {
            "before": grade.grades(old_xy, faces[before, :3], shapely.area(old_polys[before]), vertices[:, 1])[0],
            "after": grade.grades(new_xy, new_faces[after, :3], shapely.area(new_polys[after]), revised[:, 1])[0],
        }
    if max(footprint.values()) > .005 or classes["road"]["after"]["area_above_50pct_m2"] != 0:
        raise ValueError("paved footprint or road grade regression")
    spots = [r for r in survey_report["source_features"]["PT_QUO"] if r["attributes"]["PT_QUO_SED"] == "0101"]
    coords = np.array([[r["xyz"][0] - street.ORIGIN[0], street.ORIGIN[1] - r["xyz"][1]] for r in spots])
    measured = np.array([r["xyz"][2] - street.ORIGIN[2] for r in spots])
    before_y, after_y = old_at(coords), new_at(coords)
    point_result = {"before": grade.errors(before_y, measured), "after": grade.errors(after_y, measured)}
    if len(spots) != 26 or point_result["after"]["rmse_m"] >= .1:
        raise ValueError(f"reserved road spot grade gate: {point_result}")
    with (args.output / "spot-residuals.csv").open("x", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["source_fid", "east_m", "north_m", "survey_z_m", "before_z_m", "after_z_m"])
        for r, b, a in zip(spots, before_y, after_y):
            writer.writerow([r["fid"], *r["xyz"], b + street.ORIGIN[2], a + street.ORIGIN[2]])
    profiles = defaultdict(lambda: {"length_m": 0., "cross_samples": 0, "max_long_grade_before": 0.,
                                    "max_long_grade_after": 0., "max_cross_grade_before": 0., "max_cross_grade_after": 0.})
    samples = []
    gate_path = None
    interior = road.buffer(-.1)
    for geom, p in source_layer(osm, "osm_roads", street.CORE.bounds):
        tags = json.loads(p["tags_json"])
        name = tags.get("name")
        if p["osm_id"] == 32708444:
            gate_path = local(geom)
        if name not in grade.ROADS or tags.get("highway") not in ("tertiary", "unclassified", "residential"):
            continue
        for line in shapely.get_parts(local(geom).intersection(interior)):
            if line.geom_type != "LineString" or line.length < 3:
                continue
            station = np.linspace(0, line.length, int(np.ceil(line.length)) + 1)
            points = shapely.get_coordinates(shapely.line_interpolate_point(line, station))
            tangent = np.gradient(points, axis=0)
            normal = tangent[:, [1, 0]] * [-1, 1] / np.linalg.norm(tangent, axis=1)[:, None]
            left, right = points + normal, points - normal
            cross = shapely.covers(interior, shapely.linestrings(np.stack([left, right], axis=1)))
            record = profiles[name]
            record["length_m"] += line.length
            record["cross_samples"] += int(np.sum(cross))
            for key, at in (("before", old_at), ("after", new_at)):
                y = at(points)
                cross_y = np.full(len(points), np.nan)
                if cross.any():
                    cross_y[cross] = (at(right[cross]) - at(left[cross])) / 2
                    record["max_cross_grade_" + key] = max(record["max_cross_grade_" + key],
                                                           float(np.max(np.abs(cross_y[cross]))))
                record["max_long_grade_" + key] = max(record["max_long_grade_" + key],
                                                      float(np.max(np.abs(np.diff(y) / np.diff(station)))))
                samples.extend(zip([name] * len(station), [p["osm_id"]] * len(station), [key] * len(station),
                                   station, points[:, 0] + street.ORIGIN[0], street.ORIGIN[1] - points[:, 1],
                                   y + street.ORIGIN[2], cross_y))
    with (args.output / "profiles.csv").open("x", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["road", "osm_way", "scene", "segment_station_m", "east_m", "north_m", "z_m", "cross_grade_over_2m"])
        writer.writerows(samples)
    gate = load_scene(args.baseline / "landmarks-provisional.glb", ride_session.LANDMARKS)
    shell = np.concatenate([m.triangles for name, m in gate.geometry.items() if name.startswith("Gate_")])
    # Check clearance against the reopened visual gate, on the mapped main
    # passage. The landmark dimensions themselves remain provisional.
    station = shapely.get_coordinates(shapely.line_interpolate_point(gate_path, np.linspace(.02, .98, 49), normalized=True))
    shell_normal = codec.crosses(shell)
    nonvertical = np.abs(shell_normal[:, 1]) > 1e-10
    shell = shell[nonvertical]
    i, j = STRtree(shapely.polygons(shell[:, :, [0, 2]])).query(shapely.points(station), predicate="covered_by")
    clearance = codec.height(shell[j], station[i]) - new_at(station)[i]
    above = clearance >= 0
    headroom = np.full(len(station), np.inf)
    np.minimum.at(headroom, i[above], clearance[above])
    if not np.isfinite(headroom).all() or headroom.min() < 3.1:
        raise ValueError("provisional gate clearance regressed")
    normals = codec.crosses(revised[new_faces[:, :3]])
    grades = np.linalg.norm(normals[:, [0, 2]], axis=1) / normals[:, 1]
    old_normals = codec.crosses(vertices[faces[:, :3]])
    old_grades = np.linalg.norm(old_normals[:, [0, 2]], axis=1) / old_normals[:, 1]
    evidence = [(layer, p["source_fid"], shapely.force_2d(local(g))) for layer, rows in survey.items() for g, p in rows]
    features = []
    flagged = ((grades > .2) & (new_labels == "road")) | ((grades > .5) & (new_labels == "pedestrian"))
    for i in np.flatnonzero(flagged):
        poly = new_polys[i]
        nearest = min(evidence, key=lambda row: poly.distance(row[2]))
        distance = poly.distance(nearest[2])
        geom = affine_transform(poly, [1, 0, 0, -1, street.ORIGIN[0], street.ORIGIN[1]])
        features.append({"type": "Feature", "geometry": mapping(geom),
                         "properties": {"triangle": int(i), "original_triangle": original_by_face[i],
                                        "class": str(new_labels[i]), "grade": float(grades[i]), "area_m2": poly.area,
                                        "before_grade": float(old_grades[original_by_face[i]]),
                                        "nearest_evidence_layer": nearest[0], "nearest_evidence_fid": nearest[1],
                                        "evidence_distance_m": distance, "level_status": "unresolved"}})
    write_json(args.output / "steep-pavement.geojson", {"type": "FeatureCollection", "features": features,
               "crs": {"type": "name", "properties": {"name": "EPSG:7791"}}})
    write_json(args.output / "geography.json", {
        "paved_grade_gate_passed": True, "area_by_class": classes, "footprint_symmetric_difference_m2": footprint,
        "reserved_road_spots": point_result, "named_profiles": dict(profiles), "fit": fit,
        "provisional_gate_centerline_clearance_m": {"minimum": float(headroom.min()), "samples": len(headroom)},
        "aerial_sha256": AERIAL, "aerial_usage": "AGEA 2024 CC BY 4.0, local registration review",
        "survey_report_sha256": grade.SURVEY, "survey_geometry_sha256": SURVEY_GEOMETRY,
        "dtm_window_sha256": grade.DTM, "named_road_reference_sha256": street.OSM,
        "vertical_datum_verified": False, "geographic_accuracy_verified": False,
        "steep_pavement_face_count": len(features),
    })


def build(args):
    gdal.UseExceptions()
    ogr.UseExceptions()
    root = args.source
    q = decode(street.pinned(root / "c04-transition-probe/screen-5/mesh.brmesh", street.GROUND, LIMIT))
    vertices, faces = mesh_arrays(q)
    labels, apron = paved_classes(root, faces)
    _, neighbor = paved_classes(root, faces, NEIGHBOR_APRON)
    sample = grade.terrain(street.pinned(root / "c04-terrain-controls/dtm-window.npz", grade.DTM, LIMIT))
    survey_raw = street.pinned(args.survey / "survey-evidence.json", grade.SURVEY, LIMIT)
    survey_path = args.survey / "survey-evidence.gpkg"
    street.pinned(survey_path, SURVEY_GEOMETRY, LIMIT)
    survey = {layer: source_layer(survey_path, layer) for layer in LEVEL_LAYERS}
    raw_walls = {p["source_fid"]: local(g) for g, p in survey[LEVEL_LAYERS[0]] if p["source_fid"] in WALLS}
    walls = {fid: shapely.force_2d(g) for fid, g in raw_walls.items()}
    rings = {fid: survey_rings(g) for fid, g in raw_walls.items()}
    barriers = shapely.union_all([shapely.force_2d(local(g)) for layer in LEVEL_LAYERS[:2] for g, _ in survey[layer]])
    y, road, fit = surface(vertices, faces, labels, apron, neighbor, sample, walls, barriers)
    revised = vertices.copy()
    revised[:, 1] = y
    prepared, _, condition = codec.condition(write_mesh(q.origin, revised, faces, 2), revised=True)
    prepared_vertices, prepared_faces = mesh_arrays(decode(prepared))
    ground_labels, prepared_apron = paved_classes(root, prepared_faces)
    new_vertices, new_faces, wall_rows = retaining_faces(prepared_vertices, prepared_faces, ground_labels,
                                                        prepared_apron, walls, rings, sample)
    nc = len(prepared_faces)
    payload = write_mesh(q.origin, new_vertices, new_faces, 2)
    new_vertices, new_faces = mesh_arrays(decode(payload))
    coverage = qualify_mesh(new_vertices, new_faces, nc)
    old_sampler = ground_sampler(vertices, faces)
    new_sampler = ground_sampler(new_vertices, new_faces[:nc])
    # Original centroids sample the reconstructed field. The native
    # centroids come directly from the final payload, excluding vertical faces.
    old_xy = vertices[faces[:, :3]][:, :, [0, 2]].mean(1).astype("<f4")
    original_centroids = vertices[faces[:, :3]].mean(1)
    original_centroids[:, [0, 2]] = old_xy
    original_centroids[:, 1] = new_sampler(old_xy)
    native_centroids = new_vertices[new_faces[:nc, :3]].mean(1)
    probes = np.concatenate([original_centroids, native_centroids]).astype("<f4")
    probe_report = codec.probe_check(codec.quantized(new_vertices), new_faces[:nc], probes)
    wall_faces = new_vertices[new_faces[nc:, :3]]
    wall_normals = codec.crosses(wall_faces)
    wall_normals /= np.linalg.norm(wall_normals, axis=1)[:, None]
    wall_probes = np.column_stack([wall_faces.mean(1) + .05 * wall_normals, -.10 * wall_normals]).astype("<f4")
    visual_labels = np.append(ground_labels, np.repeat("wall_evidence", len(new_faces) - nc))
    street_blob = visual(args.baseline, new_vertices, new_faces, visual_labels, new_sampler)
    landmarks = ride_session.read(args.baseline / "landmarks-provisional.glb", ride_session.LANDMARKS)
    args.output.mkdir(parents=True, exist_ok=False)
    for name, blob in (("mesh.brmesh", payload), ("ground-probes.f32", probes.tobytes()), ("wall-probes.f32", wall_probes.tobytes()),
                       ("street-material-preview.glb", street_blob), ("landmarks-provisional.glb", landmarks)):
        (args.output / name).write_bytes(blob)
    manifest = {
        "kind": ride_session.RECONSTRUCTED_KIND, "source_ground_sha256": street.GROUND,
        "payload_sha256": street.sha(payload), "payload_bytes": len(payload),
        "origin_east_north_height": list(q.origin), "spawn": ride_session.SPAWN,
        "vertex_count": len(new_vertices), "triangle_count": len(new_faces),
        "probe_count": len(probes), "original_probe_count": len(original_centroids), "native_probe_count": nc,
        "wall_triangle_count": len(new_faces) - nc, "probe_sha256": street.sha(probes.tobytes()),
        "wall_probe_sha256": street.sha(wall_probes.tobytes()),
        "street_sha256": street.sha(street_blob), "landmarks_sha256": ride_session.LANDMARKS,
        "strict_native_triangle_retention": True, "structure_collision_enabled": False,
        "geographic_accuracy_verified": False, "vertical_datum_verified": False, "production_admitted": False,
    }
    receipt = {"fit": fit, "wall_sections": wall_rows, "coverage": coverage, "pre_wall_codec_conditioning": condition,
               "simulated_probes": probe_report, "visual_ground_exact_native_faces": True}
    write_json(args.output / "manifest.json", manifest)
    write_json(args.output / "geometry.json", receipt)
    geographic(args, vertices, faces, labels, old_sampler, new_vertices, new_faces[:nc], ground_labels, new_sampler,
               road, survey, json.loads(survey_raw), fit, condition["native_triangle_to_original_triangle"])


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "survey", "baseline", "output", "reference", "aerial"):
        parser.add_argument("--" + name, type=Path, required=True)
    build(parser.parse_args())


if __name__ == "__main__":
    main()

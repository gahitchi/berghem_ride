# SPDX-License-Identifier: GPL-3.0-only
"""Build a reference-bound roadside presentation over Castle Review 04."""

import argparse
from collections import defaultdict
from pathlib import Path
import json
import shutil
import tempfile

import numpy as np
from osgeo import ogr, osr
from PIL import Image, ImageDraw
import shapely
from shapely.geometry import LineString, Polygon, shape
import trimesh

from geo.archive import digest
from geo.world_mesh import decode
from tools.c04.corridor_castle import (OVERLOOK, bars, castle_masonry, polygon_surface,
                                      reference, steps)
from tools.c04.corridor_ground import local
from tools.c04.corridor_hills import WEST_REFERENCE, load_parts
from tools.c04.corridor_hills_objects import short_segments
from tools.c04.corridor_mura import floor_view, frame
from tools.c04.corridor_mura_objects import levels
from tools.c04.corridor_mura_panorama import source_bounds
from tools.c04.corridor_sources import ORIGIN, load_dtm, rows, write_json
from tools.c04.integrated_terrain import mesh_arrays
from tools.c04.roadside_geometry import coping, face_keys, railing, stair_sides
from tools.c04.roadside_materials import SURFACES, material_maps, texture

BASELINE = "7d31ccc7d182ca1a8cd733a33243a8b8dca508083935127e194f7caa53cc051d"
DTM = "77c910b8f3596eeb6dfc0a923eff0e2d4b14274ed6a3f3b1b111de799a373e6b"
AERIAL = "645cb6b2afa336b16be59a72ecf2afc70d3eb937ebc4fb2dd18ac0723bd3a018"
GLB_LIMIT = 12 * 1024 * 1024


def pinned(path, expected):
    if digest(path) != expected:
        raise ValueError(f"source digest mismatch: {path}")


def subset(mesh, use):
    return mesh.submesh([np.flatnonzero(use)], append=True, repair=False)


def feature(ds, layer, ids, area):
    matches = {fid: g for fid, g, _ in rows(ds, layer, area.bounds) if fid in ids}
    if set(matches) != ids:
        raise ValueError(f"missing surveyed {layer} features {ids - set(matches)}")
    return [matches[fid] for fid in sorted(ids)]


def glb(path, scene):
    path.write_bytes(trimesh.exchange.gltf.export_glb(scene, include_normals=True))
    if path.stat().st_size > GLB_LIMIT:
        raise ValueError(f"GLB exceeds C04 loader budget: {path}")
    loaded = trimesh.load_scene(path, process=False)
    if sum(len(g.faces) for g in loaded.geometry.values()) != sum(len(g.faces) for g in scene.geometry.values()):
        raise ValueError(f"GLB face count changed: {path}")
    return {"bytes": path.stat().st_size, "sha256": digest(path),
            "batches": len(loaded.geometry), "triangles": sum(len(g.faces) for g in loaded.geometry.values())}


def add(scene, mesh, name):
    scene.add_geometry(mesh, node_name=name, geom_name=name)


def verified_scene(path, sha):
    pinned(path, sha)
    scene = trimesh.load_scene(path, process=False)
    if any(not np.array_equal(scene.graph[node][0], np.eye(4)) for node in scene.graph.nodes_geometry):
        raise ValueError(f"unexpected transform in {path}")
    return scene


def ground_visuals(out, base, manifest, line, road, walk, parking):
    report = {}
    local_area = line.buffer(7.5)
    street_names = {"road", "mura_road", "hill_cobbles"}
    walk_names = {"pedestrian", "mura_paving"}
    for part in manifest["parts"]:
        relative = Path(part["id"]) / "street-material-preview.glb"
        source = verified_scene(base / relative, part["street_sha256"])
        bounds = source.bounds[:, [0, 2]]
        if not local_area.intersects(shapely.box(*bounds.ravel())):
            continue
        target = trimesh.Scene()
        before_triangles = sum(len(mesh.faces) for mesh in source.geometry.values())
        counts = defaultdict(int)
        areas = defaultdict(float)
        for tag, mesh in source.geometry.items():
            centers = shapely.points(mesh.triangles_center[:, [0, 2]])
            active = shapely.covers(local_area, centers)
            style = mesh.visual.material.name
            selection = {}
            if style in street_names | walk_names:
                selection["cobbles"] = active & shapely.covers(road, centers)
                selection["slab"] = active & shapely.covers(walk, centers) & ~selection["cobbles"]
            if style in {"hill_cut", "unclassified"}:
                # The near cut is shown as exposed earth at the known slope.
                # Preserve distant land classes and existing planted terrain.
                selection["soil"] = active & (mesh.face_normals[:, 1] > .12) & (mesh.face_normals[:, 1] < .84)
            if style in street_names | walk_names:
                selection["cobbles"] |= shapely.covers(parking, centers) & ~selection["slab"]
            changed = np.zeros(len(mesh.faces), dtype=bool)
            for name, mask in selection.items():
                if mask.any():
                    changed |= mask
                    counts[name] += int(mask.sum())
                    areas[name] += float(mesh.area_faces[mask].sum())
                    add(target, texture(subset(mesh, mask), name, wall=(name == "soil")), f"{tag} {name}")
            if (~changed).any():
                add(target, subset(mesh, ~changed) if changed.any() else mesh, tag)
        if counts:
            data = glb(out / relative, target)
            if data["triangles"] != before_triangles:
                raise ValueError("the ground presentation changed topology")
            part["street_sha256"] = data["sha256"]
            report[part["id"]] = {**data, "retextured_faces": dict(counts), "area_m2": dict(areas)}
    if not report:
        raise ValueError("no local ground materials selected")
    return report


def remove_faces(mesh, keys):
    triangles = face_keys(mesh.triangles)
    mask = np.array([key in keys for key in triangles])
    removed = {key for key, remove in zip(triangles, mask) if remove}
    return (subset(mesh, ~mask) if (~mask).any() else None), removed


def scenery(out, base, m, ds, line, dtm, ground, road, ref):
    nodes, ways = ref
    support = lambda xy: levels(ground, dtm, xy)
    groups = defaultdict(list)
    old = defaultdict(list)
    ignored_colliders = []
    rail = [(xy, support(xy)) for xy in short_segments(ways[682258072], 2.35)]
    for xy, floor in rail:
        bars(xy, floor, floor + 1.05, old, ignored_colliders)
    path = ways[613811992]
    gate_xy, normal = frame(path, np.array([path.project(nodes[6389140250])]))
    wings = gate_xy[0] + normal[0] * np.array([[-.95], [.95]])
    gate_floor = support(wings)
    bars(wings, gate_floor, gate_floor + 1.05, old, ignored_colliders)
    new_rail, footings = railing(rail, support)
    new_gate, gate_foot = railing([(wings, gate_floor)], support, gate=True)
    groups["iron"] += new_rail + new_gate

    stairs = ways[51044531]
    step_count = 52
    step_width = 1.85
    steps(stairs, step_count, step_width, ground, dtm, old, ignored_colliders)
    s = np.linspace(0., stairs.length, step_count + 1)
    xy, n = frame(stairs, s)
    level = support(xy)
    if level[-1] < level[0]:
        xy, n, level = xy[::-1], -n[::-1], level[::-1]
    level = np.linspace(level[0] + .10, level[-1] + .10, len(level))
    groups["cobbles"].extend(old["gate_stone"][:step_count])
    groups["kerbstone"].extend(old["gate_stone"][step_count:])
    groups["masonry"].extend(stair_sides(xy, n, level, step_width, support))
    old["gate_stone"].append(polygon_surface(Polygon(ways[806867082]), ground, dtm))
    old["gate_stone"].append(polygon_surface(path.buffer(.75, cap_style="flat", join_style="bevel"), ground, dtm))
    groups["cobbles"].append(old["gate_stone"][-2])
    groups["setts"].append(old["gate_stone"][-1])

    area = shapely.box(*source_bounds(line.buffer(120).bounds))
    prior_path = base / "west-hills-facades.brmesh"
    pinned(prior_path, m["hills_facade_sha256"])
    prior_v, prior_f = mesh_arrays(decode(prior_path.read_bytes()))
    inherited = shapely.union_all(shapely.linestrings(prior_v[prior_f[:, :3]][:, :2, :][:, :, [0, 2]]))
    masonry = defaultdict(list)
    castle_masonry(ds, area, dtm, ground, masonry, ignored_colliders, inherited)
    old["stone_trim"].extend(masonry["stone_trim"])
    ring_m = 0.
    for source in feature(ds, "MU_DIV_MU_DIV_SUP", {10}, area):
        for poly in shapely.get_parts(source):
            for ring in shapely.get_rings(poly):
                data = shapely.get_coordinates(ring, include_z=True)[:-1]
                pos = (data[:, :2] - ORIGIN[:2]) * [1, -1]
                unique = np.r_[True, np.linalg.norm(np.diff(pos, axis=0), axis=1) > .015]
                pos = pos[unique]
                crest = data[unique, 2] - ORIGIN[2]
                if np.linalg.norm(pos[-1] - pos[0]) < .015:
                    pos, crest = pos[:-1], crest[:-1]
                groups["kerbstone"].append(coping(pos, crest + .028))
                ring_m += LineString(np.vstack([pos, pos[:1]])).length

    old_keys = {name: set(key for mesh in meshes for key in face_keys(mesh.triangles)) for name, meshes in old.items()}
    captured = defaultdict(set)
    target = trimesh.Scene()
    source_path = base / "san-vigilio-castle.glb"
    original = verified_scene(source_path, m["castle_sha256"])
    castle_area = nodes[OVERLOOK].buffer(120).union(line.buffer(16))
    rail_trace = local(shapely.force_2d(feature(ds, "EL_DIV", {12173}, area)[0]))
    for tag, mesh in original.geometry.items():
        name = mesh.visual.material.name
        if name in old_keys:
            mesh, removed = remove_faces(mesh, old_keys[name])
            captured[name].update(removed)
        if mesh is None:
            continue
        if name == "lamp":
            mask = shapely.dwithin(shapely.points(mesh.triangles_center[:, [0, 2]]), rail_trace, .40)
            if mask.any():
                add(target, texture(subset(mesh, mask), "iron"), f"{tag} iron")
                mesh = subset(mesh, ~mask) if (~mask).any() else None
        if name == "bastion_masonry":
            mask = shapely.covers(castle_area, shapely.points(mesh.triangles_center[:, [0, 2]]))
            if mask.any():
                add(target, texture(subset(mesh, mask), "masonry", wall=True), f"{tag} masonry")
                mesh = subset(mesh, ~mask) if (~mask).any() else None
        if mesh is not None:
            add(target, mesh, tag)
    for name in old_keys:
        if captured[name] != old_keys[name]:
            raise ValueError(f"{name}: {len(old_keys[name] - captured[name])} baseline faces could not be located")
    for name, batch in sorted(groups.items()):
        add(target, texture(trimesh.util.concatenate(batch), name, wall=name != "setts"), f"roadside {name}")
    result = glb(out / source_path.name, target)
    m["castle_sha256"] = result["sha256"]
    rail_clearance = LineString(ways[682258072]).distance(road)
    # The rail sits at the outer parking boundary. Measure separation from
    # the actual through line even where public paved polygons touch it.
    axis_clearance = ways[682258072].distance(line) - .04
    if axis_clearance < 2 or not np.isfinite(footings + gate_foot).all():
        raise ValueError("rail support or through-line clearance")
    return {**result, "replaced_faces": {name: len(keys) for name, keys in captured.items()},
            "original_batches": len(original.geometry),
            "original_triangles": sum(len(g.faces) for g in original.geometry.values()),
            "coping_m": ring_m, "fence_m": ways[682258072].length, "gate_width_m": 1.9,
            "rail_min_route_clearance_m": axis_clearance, "rail_to_paved_polygon_m": rail_clearance,
            "rail_max_post_extension_m": max(footings + gate_foot), "stair_treads": step_count,
            "stair_rise_m": float(level[-1] - level[0]), "path_m": path.length}


def preserve(base, out, m):
    paths = ["route.geojson", "geography.json", "castle-facades.brmesh",
             "west-hills-facades.brmesh", "mura-facades.brmesh", "corridor-facades.brmesh",
             "west-hills.glb", "viale-delle-mura.glb", "funicolare-bassa.glb",
             "bergamo-panorama.glb", "bergamo-terrain.glb"]
    for part in m["parts"]:
        for name, sha in (("mesh.brmesh", "payload_sha256"), ("ground-probes.f32", "probe_sha256")):
            path = part["id"] + "/" + name
            pinned(base / path, part[sha])
            paths.append(path)
    hashes = {path: digest(base / path) for path in paths}
    for path, sha in hashes.items():
        pinned(out / path, sha)
    return hashes


def viewpoints(line, ground, ref, overlook, out):
    views = {}
    for label, station, look in (("station", 9., 7.), ("approach", 37., 11.),
                                  ("bend", 89., 7.), ("climb", 130., 8.),
                                  ("forecourt", 173., 10.), ("forecourt-downhill", 185., -13.)):
        eye, target = shapely.get_coordinates(shapely.line_interpolate_point(line, [station, station + look]))
        height, look_height = ground(np.array([eye, target]))
        views[label] = {"eye": [eye[0], height + 1.58, eye[1]],
                        "target": [target[0], look_height + 1.30, target[1]], "lens": 25,
                        "chainage_m": station}
    steps = ref[1][51044531]
    eye = shapely.get_coordinates(steps.interpolate(1.))[0]
    target = shapely.get_coordinates(steps.interpolate(12.))[0]
    views["stair-materials"] = {"eye": [eye[0], float(ground(eye[None])[0]) + 1.13, eye[1]],
                               "target": [target[0], float(ground(target[None])[0]) + .72, target[1]], "lens": 29}
    path = ref[1][613811992]
    eye = shapely.get_coordinates(path.interpolate(78.))[0]
    target = shapely.get_coordinates(path.interpolate(67.))[0]
    floor = ground(np.array([eye, target]))
    views["park-path"] = {"eye": [eye[0], float(floor[0]) + 1.52, eye[1]],
                          "target": [target[0], float(floor[1]) + .85, target[1]], "lens": 25}
    views["castle-wall"] = {"eye": overlook["position"], "target": overlook["target"], "lens": 30}
    write_json(out / "review-cameras.json", views)


def aerial_review(directory, line, ref, out):
    pinned(directory / "receipt.json", AERIAL)
    rec = json.loads((directory / "receipt.json").read_bytes())
    pinned(directory / "orthophoto.png", rec["orthophoto_sha256"])
    systems = [osr.SpatialReference(), osr.SpatialReference()]
    for system, epsg in zip(systems, [7791, 3857]):
        system.ImportFromEPSG(epsg)
        system.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    transform = osr.CoordinateTransformation(*systems)
    x0, px, _, y0, _, py = rec["geotransform_epsg3857"]
    def pixel(coords):
        xy = coords * [1, -1] + ORIGIN[:2]
        x, y = np.asarray(transform.TransformPoints(xy))[:, :2].T
        return np.column_stack(((x - x0) / px, (y - y0) / py))
    route = pixel(np.asarray(line.coords))
    path = pixel(np.asarray(ref[1][613811992].coords))
    frame_xy = np.vstack((route, path))
    left, top = np.floor(frame_xy.min(axis=0) - 48).astype(int)
    right, bottom = np.ceil(frame_xy.max(axis=0) + 48).astype(int)
    crop = Image.open(directory / "orthophoto.png").crop((left, top, right, bottom))
    crop.save(out / "aerial-agea-2024.png")
    draw = ImageDraw.Draw(crop)
    offset = np.array([left, top])
    draw.line(list(map(tuple, route - offset)), fill="#ffb02e", width=4)
    draw.line(list(map(tuple, path - offset)), fill="#72d7fa", width=3)
    crop.save(out / "aerial-alignment.png")


def build(args):
    base = args.session.resolve()
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError(output)
    pinned(base / "manifest.json", BASELINE)
    pinned(args.dtm, DTM)
    pinned(args.reference, WEST_REFERENCE)
    m = json.loads((base / "manifest.json").read_bytes())
    pinned(args.dbgt, m["source_member_sha256"])
    line = local(shape(json.loads((base / "route.geojson").read_bytes())["features"][6]["geometry"]))
    area = shapely.box(*source_bounds(line.buffer(120).bounds))
    ds = ogr.Open(str(args.dbgt))
    road = shapely.union_all([local(shapely.force_2d(g)) for g in feature(ds, "AC_VEI", {5899, 796}, area)])
    walk = local(shapely.force_2d(feature(ds, "AC_PED", {165}, area)[0]))
    dtm = load_dtm(args.dtm, area.bounds)
    ground, _ = floor_view(load_parts(base, m))
    ref = reference(args.reference)
    parking = Polygon(ref[1][806867082])
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".roadside-", dir=output.parent) as temp:
        out = Path(temp) / "candidate"
        shutil.copytree(base, out, ignore=lambda root, _: {"manifest.json"} if Path(root) == base else set())
        visuals = ground_visuals(out, base, m, line, road, walk, parking)
        streetscape = scenery(out, base, m, ds, line, dtm, ground, road, ref)
        preserved = preserve(base, out, m)
        viewpoints(line, ground, ref, m["castle_overlook"], out)
        if args.aerial:
            aerial_review(args.aerial, line, ref, out)
        maps_path = out / "material-library"
        maps_path.mkdir()
        materials = {}
        for name, spec in SURFACES.items():
            maps = material_maps(name)
            folder = maps_path / name
            folder.mkdir()
            for channel, field in maps.items():
                field.save(folder / (channel + ".png"))
            materials[name] = {"span_m": spec.span, "source": "project-authored offline proxy",
                               "licence": "CC0-1.0", "runtime_px": 1024 if name in {"cobbles", "masonry"} else 512,
                               "sha256": {file.name: digest(file) for file in sorted(folder.glob("*.png"))}}
        write_json(maps_path / "provenance.json", materials)
        (maps_path / "LICENSE.txt").write_text(
            "Original generated maps are dedicated under CC0 1.0 Universal.\n"
            "https://creativecommons.org/publicdomain/zero/1.0/\n")
        report = {"baseline_manifest_sha256": BASELINE, "dtm_sha256": DTM,
                  "dbgt_member_sha256": m["source_member_sha256"], "osm_sha256": WEST_REFERENCE,
                  "axis_length_m": line.length, "ground_visuals": visuals, "scenery": streetscape,
                  "preserved_payloads": preserved, "material_library": materials,
                  "survey_features": {"AC_VEI": [5899, 796], "AC_PED": [165], "MU_DIV_MU_DIV_SUP": [10], "EL_DIV": [12173]},
                  "osm_features": [27424538, 51044531, 613811992, 682258072, 806867082, 6389140250],
                  "qualification": "review candidate", "production_admitted": False}
        write_json(out / "roadside-pass.json", report)
        m["roadside_pass_sha256"] = digest(out / "roadside-pass.json")
        write_json(out / "manifest.json", m)
        out.rename(output)
    print(json.dumps({"candidate": str(output), "manifest_sha256": digest(output / "manifest.json"),
                      "paving": visuals, "scenery": streetscape}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("session", "dbgt", "dtm", "reference", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--aerial", type=Path)
    args = parser.parse_args()
    ogr.UseExceptions()
    build(args)


if __name__ == "__main__":
    main()

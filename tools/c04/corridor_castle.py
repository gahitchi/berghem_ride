# SPDX-License-Identifier: GPL-3.0-only
"""Finish Via al Castello and the pedestrian setting on Hills Review 03."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

import numpy as np
from osgeo import ogr, osr
from scipy.ndimage import gaussian_filter1d
import shapely
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import substring
import trimesh

from geo.archive import digest
from geo.world_mesh import decode
from tools.c04.corridor_barriers import fara_parapet, reconcile
from tools.c04.corridor_departure import collision_mesh
from tools.c04.corridor_ground import CELL, FOOTPRINT, centroid_slopes, local, pack
from tools.c04.corridor_heights import smooth
from tools.c04.corridor_hills import (BASELINE as MURA, ROUTE, SECTIONS, WEST_REFERENCE, fit_ground,
                                    load_parts, material_labels, scenery_parts, street_controls)
from tools.c04.corridor_hills_objects import build_volumes, short_segments, wall_section, west_reference
from tools.c04.corridor_mura import floor_view, frame
from tools.c04.corridor_mura_objects import levels, quad, xyz
from tools.c04.corridor_mura_panorama import source_bounds
from tools.c04.corridor_sources import ORIGIN, load_dtm, road_surface, rows, write_json
from tools.c04.corridor_viale_objects import panel, surface
from tools.c04.integrated_terrain import mesh_arrays

BASELINE = "a9a32eb09a7a31ef4f7f2e2841b1895ef9054d1ed53b9bf8dbe61f245059e22a"
ARRIVAL = 184.
OVERLOOK = 6389140249
SOURCE_WAYS = {27424538, 51044531, 613811992, 682258072, 806867082}
SOURCE_NODES = {6367683256, 6389140250, OVERLOOK}


def reference(path):
    def spatial(epsg):
        result = osr.SpatialReference()
        result.ImportFromEPSG(epsg)
        result.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        return result

    transform = osr.CoordinateTransformation(spatial(4326), spatial(7791))
    root = ET.parse(path).getroot()
    nodes = {int(n.attrib["id"]): (float(n.attrib["lon"]), float(n.attrib["lat"])) for n in root.findall("node")}
    ways = {int(w.attrib["id"]): [int(n.attrib["ref"]) for n in w.findall("nd")]
            for w in root.findall("way") if int(w.attrib["id"]) in SOURCE_WAYS}
    ids = sorted(SOURCE_NODES.union(*(set(v) for v in ways.values())))
    xy = np.asarray(transform.TransformPoints([nodes[i] for i in ids]))[:, :2]
    xy = (xy-ORIGIN[:2]) * [1., -1.]
    coords = dict(zip(ids, xy))
    return {i: Point(coords[i]) for i in SOURCE_NODES}, {i: LineString([coords[n] for n in nd]) for i, nd in ways.items()}


def survey_profile(ds, bounds, line):
    source = next(g for fid, g, _ in rows(ds, "EL_STR", bounds) if fid == 2268)
    vertices = shapely.get_coordinates(source, include_z=True)
    xy = (vertices[:, :2]-ORIGIN[:2]) * [1., -1.]
    points = shapely.points(xy)
    s = shapely.line_locate_point(line, points)
    if np.max(shapely.distance(points, line)) > .10 or not np.isfinite(vertices[:, 2]).all():
        raise ValueError("the surveyed route does not match Via al Castello")
    order = np.argsort(s)
    return s[order], vertices[order, 2]-ORIGIN[2]


def castle_height_fit(parts, line, road, dtm, protected, survey):
    stations, lidar, camber = street_controls(line, road, dtm, None)
    observed = np.interp(stations, *survey)
    # FID 2268 follows a higher surface between metres 10 and 26, while
    # spots 24453/24412 and the raster bracket the lower roadway. Around
    # metres 64 to 90 spot heights 24405/44988 instead agree with FID 2268.
    weight = smooth((stations-41.)/17.) * smooth((98.-stations)/10.)
    weight += .48*smooth((stations-102.)/12.)*smooth((146.-stations)/13.)
    corrected = gaussian_filter1d(lidar + weight*(observed-lidar), 1.8, mode="nearest")
    deltas = fit_ground(parts, {6: line}, road, dtm, protected, {6: (stations, corrected)})
    unique, inverse = np.unique(np.vstack([v[:,[0,2]] for _, v, _ in parts]), axis=0, return_inverse=True)
    base = np.full(len(unique), np.inf)
    np.minimum.at(base, inverse, np.concatenate([v[:,1] for _, v, _ in parts]))
    points = shapely.points(unique)
    index = np.flatnonzero(shapely.dwithin(points, line, 3.45) & ~shapely.covers(protected, points))
    center, cross = frame(line, shapely.line_locate_point(line, points[index]))
    s = shapely.line_locate_point(line, points[index])
    offset = np.einsum("ij,ij->i", unique[index]-center, cross)
    shoulder = smooth((3.45-np.abs(offset))/1.28) * smooth((.75-shapely.distance(points[index],road))/.75)
    w = smooth((s-2.0)/4.5)*shoulder
    delta = np.zeros(len(unique))
    delta[index] = (np.interp(s, stations, corrected)+np.interp(s, stations, camber)*offset-base[index])*w
    mix = np.zeros(len(unique))
    mix[index] = w
    return np.split(np.concatenate(deltas)*(1.-mix[inverse])+delta[inverse],
                    np.cumsum([len(v) for _,v,_ in parts])[:-1]), (stations, corrected)


def polygon_surface(poly, ground, dtm, lift=.035):
    g = shapely.get_parts(shapely.constrained_delaunay_triangles(shapely.segmentize(poly, 2.4)))
    xy = shapely.get_coordinates(g).reshape(-1, 4, 2)[:, :3].reshape(-1, 2)
    y = levels(ground, dtm, xy) + lift
    return surface(xyz(xy, y), np.arange(len(xy)).reshape(-1, 3)[:, ::-1])


def bars(xy, floor, crest, groups, colliders, towards=None):
    a, b = xy
    d = float(np.linalg.norm(b-a))
    t = (b-a)/d
    n = t[::-1]*[1., -1.]
    center = (a+b)/2.
    lower = floor+.20
    for height in (lower, crest):
        groups["lamp"].append(quad(xyz(xy, height-.035), xyz(xy, height+.035)))
    for amount in np.linspace(0., 1., max(2, int(np.ceil(d/.15))+1)):
        pos = a + amount * (b-a)
        bottom = float(np.interp(amount, [0.,1.], lower))
        top = float(np.interp(amount, [0.,1.], crest))
        groups["lamp"].append(panel(pos, t, n, (.029,top-bottom,.043), (0.,(top+bottom)/2.,0.)))
    # Aggregate elementary bars as one contact face at the real fence plane.
    colliders.append(quad(xyz(xy, lower), xyz(xy, crest+.035), facing=towards))


def steps(line, count, width, ground, dtm, groups, colliders):
    # The surveyed paths are considerably steeper than the vehicle shelf.
    # Put risers where the mapped grade rises, leaving the level apron open.
    s = np.linspace(0., line.length, count+1)
    xy, n = frame(line, s)
    level = levels(ground, dtm, xy)
    if level[-1] < level[0]:
        xy, n, level = xy[::-1], -n[::-1], level[::-1]
    level = np.linspace(level[0]+.10, level[-1]+.10, len(level))
    a, b = xy-n*width/2., xy+n*width/2.
    tread_faces, risers = [], []
    for i in range(count):
        tread_faces.append(quad(xyz(np.array([a[i], b[i]]), level[i+1]),
                                xyz(np.array([a[i+1], b[i+1]]), level[i+1])))
        risers.append(quad(xyz(np.array([a[i], b[i]]), level[i]-.07),
                           xyz(np.array([a[i], b[i]]), level[i+1])))
    groups["gate_stone"].extend([*tread_faces, *risers])
    # Decorative upper treads are outside the motorcycle chassis mesh.
    if len(risers):
        colliders.extend(risers[:5])
    return float(level[-1]-level[0])


def castle_masonry(ds, area, dtm, ground, groups, colliders, inherited):
    source = next(g for fid, g, _ in rows(ds, "MU_DIV_MU_DIV_SUP", area.bounds) if fid == 10)
    fine = []
    for polygon in shapely.get_parts(source):
        for ring in shapely.get_rings(polygon):
            coords = shapely.get_coordinates(ring, include_z=True)
            extent = (coords[:, :2]-ORIGIN[:2]) * [1., -1.]
            fine.append(LineString(extent))
            for a, b, low, high in zip(extent[:-1], extent[1:], coords[:-1,2], coords[1:,2]):
                if np.linalg.norm(b-a) < .24:
                    continue
                xy = np.array([a,b])
                top = np.array([low,high])-ORIGIN[2]
                n = (b-a)[::-1]*[1.,-1.]/np.linalg.norm(b-a)
                near = np.minimum(levels(ground,dtm,xy+n*.55), levels(ground,dtm,xy-n*.55))
                foot = np.minimum(near-.15, top-.22)
                # The previous layer has portions of the same curtains. Use
                # only missing segments and add the surveyed coping above them.
                if not inherited.dwithin(Point(xy.mean(axis=0)), .6):
                    wall_section(xy,n,foot,top+.035,.33,"bastion_masonry",groups,colliders,False)
                groups["stone_trim"].append(quad(xyz(xy+n*.21,top+.07),xyz(xy-n*.21,top+.07)))
    return shapely.union_all(fine)


def scenery(ds, lines, road, ref, dtm, ground, inherited):
    nodes, ways = ref
    line = lines[6]
    groups, colliders = defaultdict(list), []
    # Keep all accepted shells. Add only unrepresented volumes around the
    # access and on the upper fort terrace.
    close = substring(line, 22., line.length).buffer(45.).union(nodes[OVERLOOK].buffer(39.))
    _, buildings = build_volumes(ds, close, line, road, dtm, ground, groups, colliders,
                                 exclude=set(inherited["building_fids"]))
    groups["gate_stone"].append(polygon_surface(Polygon(ways[806867082]), ground, dtm))
    fence = ways[682258072]
    for xy in short_segments(fence, 2.35):
        floor = levels(ground, dtm, xy)
        bars(xy, floor, floor+1.05, groups, colliders)
    stairs = ways[51044531]
    # The two connections are mapped as a staircase and a pedestrian path.
    banked_stairs = steps(stairs, 52, 1.85, ground, dtm, groups, colliders)
    path = ways[613811992]
    paved = path.buffer(.75, cap_style="flat", join_style="bevel")
    groups["gate_stone"].append(polygon_surface(paved, ground, dtm))
    gate = nodes[6389140250]
    s = path.project(gate)
    xy, across = frame(path, np.array([s]))
    wings = xy[0]+across[0]*np.array([[-.95],[.95]])
    floor = levels(ground,dtm,wings)
    bars(wings, floor, floor+1.05, groups, colliders)

    return groups, colliders, {"buildings": buildings, "upper_fence_m": fence.length,
             "footpath_m": path.length, "steps_rise_m": banked_stairs}


def overlook_camera(ds, area, point):
    wall = next(g for fid,g,_ in rows(ds,"MU_DIV_MU_DIV_SUP",area.bounds) if fid == 10)
    xyz_source = shapely.get_coordinates(wall,include_z=True)
    planar = (xyz_source[:,:2]-ORIGIN[:2])*[1.,-1.]
    xz = np.asarray(point.coords[0])
    near = np.linalg.norm(planar-xz,axis=1)<4.0
    crest = float(np.median(xyz_source[near,2])-ORIGIN[2])
    # The bare-earth raster records the ditch at this spot. Reference the
    # camera to the upper masonry platform, just above the surveyed coping.
    return {"position": [float(xz[0]),crest+.70,float(xz[1])],
            "target": [735.,-36.,360.]}


def reconstruct(args):
    baseline, output = args.session.resolve(), args.output.resolve()
    m = json.loads((baseline/"manifest.json").read_bytes())
    for path, pin in ((baseline/"manifest.json", BASELINE), (baseline/"route.geojson", ROUTE),
                      (baseline/"hills.json", m["hills_receipt_sha256"]),
                      (baseline/"west-hills-facades.brmesh", m["hills_facade_sha256"]),
                      (args.reference, WEST_REFERENCE), (args.dbgt, m["source_member_sha256"])):
        if digest(path) != pin:
            raise ValueError(f"source identity {path}")
    if digest(args.mura/"manifest.json") != MURA:
        raise ValueError("Mura ground material source identity")
    raw = json.loads((baseline/"route.geojson").read_bytes())
    lines = [local(shapely.geometry.shape(f["geometry"])) for f in raw["features"]]
    line = lines[6]
    area = box(*source_bounds(line.buffer(120.).bounds))
    dtm = load_dtm(args.dtm, area.bounds)
    ds = ogr.Open(str(args.dbgt))
    road = local(road_surface(ds, area, "AC_VEI")[0])
    parts = load_parts(baseline, m)
    before, _ = floor_view(parts)
    # Transition from the accepted church junction. Blend neighbouring land
    # only in the documented castle corridor, where the shelf is distinct.
    protected = shapely.union_all([lines[i].buffer(2.2 if i==9 else 7.) for i in (4,5,9,10)]
                                  + [substring(line,0.,1.6).buffer(2.)])
    limits = line.buffer(10.)
    survey = survey_profile(ds, area.bounds, line)
    deltas, target = castle_height_fit(parts, line, road.buffer(.018), dtm, protected, survey)
    revised, changes = [], []
    for (part, v, f), delta in zip(parts, deltas):
        active = shapely.covers(limits, shapely.points(v[:, [0,2]]))
        d = np.where(active, delta*shapely.distance(shapely.points(v[:, [0,2]]), limits.boundary).clip(0,3)/3, 0)
        if np.any(d):
            v = v.copy()
            v[:, 1] = (v[:, 1]+d).astype("f4")
            changes.append(part["id"])
        revised.append([part, v, f])
    after, _ = floor_view(revised)
    previous = json.loads((baseline/"hills.json").read_bytes())
    refs = west_reference(args.reference)
    cobbles = shapely.union_all([g for _, g, tags in refs if tags.get("surface") == "unhewn_cobblestone"
                                  and tags.get("name") == "Via San Vigilio"])
    old_mask = shapely.union_all([FOOTPRINT.buffer(8.), lines[0].buffer(35.), lines[1].buffer(53.),
                                 lines[2].buffer(11.), substring(line,30.,line.length).buffer(5.5)])
    old_axis = shapely.union_all([lines[i] for i in SECTIONS])
    shutil.copytree(baseline, output, ignore=lambda root, _: (
        {"manifest.json", *changes} if Path(root)==baseline else set()))
    textured = set(json.loads((baseline/"departure.json").read_bytes())["textured_ground_parts"])
    m["parts"] = []
    for (part, old, _), (_, v, f) in zip(parts, revised):
        name = part["id"]
        if name in changes:
            old_mura, _ = mesh_arrays(decode((args.mura/name/"mesh.brmesh").read_bytes()))
            materials = material_labels(old_mura, old, f, lines, cobbles, old_axis, old_mask)
            points = shapely.points(v[f[:,:3]].mean(axis=1)[:,[0,2]])
            castle = shapely.dwithin(points, line, 5.4) & ~shapely.covers(protected, points)
            materials[castle & (f[:,4] == 1)] = 9
            materials[castle & (f[:,4] == 2)] = 7
            part = pack(output/name, name, v, f[:,:3], f[:,4], part["ground_count"],
                        street_labels=materials, texture_detail=name in textured)
            if part["conservative_codec_bad_faces"]:
                raise ValueError(f"native codec margin in {name}")
        m["parts"].append(part)

    ref = reference(args.reference)
    groups, colliders, detail = scenery(ds, lines, road, ref, dtm, after, previous["streetscape"])
    detail["overlook"] = overlook_camera(ds,area,ref[0][OVERLOOK])
    prior_v, prior_f = mesh_arrays(decode((baseline/"west-hills-facades.brmesh").read_bytes()))
    prior_wall = shapely.union_all(shapely.linestrings(prior_v[prior_f[:,:3]][:, :2, :][:,:,[0,2]]))
    masonry = castle_masonry(ds, area, dtm, after, groups, colliders, prior_wall)
    detail["castle_survey_ring_m"] = masonry.length
    priority = lines[:7]
    envelope = shapely.union_all(priority).buffer(58.)
    all_dtm = load_dtm(args.dtm, source_bounds(envelope.bounds))
    all_road = local(road_surface(ds,box(*source_bounds(envelope.bounds)),"AC_VEI")[0])
    barriers = reconcile(ds, priority, all_road, all_dtm, after, prior_v, prior_f[:,:3],
                         groups, colliders, bars)
    repaired_parapet = fara_parapet(lines[1], all_dtm, after, prior_v, prior_f[:,:3], groups, colliders)
    scene_path = output/"san-vigilio-castle.glb"
    collision_path = output/"castle-facades.brmesh"
    result = scenery_parts(scene_path, groups)
    count = collision_mesh(collision_path, [surface(prior_v, prior_f[:, :3]), *colliders])
    for name, s in (("castle-approach", 35.), ("castle-forecourt", ARRIVAL)):
        xy, n = frame(line, np.array([s]))
        ix, iz = np.floor(xy[0]/CELL).astype(int)
        m["review_starts"][name] = {"start_part": f"ground-{ix:+d}-{iz:+d}",
                                    "spawn": np.r_[xy[0], n[0, ::-1]*[1,-1]].tolist()}
    m.update(castle_sha256=digest(scene_path), castle_facade_sha256=digest(collision_path),
             castle_arrival_chainage_m=ARRIVAL, castle_overlook=detail["overlook"])
    report = {"baseline": BASELINE, "route": ROUTE, "dtm_sha256": digest(args.dtm),
              "access": {"scenario": "closed-course diagnostic permanent layout",
                         "vehicle_arrival": "Via al Castello forecourt, under ordinary access rules",
                         "pedestrian_paths": [51044531, 613811992], "mapped_reverse_oneway_ways": [27424537, 861192570],
                         "temporary_restrictions_until": "2027-01-15",
                         "municipal_notice": "https://bergamo2030.it/cantiere/interventi-di-riqualificazione-di-citta-alta/"},
              "protected_route": "Preserved up to the Via al Castello tie-in",
              "native_parts_changed": changes, "vehicle_arrival_chainage_m": ARRIVAL,
              "profile": {"before": centroid_slopes(line, dtm, before), "after": centroid_slopes(line, dtm, after)},
              "paved_shelf_profile_m": np.column_stack(target)[::5].tolist(),
              "castle": detail, "scenery": result, "chassis_triangles": count, "barrier_inventory": barriers,
              "mura_parapet_restored_m": repaired_parapet,
              "survey_road_fid": 2268, "survey_castle_wall_fid": 10, "production_admitted": False}
    write_json(output/"castle.json", report)
    m["castle_receipt_sha256"] = digest(output/"castle.json")
    write_json(output/"manifest.json", m)
    print(result, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("session", "mura", "dbgt", "dtm", "reference", "output"):
        parser.add_argument("--"+name, required=True, type=Path)
    ogr.UseExceptions()
    reconstruct(parser.parse_args())


if __name__ == "__main__":
    main()

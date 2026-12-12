# SPDX-License-Identifier: GPL-3.0-only
"""Audit the primary corridor from the archived municipal graph and original DBGT."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
from osgeo import gdal, ogr, osr
import shapely
from shapely.geometry import LineString, Point, mapping
from shapely.ops import substring

from geo.archive import digest
from geo.br01_corridor import get_layer
from geo.ordered_profile import section_path
from geo.road_surfaces import transform
from geo.route_topology import graph, shortest
from geo.terrain_mesh import GRID, MOSAIC_SHA
from geo.world_collection import DBGT
from tools.c04.cached_aerial import srs
from tools.c04.ground_plan import polygon_parts
from tools.c04.transition_probe import dtm_values

TOPOLOGY = "9dc0a67c30cc83abfe3f6f3266b104d9d95ab80e4916a44f2e16799f6db38950"
STREETS = "902496efb215cc72690c138022af5776cdd11484b9ea217af27dc654f9d568ca"
CIVICS = "d5692a3935af547563bfe4b3cf271e312c767e9e274f8223b58e8d2a4195c430"
ACCEPTED_BOUNDS = shapely.box(551120, 5061520, 551340, 5061740)
ORIGIN = (551120., 5061740., 360.)
LAYERS = ("AC_VEI", "AC_PED", "AR_STR", "EL_STR", "EL_FUN", "PT_QUO", "MU_DIV_MU_DIV_SUP",
          "MU_SOS_MSOS_SUP", "EL_DIV", "SCARPT_SCARPT_SUP_L", "BRK_LN", "PONTE_PONTE_SEDE",
          "AC_VEI_AC_VEI_SUP_SR", "AC_PED_AC_PED_SUP_SR", "UN_VOL")
CONTEXT_M = 34


def write_json(path, value):
    with path.open("x") as out:
        json.dump(value, out, sort_keys=True, indent=2, allow_nan=False)
        out.write("\n")


def pinned_json(path, expected):
    if digest(path) != expected:
        raise ValueError(f"source digest mismatch: {path}")
    return json.loads(path.read_bytes())


def rows(ds, name, bounds):
    layer = get_layer(ds, name)
    layer.SetSpatialFilterRect(*bounds)
    try:
        for f in layer:
            g = f.GetGeometryRef()
            if g is not None and not g.IsEmpty():
                yield f.GetFID(), shapely.from_wkb(bytes(g.ExportToIsoWkb())), f.items()
    finally:
        layer.SetSpatialFilter(None)


def points_on(line, step):
    distances = np.linspace(0, line.length, max(2, 1 + math.ceil(line.length / step)))
    return distances, shapely.line_interpolate_point(line, distances)


def load_dtm(path, bounds, *, verify=True):
    if verify and digest(path) != MOSAIC_SHA:
        raise ValueError("DTM mosaic digest mismatch")
    ds = gdal.Open(str(path))
    if ds is None or ds.GetGeoTransform() != GRID:
        raise ValueError("unexpected DTM grid")
    west, south, east, north = bounds
    col, row = math.floor(west - GRID[0]) - 5, math.floor(GRID[3] - north) - 5
    width, height = math.ceil(east - GRID[0]) - col + 6, math.ceil(GRID[3] - south) - row + 6
    band = ds.GetRasterBand(1)
    data = band.ReadAsArray(col, row, width, height).astype(float)
    data[(data == band.GetNoDataValue()) | ~np.isfinite(data)] = np.nan

    def sample(xy):
        return dtm_values(np.asarray(xy), ORIGIN, (data, col, row, GRID))

    return sample


def as_local(xy):
    return (np.asarray(xy) - ORIGIN[:2]) * [1, -1]


def line_from_edges(section, project):
    path = section_path(section)
    return LineString([project(p) for p in path])


def road_surface(ds, domain, name):
    parts, rejected = [], []
    for fid, original, _ in rows(ds, name, domain.bounds):
        g = shapely.force_2d(original)
        if not g.intersects(domain):
            continue
        if not g.is_valid:
            rejected.append({"fid": fid, "reason": shapely.is_valid_reason(g)})
            # Preserve the polygonal parts of the source rings. It means
            # even-odd polygon membership, with every repair reported.
            g = shapely.make_valid(g)
        parts.extend(polygon_parts(g))
    return shapely.union_all(parts), rejected


def dbgt_axis(ds, bounds, start, end):
    rows_ = []
    for fid, g, _ in rows(ds, "EL_STR", bounds):
        for i, line in enumerate(shapely.get_parts(g)):
            coords = shapely.get_coordinates(line, include_z=True)
            rows_.append(("EL_STR", fid, i, coords.tolist()))
    adjacency, edges, _ = graph(rows_)
    anchors = [min(adjacency, key=lambda p: math.dist(p, anchor)) for anchor in (start, end)]
    route = shortest(adjacency, edges, [anchors[0]], [anchors[1]], max_length=1400)
    if route is None:
        raise ValueError("the primary approach has no exact DBGT XY vertex path")
    coords = section_path(route)
    original = {(fid, i): xyz for _, fid, i, xyz in rows_}
    levels = []
    for edge in route["edges"]:
        choices = []
        for src in edge["source_edges"]:
            path = original[src["objectid"], src["path_index"]]
            a, b = path[src["segment_index"]:src["segment_index"] + 2]
            if a[:2] != edge["from_xy"]:
                a, b = b, a
            if a[:2] != edge["from_xy"] or b[:2] != edge["to_xy"]:
                raise ValueError("broken original DBGT edge")
            if a[2] and b[2]:
                choices.append((a[2], b[2]))
        levels.append(choices)
    gaps = []
    for i, (a, b) in enumerate(zip(levels, levels[1:]), 1):
        gap = min((abs(y - z) for _, y in a for z, _ in b), default=None)
        if gap is None or gap > .001:
            gaps.append({"xy": coords[i], "original_edge_end_height_difference_m": gap})
    return LineString(coords), sorted({s["objectid"] for e in route["edges"] for s in e["source_edges"]}), [
        math.dist(p, q) for p, q in zip(anchors, (start, end))], gaps


def osm_reference(paths, project):
    ways, nodes = {}, {}
    for path in paths:
        root = ET.parse(path).getroot()
        for row in root.findall("node"):
            nodes[row.get("id")] = (float(row.get("lon")), float(row.get("lat")))
        for row in root.findall("way"):
            attrs = {t.get("k"): t.get("v") for t in row.findall("tag")}
            if attrs.get("name"):
                ways[row.get("id")] = attrs, [n.get("ref") for n in row.findall("nd")]
    result = {}
    for fid, (attrs, refs) in ways.items():
        if len(refs) >= 2 and all(r in nodes for r in refs):
            result[fid] = (attrs, LineString([project(*nodes[r])[:2] for r in refs]))
    return result


def compare(line, ref):
    if ref.is_empty:
        return None
    _, pts = points_on(line, 2)
    d = shapely.distance(pts, ref)
    return dict(p95_m=float(np.percentile(d, 95)), max_m=float(d.max()), samples=len(d))


def span_report(line, road, sample):
    d, pts = points_on(line, 5)
    before = shapely.get_coordinates(shapely.line_interpolate_point(line, np.maximum(0, d - 2)))
    after = shapely.get_coordinates(shapely.line_interpolate_point(line, np.minimum(line.length, d + 2)))
    normals = (after - before)[:, ::-1] * [-1, 1]
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    centers = shapely.get_coordinates(pts)
    width, fallback, crossfall = [], [], []
    for p, direction, point in zip(centers, normals, pts):
        cut = LineString([p - 25 * direction, p + 25 * direction])
        segments = [g for g in shapely.get_parts(cut.intersection(road)) if g.geom_type == "LineString"]
        hit = [g for g in segments if g.distance(point) < 1e-5]
        if len(hit) != 1:
            fallback.append(p.tolist())
            continue
        length = hit[0].length
        if length >= 49.9:
            continue
        width.append(length)
        # Compare inner transverse slopes so that adjacent banks and curbs
        # are not aliased into the carriageway measurement.
        a, b = [hit[0].interpolate(k, normalized=True) for k in (.2, .8)]
        z = sample(as_local([(a.x, a.y), (b.x, b.y)]))
        if np.isfinite(z).all():
            crossfall.append(abs(z[1] - z[0]) / (length * .6))
    z = sample(as_local(centers))
    covered = line.intersection(road).length
    slope = np.abs(np.diff(z) / np.diff(d))
    return dict(length_m=line.length, vehicle_polygon_covered_m=covered,
                uncovered_m=line.length - covered, dtm_samples=len(z), dtm_valid_samples=int(np.isfinite(z).sum()),
                dtm_ascent_m=float(np.nansum(np.maximum(np.diff(z), 0))),
                dtm_absolute_longitudinal_max=float(np.nanmax(slope)),
                dtm_absolute_longitudinal_p95=float(np.nanpercentile(slope, 95)),
                vehicle_polygon_span_p05_m=float(np.percentile(width, 5)) if width else None,
                vehicle_polygon_span_p95_m=float(np.percentile(width, 95)) if width else None,
                dtm_inner_crossfall_p95=float(np.percentile(crossfall, 95)) if crossfall else None,
                missing_cross_sections_east_north=fallback)


def audit(args):
    topology = pinned_json(args.topology, TOPOLOGY)
    streets = pinned_json(args.streets, STREETS)
    civics = pinned_json(args.civics, CIVICS)
    if topology["named_response_sha256"] != streets["response_sha256"] or digest(args.dbgt) != DBGT:
        raise ValueError("municipal or survey evidence identity mismatch")
    tr = transform()
    project = lambda p: tr.TransformPoint(*p)[:2]
    wgs = osr.CoordinateTransformation(srs(4326), srs(7791)).TransformPoint
    civic = {street: [wgs(float(r["lon"]), float(r["lat"]))[:2] for r in civics
                      if r["descrizionetoponimo"] == street and r["numero"] == number]
             for street, number in (("VITTORIO EMANUELE II", "60"), ("SAN VIGILIO", "56"), ("AL CASTELLO", "8"))}
    official = topology["ordered_middle_candidate"]
    middle = [(s["street"], line_from_edges(s, project), "primary", "municipal exact graph")
              for s in official["sections"]]
    san = [line_from_edges(s, project) for s in official["san_vigilio_endpoint_candidates"]]
    branches = []
    for s in official["sections"]:
        if s.get("unused_source_edges"):
            edges = [LineString([project(e["from_xy"]), project(e["to_xy"])]) for e in s["unused_source_edges"]]
            branches.extend((s["street"] + "_branch", line, "branch", "municipal exact graph")
                            for line in shapely.get_parts(shapely.line_merge(shapely.MultiLineString(edges))))
    ds = ogr.Open(str(args.dbgt), 0)
    if ds is None:
        raise ValueError("cannot read original DBGT")
    approach, dbgt_east, offsets, approach_height_gaps = dbgt_axis(ds, (551740, 5060980, 552380, 5061470),
        np.median(civic["VITTORIO EMANUELE II"], axis=0), middle[0][1].coords[0])
    # The civic points identify the entrance, across the pavement from the
    # divided carriageway. Select the beginning of the continuous uphill
    # vehicle-area component, then project the entrance onto that component.
    station = Point(np.median(civic["VITTORIO EMANUELE II"], axis=0))
    approach_pavement, _ = road_surface(ds, approach.buffer(15), "AC_VEI")
    approach_parts = [p for p in shapely.get_parts(approach.intersection(approach_pavement.buffer(-.8)))
                      if p.geom_type == "LineString" and p.length > 10]
    departure_search = substring(approach, 0, min(70, approach.length))
    usable = [p for p in approach_parts if p.intersects(departure_search) and p.length > 30]
    if not usable:
        raise ValueError("the station approach has no supported departure")
    station_road = min(usable, key=station.distance)
    start = approach.project(station_road.interpolate(station_road.project(station)))
    approach = substring(approach, start + 2, approach.length)
    castle_survey = [(fid, g) for fid, g, _ in rows(ds, "EL_STR", (550580, 5061820, 550760, 5062030))
                     if fid == 2268]
    if len(castle_survey) != 1:
        raise ValueError("missing Via al Castello vehicle approach")
    castle = shapely.get_parts(shapely.force_2d(castle_survey[0][1]))[0].reverse()
    official_start = project(streets["street_summaries"]["via_al_castello"]["paths"][0]["first_xyz"][:2])
    if Point(castle.coords[0]).distance(Point(official_start)) > .10:
        raise ValueError("Via al Castello does not match municipal junction")
    san_towards_castle = min(san, key=lambda line: line.distance(Point(official_start)))
    castle_junction = san_towards_castle.project(Point(official_start))
    san_traversal = substring(san_towards_castle, 0, castle_junction)
    san_other = next(line for line in san if line is not san_towards_castle)
    branches.extend((("via_san_vigilio_eastern_approach", substring(san_towards_castle, castle_junction,
                      san_towards_castle.length), "branch", "municipal exact graph"),
                     ("via_san_vigilio_western_belvedere", san_other, "branch", "municipal exact graph")))
    paths = [("viale_vittorio_emanuele_ii", approach, "primary", "DBGT EL_STR exact graph")] + middle + [
        ("via_san_vigilio", san_traversal, "primary", "municipal exact graph"),
        ("via_al_castello", castle, "primary", "DBGT EL_STR 2268 vehicle approach")]
    domain = shapely.union_all([ACCEPTED_BOUNDS, *(line.buffer(CONTEXT_M, quad_segs=5)
                              for _, line, _, _ in paths + branches)])
    road, road_repairs = road_surface(ds, domain, "AC_VEI")
    sample = load_dtm(args.dtm, domain.bounds)
    osm = osm_reference(args.osm, wgs) if args.osm else {}
    names = {
        "viale_vittorio_emanuele_ii": "viale vittorio emanuele secondo", "viale_delle_mura": "viale delle mura",
        "largo_colle_aperto": "largo colle aperto", "via_costantino_beltrami": "via costantino beltrami",
        "via_felice_cavagnis": "via felice cavagnis", "via_al_castello": "via al castello",
        "via_san_vigilio": "via san vigilio",
    }
    alignments = []
    features = []
    for name, line, role, source in paths + branches:
        base = next((k for k in names if name.startswith(k)), name)
        ref = shapely.union_all([l for props, l in osm.values() if props["name"].lower() == names.get(base)
                                 and props.get("highway") in ("tertiary", "secondary", "unclassified", "residential")])
        r = {"section": name, "role": role, "source": source, **span_report(line, road, sample),
             "secondary_osm_offset": compare(line, ref)}
        alignments.append(r)
        features.append({"type": "Feature", "properties": {"name": name, "role": role, "source": source},
                         "geometry": mapping(line)})
    joins = []
    for (a, line, _, _), (b, next_line, _, _) in zip(paths, paths[1:]):
        p, q = Point(line.coords[-1]), Point(next_line.coords[0])
        distance = p.distance(q)
        cover = bool(road.covers(LineString([p, q]) if distance > 0 else p))
        joins.append(dict(from_section=a, to_section=b, endpoint_offset_m=distance, dbgt_vehicle_area=cover,
                          endpoints_east_north=[list(p.coords[0]), list(q.coords[0])]))
    summary = {}
    for layer in LAYERS:
        selected = [(fid, g, a) for fid, g, a in rows(ds, layer, domain.bounds) if shapely.force_2d(g).intersects(domain)]
        summary[layer] = {"features": len(selected), "coordinates": sum(int(shapely.get_num_coordinates(g)) for _, g, _ in selected),
                          "raw_levels": dict(Counter(str(a[k]) for _, _, a in selected for k in a if k.endswith("_LIV")))}
        if layer in ("PONTE_PONTE_SEDE", "BRK_LN"):
            summary[layer]["intersecting_primary_axes"] = [fid for fid, g, _ in selected
                if any(shapely.force_2d(g).intersects(line) for _, line, _, _ in paths)]
        if layer == "PT_QUO":
            summary[layer]["raw_seats"] = dict(Counter(str(a["PT_QUO_SED"]) for _, _, a in selected))
    report = dict(kind="c04_primary_corridor_source_audit", crs="EPSG:7791", origin=list(ORIGIN),
                  topology_receipt_sha256=TOPOLOGY, municipal_streets_receipt_sha256=STREETS, civic_sha256=CIVICS,
                  dbgt_member_sha256=DBGT, dtm_mosaic_sha256=MOSAIC_SHA,
                  secondary_osm_sha256=[digest(p) for p in args.osm], context_buffer_m=CONTEXT_M,
                  bounds_east_north=list(domain.bounds), area_m2=domain.area, sections=alignments, joins=joins,
                  primary_length_m=sum(line.length for _, line, _, _ in paths), survey_layers=summary,
                  civic_anchors_east_north=civic, dbgt_approach_source_fids=dbgt_east,
                  dbgt_approach_endpoint_offsets_m=offsets, dbgt_approach_height_gaps=approach_height_gaps,
                  station_entrance_to_departure_m=station.distance(Point(approach.coords[0])), invalid_vehicle_source_rings=road_repairs,
                  all_selected_mura_source_edges=True, all_cavagnis_branches_selected=True,
                  vertical_datum_verified=False, production_admitted=False)
    args.output.mkdir(parents=True, exist_ok=False)
    write_json(args.output / "source-audit.json", report)
    write_json(args.output / "route.geojson", {"type": "FeatureCollection", "features": features})
    write_json(args.output / "domain.geojson", mapping(domain))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dbgt", "dtm", "topology", "streets", "civics", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--osm", type=Path, nargs="*", default=[])
    args = parser.parse_args()
    ogr.UseExceptions()
    gdal.UseExceptions()
    audit(args)


if __name__ == "__main__":
    main()

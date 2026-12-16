# SPDX-License-Identifier: GPL-3.0-only
"""Build a common road/pavement/terrain subdivision around the accepted C04 slice."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import shutil

import numpy as np
from osgeo import ogr
import shapely
from shapely.affinity import affine_transform
from shapely.geometry import LineString, Polygon, box, shape
from shapely.strtree import STRtree
import trimesh

from geo.archive import digest
from geo.world_mesh import decode
from geo.world_collection import DBGT
from tools.c04 import collision_condition as codec, corridor_heights as heights, street_preview as street
from tools.c04.corridor_sources import ORIGIN, as_local, load_dtm, road_surface, rows, write_json
from tools.c04.corridor_materials import material_tile
from tools.c04.integrated_terrain import edges_for, ground_sampler, mesh_arrays, write_mesh

KIND = "c04_primary_corridor_diagnostic"
ACCEPTED = "b2a2d4d418c89dd4c0866e1a5689b2bc0371005cb08f9c6ff7bf00221cd05256"
FOOTPRINT = box(0, 0, 220, 220)
OUTSIDE_SEAM = box(-4, -4, 224, 224)
PRECISION = 1 / 64
CELL = 480
CLASSES = ("unclassified", "road", "pedestrian", "wall_evidence", "boundary")


def local(g):
    return affine_transform(g, [1, 0, 0, -1, -ORIGIN[0], ORIGIN[1]])


def positions(points, source):
    nearest = shapely.line_interpolate_point(source, shapely.line_locate_point(source, points))
    return shapely.get_coordinates(nearest)


def border_edges(vertices, faces):
    return [edge for refs in edges_for(faces).values() if len(refs) == 1
            for _, edge in refs]


def closed_ring(xy, rectangle):
    original = LineString(rectangle.exterior.coords)
    arc = shapely.line_locate_point(original, shapely.points(xy))
    return xy[np.argsort(arc, kind="stable")]


def grid_lines(bounds, step):
    lo = np.floor(np.array(bounds[:2]) / step) * step
    hi = np.ceil(np.array(bounds[2:]) / step) * step
    for x in np.arange(lo[0], hi[0] + step, step):
        yield LineString([(x, lo[1]), (x, hi[1])])
    for y in np.arange(lo[1], hi[1] + step, step):
        yield LineString([(lo[0], y), (hi[0], y)])


def classify(polygons, road, pavement, walls):
    points = shapely.point_on_surface(polygons)
    labels = np.zeros(len(points), dtype=np.uint32)
    for i, g in ((3, walls), (2, pavement), (1, road)):
        shapely.prepare(g)
        labels[shapely.covers(g, points)] = i
    return labels


def triangulate(domain, road, pavement, walls, built):
    # The outer 4 m apron is an adapter ring. Its inner boundary is the full
    # serialized accepted edge sequence; no GEOS grid rounding touches it.
    outer = shapely.set_precision(domain.union(OUTSIDE_SEAM).difference(OUTSIDE_SEAM), PRECISION)
    outline = [shapely.intersection(shapely.boundary(g), outer, grid_size=PRECISION)
               for g in (road, pavement, walls)]
    dense = shapely.set_precision(road.buffer(2).intersection(outer), PRECISION)
    regular = shapely.intersection(list(grid_lines(outer.bounds, 5)), outer, grid_size=PRECISION)
    detail = shapely.intersection(list(grid_lines(dense.bounds, 2.5)), dense, grid_size=PRECISION)
    linework = shapely.union_all([outer.boundary, *outline, *regular, *detail], grid_size=PRECISION)
    cells = shapely.get_parts(shapely.polygonize(shapely.get_parts(linework)))
    shapely.prepare(outer)
    cells = cells[shapely.covers(outer, shapely.point_on_surface(cells))]
    labels = classify(cells, road, pavement, walls)
    outside, owner = shapely.get_parts(shapely.constrained_delaunay_triangles(cells), return_index=True)
    spec = list(zip(outside, labels[owner]))
    outside_xy = np.unique(shapely.get_coordinates(outside), axis=0)
    interface = outside_xy[shapely.covers(OUTSIDE_SEAM.boundary, shapely.points(outside_xy))]
    interface = np.unique(np.vstack([interface, np.asarray(OUTSIDE_SEAM.exterior.coords)[:-1]]), axis=0)
    inner = np.unique(built[:, :2], axis=0)
    inner = inner[shapely.covers(FOOTPRINT.boundary, shapely.points(inner))]
    apron = Polygon(closed_ring(interface, OUTSIDE_SEAM), [closed_ring(inner, FOOTPRINT)[::-1]])
    if not apron.is_valid or abs(apron.area - (OUTSIDE_SEAM.area - FOOTPRINT.area)) > 1e-8:
        raise ValueError(f"invalid accepted-slice interface {shapely.is_valid_reason(apron)} area={apron.area}")
    ring = shapely.get_parts(shapely.constrained_delaunay_triangles(apron))
    spec.extend(zip(ring, classify(ring, road, pavement, walls)))
    all_triangles, labels = zip(*spec)
    polys = np.asarray(all_triangles)
    xy_faces = shapely.get_coordinates(polys).reshape(-1, 4, 2)[:, :3]
    xy, inverse = np.unique(xy_faces.reshape(-1, 2), axis=0, return_inverse=True)
    tri = inverse.reshape(-1, 3)
    cross = codec.crosses(np.column_stack([xy[:, 0], np.zeros(len(xy)), xy[:, 1]])[tri])[:, 1]
    if np.any(cross == 0):
        raise ValueError("degenerate constrained terrain face")
    tri[cross < 0, 1:] = tri[cross < 0, 1:][:, ::-1]
    full = outer.union(OUTSIDE_SEAM)
    drawn = shapely.union_all(polys)
    missing = full.difference(FOOTPRINT).difference(drawn).area
    overlap = max(0., float(shapely.area(polys).sum()) - drawn.area)
    if max(missing, overlap) > 1e-6:
        raise ValueError(f"uncovered or overlapping arrangement: {missing}, {overlap}")
    return xy, tri, np.asarray(labels, dtype=np.uint32), full, {
        "uncovered_m2": missing, "overlap_m2": overlap, "domain_area_m2": full.area,
        "outer_arrangement_cells": len(cells), "adapter_faces": len(ring), "grid_m": PRECISION,
    }


def height_at_segments(xy, terrain_edges):
    lines = shapely.linestrings(terrain_edges[:, :, :2])
    ids = STRtree(lines).nearest(shapely.points(xy))
    aa, bb = terrain_edges[ids].transpose(1, 0, 2)
    dv = bb[:, :2] - aa[:, :2]
    fraction = np.clip(np.sum((xy - aa[:, :2]) * dv, axis=1) / np.sum(dv**2, axis=1), 0, 1)
    return aa[:, 2] + fraction * (bb[:, 2] - aa[:, 2]), ids


def wall_segments(ds, bounds, domain):
    edges, owners, polys = [], [], []
    for fid, g, _ in rows(ds, "MU_DIV_MU_DIV_SUP", bounds):
        for poly in shapely.get_parts(g):
            flat = local(shapely.force_2d(poly))
            if not flat.intersects(domain):
                continue
            polys.append(shapely.make_valid(flat) if not flat.is_valid else flat)
            for ring in shapely.get_rings(poly):
                a = shapely.get_coordinates(ring, include_z=True)
                a[:, :2] = as_local(a[:, :2])
                a[:, 2] -= ORIGIN[2]
                for p, q in zip(a, a[1:]):
                    if np.linalg.norm(q[:2] - p[:2]) > .01 and min(p[2], q[2]) > -140:
                        edges.append([p, q])
                        owners.append(fid)
    return shapely.union_all(polys), np.asarray(edges), np.asarray(owners)


def wall_faces(vertices, tri, labels, rings, owners, domain):
    edge_map = edges_for(tri)
    seam = [(i, edge) for refs in edge_map.values() if len(refs) == 2 and
            {int(labels[i]) for i, _ in refs} == {0, 3} for i, edge in refs if labels[i] == 3]
    verts = np.array(sorted({v for _, edge in seam for v in edge}))
    xy = vertices[:, [0, 2]]
    crest, idx = height_at_segments(xy[verts], rings)
    match = shapely.distance(shapely.points(xy[verts]), shapely.linestrings(rings[idx, :, :2]))
    deltas = crest - vertices[verts, 1]
    keep = ((match < .06) & (deltas > .45) & (deltas < 18)
            & (shapely.distance(shapely.points(xy[verts]), FOOTPRINT) > 4)
            & (shapely.distance(shapely.points(xy[verts]), domain.boundary) > .05))
    protected = set(np.unique(tri[(labels == 1) | (labels == 2)]))
    heights_by_vertex = {v: (z, int(owners[i])) for v, z, i in zip(verts[keep], crest[keep], idx[keep])
                         if v not in protected}
    # Require a run on the original ring. Isolated boundary observations
    # cannot prove a retaining face and would create artificial spikes.
    joined = {v for _, edge in seam if all(v in heights_by_vertex for v in edge) for v in edge}
    duplicate = {v: len(vertices) + i for i, v in enumerate(sorted(joined))}
    extra = [np.array([xy[v, 0], heights_by_vertex[v][0], xy[v, 1]]) for v in duplicate]
    ground = tri.copy()
    for i in np.flatnonzero(labels == 3):
        ground[i] = [duplicate.get(v, v) for v in ground[i]]
    additional, retained = [], defaultdict(float)
    for _, (a, b) in seam:
        ah, bh = duplicate.get(a, a), duplicate.get(b, b)
        for t in ((a, b, ah), (b, bh, ah)):
            if len(set(t)) == 3:
                additional.append(t)
        if a in joined and b in joined:
            retained[heights_by_vertex[a][1]] += float(np.linalg.norm(xy[b] - xy[a]))
    result = np.vstack([vertices, np.asarray(extra).reshape(-1, 3)])
    return result, ground, np.asarray(additional, dtype=np.int64).reshape(-1, 3), dict(retained)


def safety_boundary(vertices, ground):
    # The finite review area ends at a clearly colored safety edge. It
    # follows the authored terrain and is outside the named through route.
    outer = [e for e in border_edges(vertices, ground)
             if not FOOTPRINT.boundary.covers(LineString(vertices[list(e)][:, [0, 2]]))]
    base = sorted({v for edge in outer for v in edge})
    top = {v: len(vertices) + i for i, v in enumerate(base)}
    added = vertices[base].copy()
    added[:, 1] += 1.15
    walls = [(b, a, top[a]) for a, b in outer] + [(b, top[a], top[b]) for a, b in outer]
    return np.vstack([vertices, added]), np.asarray(walls), sum(
        float(np.linalg.norm(vertices[a, [0, 2]] - vertices[b, [0, 2]])) for a, b in outer)


def centroid_slopes(line, sample, mesh_sample, step=5):
    distances = np.linspace(0, line.length, 1 + int(np.ceil(line.length / step)))
    pts = shapely.get_coordinates(shapely.line_interpolate_point(line, distances))
    a, b = sample(pts), mesh_sample(pts)
    grade = np.diff(b) / np.diff(distances)
    rows = [{"chainage_m": float(distances[i]), "epsg7791": (pts[i] * [1, -1] + ORIGIN[:2]).tolist(),
             "signed_mesh_grade": float(grade[i]), "signed_dtm_grade": float((a[i+1]-a[i])/(distances[i+1]-distances[i]))}
            for i in np.flatnonzero(abs(grade) > .22)]
    return dict(samples=len(pts), p95_absolute_grade=float(np.percentile(abs(grade), 95)),
                max_absolute_grade=float(np.max(abs(grade))), max_mesh_dtm_difference_m=float(np.max(abs(b-a))),
                rise_m=float(b[-1]-b[0]), steep_intervals=rows)


def render(out, vertices, faces, label, texture_detail=False):
    scene = trimesh.Scene()
    styles = (*CLASSES, "planted", "mura_road", "mura_paving", "mura_stone", "hill_cobbles", "hill_cut")
    for i, name in enumerate(styles):
        tris = faces[label == i]
        if len(tris):
            used, indices = np.unique(tris, return_inverse=True)
            base = {"planted": "unclassified", "mura_road": "road",
                    "mura_paving": "pedestrian", "mura_stone": "wall_evidence", "hill_cobbles": "road",
                    "hill_cut": "wall_evidence"}.get(name, name)
            mat = street.material(base) if base != "boundary" else trimesh.visual.material.PBRMaterial(
                name=name, baseColorFactor=(.44, .31, .12, 1.), roughnessFactor=.9, doubleSided=True)
            vert = vertices[used]
            uv = None
            texture = {"road": ("asphalt", 3.2), "pedestrian": ("setts", 2.4),
                       "wall_evidence": ("masonry", 3.8)}.get(name) if texture_detail else None
            texture = {"planted": ("grass", 8.), "mura_road": ("asphalt", 3.2),
                       "mura_paving": ("setts", 2.4), "mura_stone": ("masonry", 3.8),
                       "hill_cobbles": ("cobbles", 2.15), "hill_cut": ("rubble", 3.2)}.get(name, texture)
            if texture:
                mat.name = name
                kind, span = texture
                # Integer factors are interpreted as byte values by trimesh.
                # Keep the reviewed materials outside the restored Mura zone.
                mat.baseColorFactor = (1., 1., 1., 1.) if i >= len(CLASSES) else (1, 1, 1, 1)
                mat.baseColorTexture = material_tile(kind)
                if base == "wall_evidence":
                    # Preserve a metric vertical coordinate on retaining
                    # faces and give flat wall tops ordinary planar UVs.
                    vert = vertices[tris].reshape(-1, 3)
                    indices = np.arange(len(vert))
                    normal = np.abs(codec.crosses(vertices[tris]))
                    xyz = vert.reshape(-1, 3, 3)
                    u = np.where((normal[:, 0] > normal[:, 2])[:, None], xyz[:, :, 2], xyz[:, :, 0])
                    v = np.where((normal[:, 1] > np.maximum(normal[:, 0], normal[:, 2]))[:, None],
                                 xyz[:, :, 2], xyz[:, :, 1])
                    uv = np.column_stack([u.ravel(), v.ravel()]) / span
                else:
                    uv = vert[:, [0, 2]] / span
            mesh = trimesh.Trimesh(vertices=vert, faces=indices.reshape(-1, 3), process=False,
                                   visual=trimesh.visual.TextureVisuals(uv=uv, material=mat))
            scene.add_geometry(mesh, node_name=name, geom_name=name)
    out.write_bytes(trimesh.exchange.gltf.export_glb(scene))


def pack(out, name, v, f, labels, ground_count, *, street_labels=None, texture_detail=False):
    out.mkdir()
    raw = write_mesh(ORIGIN, v, np.column_stack([f, np.zeros(len(f), dtype=np.uint32), labels]), 2)
    file = out / "mesh.brmesh"
    file.write_bytes(raw)
    actual_v, actual_f = mesh_arrays(decode(raw))
    ground = actual_v[actual_f[:ground_count, :3]]
    normals = codec.crosses(actual_v[actual_f[:, :3]])
    if (np.any(normals[:ground_count, 1] <= 0) or np.any(normals[ground_count:, 1] != 0)):
        raise ValueError(f"{name} serialized winding")
    dependent = codec.crosses(codec.quantized(actual_v)[actual_f[:, :3]])
    bad = np.count_nonzero((np.linalg.norm(dependent, axis=1) < codec.MIN_CROSS)
                           | (dependent[:, 1] < 0))
    probes = ground.mean(1).astype("<f4")
    (out / "ground-probes.f32").write_bytes(probes.tobytes())
    render(out / "street-material-preview.glb", actual_v, actual_f[:, :3],
           labels if street_labels is None else street_labels, texture_detail)
    return {"id": name, "triangle_count": len(f), "vertex_count": len(v), "ground_count": ground_count,
            "payload_bytes": file.stat().st_size, "payload_sha256": digest(file),
            "street_sha256": digest(out / "street-material-preview.glb"),
            "probe_sha256": digest(out / "ground-probes.f32"), "probe_count": len(probes),
            "conservative_codec_bad_faces": int(bad)}


def build(args):
    a = args.audit
    audit = json.loads((a / "source-audit.json").read_bytes())
    if audit["dbgt_member_sha256"] != DBGT or digest(args.dbgt) != DBGT:
        raise ValueError("source DBGT identity")
    features = json.loads((a / "route.geojson").read_bytes())["features"]
    domain_source = shape(json.loads((a / "domain.geojson").read_bytes()))
    domain = local(domain_source)
    primary = [local(shape(f["geometry"])) for f in features if f["properties"]["role"] == "primary"]
    ds = ogr.Open(str(args.dbgt))
    road_source, repairs = road_surface(ds, domain_source, "AC_VEI")
    pavement_source, ped_repairs = road_surface(ds, domain_source, "AC_PED")
    road = shapely.set_precision(local(road_source).intersection(domain.union(OUTSIDE_SEAM.buffer(14))), PRECISION)
    pavement = shapely.set_precision(local(pavement_source).union(heights.station_forecourt()), PRECISION)
    walls, rings, owners = wall_segments(ds, domain_source.bounds, domain)
    wall_polys = shapely.set_precision(walls, PRECISION)
    scarps = [local(shapely.force_2d(g)) for _, g, _ in rows(ds, "SCARPT_SCARPT_SUP_L", domain_source.bounds)]
    barriers = shapely.union_all([wall_polys, *scarps])
    print("Source footprint and survey geometry loaded", flush=True)
    accepted_raw = (args.accepted / "mesh.brmesh").read_bytes()
    if digest(args.accepted / "mesh.brmesh") != ACCEPTED:
        raise ValueError("accepted terrain payload identity changed")
    accepted = json.loads((args.accepted / "manifest.json").read_bytes())
    av, af = mesh_arrays(decode(accepted_raw))
    ag = af[:accepted["native_probe_count"]]
    ae = np.asarray(border_edges(av, ag))
    accepted_boundary = av[ae][:, :, [0, 2, 1]]
    accepted_boundary = accepted_boundary[np.all(shapely.covers(
        FOOTPRINT.boundary, shapely.points(accepted_boundary[:, :, :2].reshape(-1, 2))).reshape(-1, 2), axis=1)]
    xy, tri, labels, domain, coverage = triangulate(domain, road, pavement, wall_polys,
                                                   accepted_boundary.reshape(-1, 3))
    print("Canonical planar floor", len(tri), "triangles", flush=True)
    sample = load_dtm(args.dtm, domain_source.buffer(15).bounds)
    fit_domain = domain.buffer(1).envelope
    foot = road.intersection(domain.buffer(6))
    axes = heights.survey_axes(ds, domain_source.bounds, domain.buffer(-5), foot, sample)
    field, info = heights.fit(foot, fit_domain, sample, axes)
    road_vertices = np.unique(tri[labels == 1])
    h = heights.height_field(xy, road_vertices, road, barriers, sample, field)
    viale_carriageway = heights.viale_carriageway(primary[0], xy, h, sample)
    station_apron = heights.station_apron(ds, xy, h, sample, road, road_vertices)
    distance = shapely.distance(shapely.points(xy), FOOTPRINT)
    close = distance < 8
    accepted_y, _ = height_at_segments(xy[close], accepted_boundary)
    h[close] += (accepted_y - h[close]) * heights.smooth((8-distance[close]) / 8)
    vertices = np.column_stack([xy[:, 0], h, xy[:, 1]])
    before_walls = tri.copy()
    vertices, tri, wall, retained = wall_faces(vertices, tri, labels, rings, owners, domain)
    vertices, fence, fence_length = safety_boundary(vertices, before_walls)
    print("Canonical height field and survey walls assigned", flush=True)
    seam = {tuple(sorted(map(tuple, av[e]))) for e in ae if np.all(
        shapely.covers(FOOTPRINT.boundary, shapely.points(av[e][:, [0, 2]])))}
    adapter = {tuple(sorted(map(tuple, vertices[list(e)].astype("f4").astype(float)))) for e in border_edges(vertices, before_walls)
               if FOOTPRINT.boundary.covers(LineString(vertices[list(e)][:, [0, 2]]))}
    if seam != adapter:
        raise ValueError(f"accepted border mismatch ({len(seam - adapter)} old, {len(adapter - seam)} new)")
    all_f = np.vstack([tri, wall, fence])
    all_labels = np.r_[labels, np.repeat(3, len(wall)), np.repeat(4, len(fence))]
    keys = np.floor(vertices[all_f].mean(1)[:, [0, 2]] / CELL).astype(int)
    # Keep the apron in a smaller codec AABB. The pinned seam includes two
    # vertices only 0.1 mm apart, which a full-size tile can quantize together.
    apron = np.zeros(len(all_f), dtype=bool)
    apron[len(tri) - coverage["adapter_faces"]:len(tri)] = True
    chunks = sorted(set(map(tuple, keys[~apron])))
    args.output.mkdir(parents=True, exist_ok=False)
    parts = []
    for x, z in chunks:
        sub = np.all(keys == [x, z], axis=1) & ~apron
        face = all_f[sub]
        used, ids = np.unique(face, return_inverse=True)
        name = f"ground-{x:+d}-{z:+d}"
        parts.append(pack(args.output / name, name, vertices[used], ids.reshape(-1, 3), all_labels[sub],
                          int(sub[:len(tri)].sum())))
    used, ids = np.unique(all_f[apron], return_inverse=True)
    parts.append(pack(args.output / "colle-aperto-apron", "colle-aperto-apron", vertices[used],
                      ids.reshape(-1, 3), all_labels[apron], int(apron.sum())))
    if any(part["conservative_codec_bad_faces"] for part in parts):
        raise ValueError("corridor part contains faces below the Jolt codec margin")
    shutil.copytree(args.accepted, args.output / "colle-aperto",
                    ignore=shutil.ignore_patterns("*.csv", "*.geojson", "geography.json", "geometry.json"))
    parts.append({"id": "colle-aperto", **{k: accepted[k] for k in (
        "triangle_count", "vertex_count", "payload_bytes", "payload_sha256", "street_sha256", "probe_sha256", "probe_count")},
                  "ground_count": accepted["native_probe_count"], "conservative_codec_bad_faces": 0})
    all_vertices = np.vstack([vertices, av]).astype("f4").astype(float)
    all_ground = np.vstack([tri, ag[:, :3]+len(vertices)])
    encoded_sampler = ground_sampler(all_vertices, all_ground)
    profile = {}
    exceptions = {}
    for f in features:
        name = f["properties"]["name"]
        line = local(shape(f["geometry"]))
        profile[name] = centroid_slopes(line, sample, encoded_sampler)
        exceptions[name] = profile[name].pop("steep_intervals")
    guide = primary[0].interpolate(3)
    p0 = np.asarray(primary[0].coords[0])
    direction = np.asarray(guide.coords[0]) - p0
    direction /= np.linalg.norm(direction)
    spawn = np.r_[p0, direction].tolist()
    start = np.floor(p0/CELL).astype(int)
    start_id = f"ground-{start[0]:+d}-{start[1]:+d}"
    report = {"scope": KIND, "source_audit_sha256": digest(a / "source-audit.json"),
              "source_axes_sha256": digest(a / "route.geojson"), "geometry": coverage, "height_fit": info,
              "profile": profile, "steep_longitudinal_intervals": exceptions, "station_spawn": spawn,
              "station_apron": station_apron,
              "viale_carriageway": viale_carriageway,
              "viale_axes_reconstructed_from_municipal_dtm": list(heights.VIALE_DTM_CONTROLS),
              "accepted_edge_count_matched_in_xyz": len(seam), "accepted_payload_sha256": ACCEPTED,
              "retaining_face_length_by_original_fid_m": retained, "simulation_boundary_length_m": fence_length,
              "road_repairs": repairs, "pedestrian_repairs": ped_repairs, "parts": len(parts),
              "production_admitted": False, "geographic_accuracy_verified": False}
    write_json(args.output / "geography.json", report)
    shutil.copyfile(a / "route.geojson", args.output / "route.geojson")
    write_json(args.output / "manifest.json", {"kind": KIND, "production_admitted": False,
        "geographic_accuracy_verified": False, "origin_east_north_height": list(ORIGIN),
        "source_member_sha256": DBGT, "source_ground_sha256": ACCEPTED, "vertical_datum_verified": False,
        "spawn": spawn, "start_part": start_id, "parts": parts, "geography_sha256": digest(args.output / "geography.json")})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("audit", "dbgt", "dtm", "accepted", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    ogr.UseExceptions()
    build(parser.parse_args())


if __name__ == "__main__":
    main()

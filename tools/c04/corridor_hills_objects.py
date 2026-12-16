# SPDX-License-Identifier: GPL-3.0-only
"""Surveyed walls, buildings and planting along Bergamo's western hill roads."""

import xml.etree.ElementTree as ET

import numpy as np
from osgeo import osr
import shapely
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree
import trimesh

from geo.br01_buildings import building_extrusion, shell
from tools.c04 import aerial_inspection as aerial
from tools.c04.corridor_departure import facade_windows
from tools.c04.corridor_ground import local
from tools.c04.corridor_mura_objects import levels, one_level, quad, xyz
from tools.c04.corridor_mura_panorama import distant_volume, source_bounds
from tools.c04.corridor_sources import ORIGIN, rows
from tools.c04.corridor_viale_objects import drape_paint, panel, surface, wall_lantern
from tools.c04.integrated_terrain import mesh_arrays

POWDER_HOUSE = 23440
CARAVAGGIO = {16346, 18250}
SAN_ROCCO = {5571, 3347, 16481, 19732, 860}
SAN_VIGILIO = {15029, 20657, 22552, 3344}
UPPER_STATION = 10507
HERITAGE = {POWDER_HOUSE, UPPER_STATION} | CARAVAGGIO | SAN_ROCCO | SAN_VIGILIO


def west_reference(path):
    raw = ET.parse(path).getroot()
    reference = osr.SpatialReference()
    reference.ImportFromEPSG(4326)
    reference.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    projected = osr.SpatialReference()
    projected.ImportFromEPSG(7791)
    projected.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    transform = osr.CoordinateTransformation(reference, projected)
    nodes = {n.attrib["id"]: (float(n.attrib["lon"]), float(n.attrib["lat"])) for n in raw.findall("node")}
    features = []
    for row in raw.findall("way"):
        tags = {t.attrib["k"]: t.attrib["v"] for t in row.findall("tag")}
        if not (tags.get("barrier") in {"wall", "retaining_wall", "guard_rail"} or
                tags.get("railway") == "funicular" or tags.get("surface") == "unhewn_cobblestone"):
            continue
        members = [n.attrib["ref"] for n in row.findall("nd")]
        if len(members) < 2 or not all(n in nodes for n in members):
            continue
        xy = transform.TransformPoints([nodes[n] for n in members])
        features.append((int(row.attrib["id"]), local(LineString([n[:2] for n in xy])), tags))
    return features


def front(poly, axis):
    ring = np.asarray(poly.exterior.coords)[:, :2]
    edges = np.diff(ring, axis=0)
    span = np.linalg.norm(edges, axis=1)
    mids = (ring[1:] + ring[:-1])/2.
    distance = shapely.distance(shapely.points(mids), axis)
    i = np.argmin(np.where(span > max(1.7, span.max()*.22), distance, np.inf))
    tangent = edges[i]/span[i]
    outward = tangent[::-1]*[1., -1.]
    if poly.covers(Point(mids[i]+outward*.2)):
        outward *= -1
    return mids[i], tangent, outward, span[i]


def frontage(fid, poly, axis, eaves, base, groups):
    center, t, n, width = front(poly, axis)

    def add(kind, w, h, depth, x, y, d):
        groups[kind].append(panel(center, t, n, (w,h,depth), (x,y,d)))

    if fid == POWDER_HOUSE:
        ring = np.asarray(poly.minimum_rotated_rectangle.exterior.coords)[:4, :2]
        crest = ring.mean(axis=0)
        roof = np.vstack([xyz(ring, eaves-.25), xyz(crest[None,:], eaves+2.35)])
        groups["gate_stone"].append(surface(roof, [(0,1,4),(1,2,4),(2,3,4),(3,0,4)]))
        add("stone_trim", 1.65, 2.82, .18, 0, base+1.39, .07)
        add("vault", 1.29, 2.43, .12, 0, base+1.20, .17)
        add("stone_trim", .56, .48, .16, 0, base+3.15, .12)
        return
    if fid in {16346, 5571, 15029, UPPER_STATION}:
        chapel = fid == 16346
        door = min(width*.33, 2.38 if fid == UPPER_STATION else 1.53)
        add("stone_base", width*.98, 1.02 if chapel else .52, .11, 0., base+.42, .04)
        add("stone_trim", door+.28, 2.48, .18, 0, base+1.23, .10)
        add("vault", door, 2.25, .13, 0, base+1.10, .22)
        add("stone_trim", width*.90, .15, .32, 0, base+2.54, .12)
        for u in (-width*.33, width*.33):
            add("stone_trim", .60 if chapel else .98, 1.32, .16, u, base+1.68, .10)
            add("glazing", .42 if chapel else .76, 1.08, .10, u, base+1.68, .22)
        if chapel:
            # The documented steps and single lintel identify the roadside chapel.
            for step in range(6):
                height = .145 * (6-step)
                add("gate_stone", width*.83, height, .24, 0., base-.87+height/2., .20+step*.205)
        elif fid in {5571, 15029}:
            add("stone_trim", width*.96,.22,.38,0.,eaves-.39,.12)
            for u in (-width*.44,width*.44):
                add("stone_trim",.35,max(.4,eaves-base-.68),.23,u,(eaves+base)/2.,.12)
        else:
            add("canopy", width*.87, .15, 1.27, 0., base+2.81,.58)
            add("station_plaster", width*.68, .37, .1, 0., base+3.21,.13)
            wall_lantern(groups,center,t,n,width*.31,base+2.73,.27)


def belfry(poly, shaft_top, roof_height, groups):
    rect = np.asarray(poly.minimum_rotated_rectangle.exterior.coords)[:4,:2]
    center = rect.mean(axis=0)
    t, n = rect[1]-rect[0], rect[3]-rect[0]
    w, d = np.linalg.norm(t), np.linalg.norm(n)
    t, n = t/w, n/d
    open_height = roof_height-shaft_top
    for x,z in ((-.37,-.37),(-.37,.37),(.37,-.37),(.37,.37)):
        groups["station_plaster"].append(panel(center,t,n,(.26,open_height,.26),(x*w,shaft_top+open_height/2.,z*d)))
    groups["stone_trim"].append(panel(center,t,n,(w+.13,.19,d+.13),(0.,roof_height,0.)))
    peak = np.vstack([xyz(rect,roof_height+.10), xyz(center[None,:],roof_height+.87)])
    groups["terracotta"].append(surface(peak,[(0,1,4),(1,2,4),(2,3,4),(3,0,4)]))


def build_volumes(ds, area, axis, road, dtm, ground, groups, colliders, *, exclude=()):
    surfaces, footprints, fids, solid_fids = [], [], [], []
    for fid, source, attrs in rows(ds, "UN_VOL", source_bounds(area.bounds)):
        if fid in exclude:
            continue
        flat = local(shapely.make_valid(shapely.force_2d(source)))
        if (not area.covers(flat.representative_point()) or flat.area < (2.1 if fid in HERITAGE else 7.)
                or flat.intersection(road).area > max(2.8, .14*flat.area)):
            continue
        try:
            h, relative = building_extrusion(attrs)
            volumes = [shell(aerial.polygon([shapely.get_coordinates(ring, include_z=True).tolist()
                                             for ring in shapely.get_rings(poly)]), ORIGIN, h, relative)
                       for poly in shapely.get_parts(source)]
        except ValueError:
            continue
        clear = flat.distance(axis) < 41. and flat.intersection(road).area < .07
        for volume in volumes:
            v, f = mesh_arrays(volume)
            tri = f[:, :3]
            roof = trimesh.triangles.cross(v[tri])[:, 1] > 1e-6
            sides = tri[~roof]
            # Sink each surveyed wall base through the terrain along the slope.
            bottom = np.unique(sides[::2, :2])
            top = np.setdiff1d(np.arange(len(v)),bottom)
            eaves = float(np.median(v[top,1]))
            shaft_top = eaves - 1.68 if fid == 18250 else eaves
            v[top,1] = shaft_top
            v[bottom, 1] = np.minimum(v[bottom, 1], levels(ground, dtm, v[bottom][:, [0,2]])-.07)
            v[bottom,1] = np.minimum(v[bottom,1],shaft_top-.17)
            masonry = "gate_stone" if fid == POWDER_HOUSE else (
                "station_plaster" if fid in HERITAGE else ("plaster","pale_plaster","warm_plaster","stone_base")[fid%4])
            groups[masonry].append(surface(v, sides))
            cap = "gate_stone" if fid == POWDER_HOUSE else "terracotta"
            groups[cap].append(surface(v,tri[roof]))
            poly = max((x for x in shapely.get_parts(flat) if x.geom_type == "Polygon"), key=lambda x:x.area)
            plan = shapely.simplify(poly, .78, preserve_topology=True)
            pitched = (fid != POWDER_HOUSE and len(volumes) == 1 and len(plan.exterior.coords) == 5
                       and not len(plan.interiors) and (11. if fid in HERITAGE else 37.) < plan.area < 555.)
            if pitched:
                _, tiles = distant_volume(shapely.orient_polygons(plan, exterior_cw=True), eaves+.045, eaves-1., True)
                if tiles.bounds[1, 1] > eaves+.2:
                    groups["terracotta"].append(tiles)
            if fid == 18250:
                belfry(poly,shaft_top,eaves,groups)
            elif fid in HERITAGE:
                center, _, _, _ = front(poly, axis)
                b = one_level(ground,dtm,center)
                frontage(fid,poly,axis,eaves,b,groups)
            else:
                surfaces.append((fid, v, sides))
            if clear:
                colliders.append(surface(v, sides))
        fids.append(fid)
        footprints.append(flat)
        if clear:
            solid_fids.append(fid)
    occupied = shapely.union_all(footprints)
    shapely.prepare(occupied)
    for fid, vertices, faces in surfaces:
        facade_windows(groups,vertices,faces,axis,occupied)
        if fid % 6 != 0:
            continue
        # A shallow sill course and restrained corner trim on selected villas.
        for edge in faces[::2]:
            a, b = vertices[edge[:2]]
            p, q = a[[0,2]], b[[0,2]]
            width = np.linalg.norm(q-p)
            if width < 6. or axis.distance(Point((p+q)/2)) > 25.:
                continue
            t = (q-p)/width
            n = t[::-1]*[1.,-1.]
            eaves = vertices[edge[2], 1]
            groups["stone_trim"].append(panel((p+q)/2,t,n,(width,.16,.28),(0,eaves-.36,.0)))
            if fid % 12 == 0:
                outward = n if not occupied.covers(Point((p+q)/2+n*.28)) else -n
                if axis.distance(Point((p+q)/2+outward)) < axis.distance(Point((p+q)/2)):
                    wall_lantern(groups,(p+q)/2,t,outward,-width*.30,float(max(a[1],b[1])+3.15),.19)
    return occupied, {"building_fids": fids, "building_colliders": solid_fids,
                      "heritage_volume_fids": sorted(HERITAGE.intersection(fids))}


def short_segments(geometry, spacing):
    for line in shapely.get_parts(geometry):
        if line.geom_type != "LineString" or line.length < .35:
            continue
        points = shapely.get_coordinates(shapely.segmentize(line, spacing))
        for a,b in zip(points[:-1], points[1:]):
            if np.linalg.norm(b-a) > .19:
                yield np.vstack([a,b])


def wall_section(xy, toward_road, lower, top, width, material, groups, colliders, solid):
    inner = xy + toward_road * (width/2)
    outer = xy - toward_road * (width/2)
    contact = quad(xyz(inner, lower), xyz(inner, top), facing=toward_road)
    groups[material].append(contact)
    groups[material].append(quad(xyz(outer, lower), xyz(outer, top), facing=-toward_road))
    groups["stone_trim"].append(quad(xyz(inner,top),xyz(outer,top)))
    if solid:
        colliders.append(contact)


def roadside_walls(ds, area, axis, road, dtm, ground, references, groups, colliders):
    marked, delivered = [], {}
    margin = road.buffer(.37)
    for fid, g, tags in references:
        barrier = tags.get("barrier")
        if barrier not in {"wall", "retaining_wall", "guard_rail"} or not area.intersects(g):
            continue
        total = 0.
        for xy in short_segments(g.intersection(area), 2.6):
            axis_wall = LineString(xy)
            if margin.intersects(axis_wall):
                continue
            mid = xy.mean(axis=0)
            length = axis_wall.length
            normal = (xy[1]-xy[0])[::-1]*[1.,-1.]/length
            if road.distance(Point(mid+normal*.6)) > road.distance(Point(mid-normal*.6)):
                normal *= -1
            inside = levels(ground,dtm,xy+normal*.56)
            outside = levels(ground,dtm,xy-normal*1.05)
            if not np.isfinite(np.r_[inside,outside]).all():
                continue
            lower = np.minimum(inside,outside)-.24
            high = np.maximum(inside,outside) + (.17 if barrier == "retaining_wall" else .89)
            solid = axis.distance(Point(mid)) < 22. and road.distance(Point(mid)) < 13.
            if barrier == "guard_rail":
                rail = panel(mid, (xy[1]-xy[0])/length, normal, (length,.24,.14), (0,float(inside.mean()+.67),0))
                groups["lamp"].append(rail)
                groups["lamp"].append(panel(mid,(xy[1]-xy[0])/length,normal,(.065,.89,.075),(0,float(inside.mean()+.4),0)))
                if solid:
                    colliders.append(rail)
            else:
                wall_section(xy, normal, lower, high, .36 if barrier == "wall" else .53,
                             "bastion_masonry", groups, colliders, solid)
            total += length
            marked.append(axis_wall)
        if total:
            delivered[fid] = total

    # Regional footprints give the stone faces of the larger walls, including
    # the outer slopes of the castle. Use their measured crest elevations.
    surveyed = {}
    for fid, g, _ in rows(ds,"MU_DIV_MU_DIV_SUP",source_bounds(area.bounds)):
        footprint = local(shapely.make_valid(shapely.force_2d(g)))
        if not area.intersects(footprint):
            continue
        total = 0.
        for poly in shapely.get_parts(g):
            for ring in shapely.get_rings(poly):
                coords = shapely.get_coordinates(shapely.segmentize(ring, 2.65), include_z=True)
                # GEOS segmentize can omit Z from interpolated coordinates.
                source3d = shapely.get_coordinates(ring, include_z=True)
                arc = np.r_[0.,np.cumsum(np.linalg.norm(np.diff(source3d[:,:2],axis=0),axis=1))]
                sampled = shapely.line_locate_point(LineString(source3d[:,:2]),shapely.points(coords[:,:2]))
                xy = (coords[:,:2]-ORIGIN[:2]) * [1.,-1.]
                crest = np.interp(sampled,arc,source3d[:,2])-ORIGIN[2]
                for p,q,h,k in zip(xy[:-1],xy[1:],crest[:-1],crest[1:]):
                    edge = LineString([p,q])
                    if edge.length < .25 or not area.covers(edge.centroid) or margin.intersects(edge):
                        continue
                    near = (q-p)[::-1]*[1.,-1.]/edge.length
                    if footprint.covers(Point((p+q)*.5+near*.4)):
                        near *= -1
                    pos = np.vstack([p,q])
                    low = levels(ground,dtm,pos+near*1.1)-.13
                    high = np.array([h,k])
                    if not np.isfinite(low).all() or min(high-low) < .26:
                        continue
                    wall_section(pos,near,low,high,.29,"bastion_masonry",groups,colliders,road.distance(edge)<8.)
                    marked.append(edge)
                    total += edge.length
        if total:
            surveyed[fid] = total

    # Show the rocky cut on abrupt upper banks supported by the DTM where a
    # mapped wall is absent. Leave the low road edge at the sampled elevation.
    bank_length = 0.
    marked_union = shapely.union_all(marked)
    occupied = marked_union.buffer(2.)
    limits = area.difference(marked_union.buffer(5.5))
    for xy in short_segments(road.boundary.intersection(limits), 3.2):
        mid = xy.mean(axis=0)
        distance = axis.distance(Point(mid))
        if not 1.65 < distance < 7.1:
            continue
        d = np.linalg.norm(xy[1]-xy[0])
        n = (xy[1]-xy[0])[::-1]*[1.,-1.]/d
        if road.covers(Point(mid+n*.25)):
            n *= -1
        low = levels(ground,dtm,xy-n*.34)-.10
        upper = dtm(xy+n*2.35)
        height = upper-low
        if d < 1.5 or not np.isfinite(height).all() or min(height) < 1.72 or max(height) > 4.5:
            continue
        toward = -n
        contact = quad(xyz(xy+n*.25,low),xyz(xy+n*.72,upper-.12),facing=toward)
        groups["hill_rubble"].append(contact)
        bank_length += d
    return {"mapped_barrier_metres": delivered, "survey_wall_metres": surveyed,
            "inferred_cut_bank_metres": bank_length}, occupied


def plants(ds, area, axis, road, occupied, dtm, ground, groups):
    rng = np.random.default_rng(202612)
    planted = []
    for fid, g, _ in rows(ds,"ALBERO",source_bounds(area.bounds)):
        p = local(shapely.force_2d(g))
        if area.covers(p) and road.distance(p) > .63 and occupied.distance(p) > .60:
            planted.append((fid, np.array(p.coords[0]), p.distance(axis)))
    inventory = {fid for fid, _, _ in planted}
    existing = STRtree(shapely.points(np.array([xy for _,xy,_ in planted]))) if planted else None
    forest_area = area.buffer(165.).intersection(shapely.box(-1000.,-755.,239.,29.))
    for fid, g, _ in rows(ds,"BOSCO",source_bounds(forest_area.bounds)):
        patch = forest_area.intersection(local(shapely.make_valid(shapely.force_2d(g)))).difference(road.buffer(1.45)).difference(occupied.buffer(.64))
        if patch.area < 44.:
            continue
        x0,z0,x1,z1 = patch.bounds
        for spacing,limit in ((8.8,area.buffer(14.)),(16.7,forest_area.difference(area.buffer(14.)))):
            gx,gz = np.meshgrid(np.arange(x0,x1,spacing),np.arange(z0,z1,spacing))
            points = np.column_stack([gx.ravel(),gz.ravel()]) + rng.uniform(-2.2,2.2,(gx.size,2))
            points = points[shapely.covers(patch.intersection(limit),shapely.points(points))]
            for xy in points:
                p = Point(xy)
                if existing is None or not len(existing.query(p,predicate="dwithin",distance=3.0)):
                    planted.append((fid,xy,p.distance(axis)))

    close_crown = trimesh.creation.icosphere(subdivisions=1)
    patch_crown = trimesh.creation.icosphere(subdivisions=0)
    for fid, xy, d in planted:
        y = one_level(ground,dtm,xy) if d < 48. else dtm(xy[None,:])[0]-.9
        if not np.isfinite(y):
            continue
        size = rng.uniform(.68,1.53)
        tall = fid in inventory and fid % 11 == 0
        radius = .89 if tall else (3.4 if d > 65. else 2.04)
        if d < 24.:
            groups["tree_trunk"].append(panel(xy,np.array([1.,0.]),np.array([0.,1.]),
                                             (.19*size,3.8*size,.19*size),(0,y+1.77*size,0)))
        count = 3 if d < 29. and not tall else 1
        for i in range(count):
            crown = (close_crown if d < 24. else patch_crown).copy()
            crown.vertices *= rng.uniform(.85,1.15,crown.vertices.shape)
            crown_y = 4.0 if tall else (3.25 if d > 65. else 1.82)
            crown.apply_scale(np.array([radius,crown_y,radius*.89])*size*(.83 if i else 1.))
            dx,dz = [(0.,0.),(.94,-.77),(-1.08,.46)][i]
            middle_y = 2.82 if d > 65. and not tall else 4.65+i*.23
            crown.apply_translation([xy[0]+dx*size,y+middle_y*size,xy[1]+dz*size])
            groups[("tree_crown","tree_crown_shade","crown_light")[(fid+i)%3] if not tall else "cypress"].append(crown)
    return {"surveyed_tree_count": len(inventory),"woodland_crown_locations": len(planted)-len(inventory)}


def public_realm(ds, area, axis, road, dtm, ground, triangles, groups):
    kerb = 0.
    for _, g, _ in rows(ds,"AC_PED",source_bounds(area.bounds)):
        for poly in shapely.get_parts(local(shapely.make_valid(shapely.force_2d(g)))):
            if poly.geom_type != "Polygon":
                continue
            for xy in short_segments(poly.boundary.intersection(area), 2.5):
                edge = LineString(xy)
                mid = edge.centroid
                if mid.distance(road.boundary) > .19 or mid.distance(axis) > 9.:
                    continue
                n = (xy[1]-xy[0])[::-1]*[1.,-1.]/edge.length
                if not poly.covers(Point(xy.mean(axis=0)+n*.16)):
                    n *= -1
                low = levels(ground,dtm,xy-n*.042)
                high = levels(ground,dtm,xy+n*.18)+.105
                if np.any((high-low < .04) | (high-low > .27)):
                    continue
                groups["stone_trim"].append(quad(xyz(xy,low-.03),xyz(xy,high)))
                groups["stone_trim"].append(quad(xyz(xy,high),xyz(xy+n*.18,high)))
                kerb += edge.length
    # Narrow Cavagnis does not carry a continuous centre line. Dress short
    # junctions only where surveyed pavement actually contains the paint.
    strips = []
    for xy in ([31.2,-238.8],[-628.8,-316.1],[-519.1,-123.9]):
        p = Point(xy)
        if not road.covers(p) or not area.covers(p):
            continue
        edge = shapely.shortest_line(p,road.boundary)
        ray = np.diff(shapely.get_coordinates(edge),axis=0)[0]
        width = np.linalg.norm(ray)
        if not .75 < width < 4.8:
            continue
        n = ray/width
        strip = LineString([np.asarray(xy)+n*.16,np.asarray(xy)+n*(width-.22)]).buffer(.115,cap_style="flat")
        if road.covers(strip) and area.covers(strip):
            strips.append(strip)
    if strips:
        drape_paint(strips,triangles,groups)
    return {"stone_kerb_metres": kerb,"junction_paint_shapes": len(strips)}


def build_streetscape(ds, axis, road, dtm, ground, triangles, protected, references, groups, colliders):
    area = axis.buffer(59.).difference(protected)
    occupied, report = build_volumes(ds,area,axis,road,dtm,ground,groups,colliders)
    report["walls"], edges = roadside_walls(ds,area,axis,road,dtm,ground,references,groups,colliders)
    report["planting"] = plants(ds,area,axis,road,occupied.union(edges),dtm,ground,groups)
    report["public_realm"] = public_realm(ds,area,axis,road,dtm,ground,triangles,groups)
    return report

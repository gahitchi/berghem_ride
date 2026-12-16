# SPDX-License-Identifier: GPL-3.0-only
"""Buildings, public realm and the surveyed wall belts of Viale delle Mura."""
import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter
import shapely
from shapely.geometry import LineString, Point
from shapely.ops import substring
import trimesh

from geo.br01_buildings import building_extrusion, shell
from tools.c04 import aerial_inspection as aerial
from tools.c04.corridor_departure import facade_windows
from tools.c04.corridor_ground import FOOTPRINT, local
from tools.c04.corridor_mura_panorama import distant_volume, source_bounds
from tools.c04.corridor_sources import ORIGIN, rows
from tools.c04.corridor_viale_objects import drape_paint, panel, surface, wall_lantern
from tools.c04.integrated_terrain import mesh_arrays

PALAZZO = {17923, 8353, 19390, 1038, 4144}
ANDREA = {18830, 20080, 19651, 20548, 9723}
BELT_FIDS = {3, 14, 31}
GATE_FID = 42


def xyz(xy, y):
    return np.column_stack([xy[:, 0], np.broadcast_to(y, len(xy)), xy[:, 1]])


def quad(p, q, *, facing=None):
    faces = np.array([(0, 1, 2), (1, 3, 2)])
    if facing is not None and np.cross(p[1]-p[0], q[0]-p[0])[[0,2]] @ facing < 0:
        faces = faces[:, ::-1]
    return surface(np.vstack([p, q]), faces)


def levels(ground, dtm, xy):
    try:
        return ground(np.asarray(xy))
    except ValueError:
        return np.asarray([one_level(ground, dtm, point) for point in xy])


def one_level(ground, dtm, point):
    try:
        return ground(np.asarray(point)[None, :])[0]
    except ValueError:
        return dtm(np.asarray(point)[None, :])[0]


def volume_shells(ds, area, line, inbound, road, ground, dtm, groups, colliders):
    footprints, walls = [], []
    fids, unsupported, collider_fids = [], [], []
    dome = None
    for fid, source, attrs in rows(ds, "UN_VOL", source_bounds(area.bounds)):
        flat = local(shapely.force_2d(source))
        center = flat.representative_point()
        if not area.intersects(flat) or flat.distance(FOOTPRINT) < 6 or flat.distance(inbound) < 46:
            continue
        if shapely.line_locate_point(line, center) < 32 or flat.area < 7:
            continue
        try:
            h, relative = building_extrusion(attrs)
            volumes = [shell(aerial.polygon([shapely.get_coordinates(ring, include_z=True).tolist()
                                             for ring in shapely.get_rings(poly)]), ORIGIN, h, relative)
                       for poly in shapely.get_parts(source)]
        except ValueError:
            unsupported.append(fid)
            continue
        flat = shapely.make_valid(flat)
        clear = road.intersection(flat).area < .035 and flat.distance(line) < 43
        for volume in volumes:
            vertices, faces = mesh_arrays(volume)
            f = faces[:, :3]
            roof = trimesh.triangles.cross(vertices[f])[:, 1] > 1e-6
            points = f[~roof][::2, :2].ravel()
            vertices[points, 1] = np.minimum(vertices[points, 1], levels(ground, dtm, vertices[points][:, [0, 2]]) - .07)
            material = "pale_plaster" if fid in PALAZZO | ANDREA else ("plaster", "pale_plaster", "warm_plaster")[fid % 3]
            groups[material].append(surface(vertices, f[~roof]))
            # Add a tile roof for regular surveyed plans. Large, irregular
            # complexes retain their surveyed volume caps and visible courtyards.
            roof_y = float(np.median(vertices[np.unique(f[roof]), 1]))
            simple = shapely.simplify(flat, .9, preserve_topology=True)
            regular = (len(volumes) == 1 and simple.geom_type == "Polygon" and not len(simple.interiors)
                       and len(simple.exterior.coords) == 5 and 45 < simple.area < 720)
            if regular:
                _, tiles = distant_volume(shapely.orient_polygons(simple, exterior_cw=True), roof_y, roof_y-1, True)
                if float(np.max(tiles.vertices[:, 1])) > roof_y:
                    groups["terracotta"].append(tiles)
            groups["terracotta"].append(surface(vertices, f[roof]))
            walls.append((fid, vertices, f[~roof]))
            if clear:
                colliders.append(surface(vertices, f[~roof]))
            if fid == 18830:
                dome = center, roof_y
        footprints.append(flat)
        fids.append(fid)
        if clear:
            collider_fids.append(fid)
    union = shapely.union_all(footprints)
    shapely.prepare(union)
    for fid, v, f in walls:
        facade_windows(groups, v, f, line, union)
        if fid not in PALAZZO | ANDREA:
            continue
        for row in f[::2]:
            a, b = v[row[:2]]
            direction = b[[0, 2]]-a[[0, 2]]
            width = np.linalg.norm(direction)
            if width < 7:
                continue
            t = direction/width
            n = t[::-1]*[1, -1]
            middle = (a[[0, 2]]+b[[0, 2]])/2
            if union.covers(Point(middle+n*.28)):
                n *= -1
            if union.covers(Point(middle+n*.28)) or line.distance(Point(middle+n)) > line.distance(Point(middle)):
                continue
            base, top = max(a[1],b[1]), v[row[2], 1]
            if top-base < 6:
                continue
            groups["stone_trim"].append(panel(middle, t, n, (width,.26,.23), (0,top-.24,.12)))
            for x in np.linspace(-width*.39, width*.39, max(2, int(width/3.5))):
                groups["stone_trim"].append(panel(middle,t,n,(.43,(top-base)*.58,.24),(x,base+(top-base)*.63,.18)))
    if dome is not None:
        ch, eaves = dome
        axis = np.asarray(ch.coords[0]) + [3.1, -1.6]
        angles = np.arange(24)*np.pi/12
        r = 5.2
        rings = [(r, 0), (r, .85), (r*.94, 2.4), (r*.73, 4.4), (r*.42, 5.6), (.68, 6.05)]
        points = np.vstack([xyz(axis+radius*np.column_stack([np.cos(angles),np.sin(angles)]),
                                eaves+y) for radius, y in rings])
        a = np.arange((len(rings)-1)*len(angles))
        b = a//24*24+(a+1)%24
        groups["copper"].append(surface(points,np.vstack([np.column_stack([a,b,a+24]),np.column_stack([b,b+24,a+24])])))
        cap = trimesh.creation.icosphere(subdivisions=1, radius=.68)
        cap.apply_scale([1, 1.8, 1])
        cap.apply_translation([axis[0], eaves+6.65, axis[1]])
        groups["copper"].append(cap)
    return union, {"building_fids": fids, "building_collider_fids": collider_fids,
                   "unsupported_volume_fids": unsupported, "sant_andrea_dome": dome is not None}


def fortifications(ds, area, line, road, dtm, ground, gate, groups, colliders):
    # Survey wall polygons follow the crest on both sides, including the
    # actual bastion angles and returns. Determine local face exposure from
    # the terrain on each side and keep the mapped openings open.
    totals, parapets = {}, []
    belts = []
    exclusions = road.buffer(.48).union(gate.buffer(.45)).union(FOOTPRINT.buffer(5))
    shapely.prepare(exclusions)
    for fid, geom, _ in rows(ds, "MU_DIV_MU_DIV_SUP", source_bounds(area.bounds)):
        if fid not in BELT_FIDS | {42, 49}:
            continue
        installed = 0.
        for poly in shapely.get_parts(geom):
            footprint = local(shapely.force_2d(poly))
            if not footprint.intersects(area):
                continue
            if fid in BELT_FIDS:
                belts.append(shapely.make_valid(footprint))
            for ring in shapely.get_rings(poly):
                a = shapely.get_coordinates(ring, include_z=True)
                xy = (a[:, :2]-ORIGIN[:2])*[1,-1]
                for i, (p, q) in enumerate(zip(xy, xy[1:])):
                    length = np.linalg.norm(q-p)
                    if length < .15:
                        continue
                    tangent = (q-p)/length
                    n = tangent[::-1]*[1,-1]
                    center = (p+q)/2
                    if footprint.covers(Point(center+n*.13)):
                        n *= -1
                    edge = np.linspace(p, q, max(2, int(np.ceil(length/2.5))+1))
                    crest = np.linspace(a[i, 2]-360, a[i+1, 2]-360, len(edge))
                    outside = dtm(edge+n*2.35)
                    inside = dtm(edge-n*1.35)
                    street = shapely.distance(shapely.points(edge), line)
                    valid = (street < 145) & (crest > -104)
                    walk = np.abs(crest-inside) < 2.75
                    for j in range(len(edge)-1):
                        pair = slice(j,j+2)
                        sub = edge[pair]
                        if not np.all(valid[pair]) or exclusions.intersects(LineString(sub)):
                            continue
                        surveyed = crest[pair]
                        lower = outside[pair]
                        outside_drop = float(np.mean(surveyed-lower))
                        # Use observed wall crest for major vertical faces,
                        # following the actual top edge rather than a road offset.
                        if outside_drop > .85 and np.all(surveyed-lower > .28) and outside_drop < 23:
                            bottom = np.minimum(lower-.60, surveyed-.75)
                            # Batter is estimated. The effective face meets the
                            # slopes without projecting into the carriageway.
                            toe = sub+n*np.clip((surveyed-bottom)[:, None]*.10, .12, 1.45)
                            groups["bastion_masonry"].append(quad(xyz(toe, bottom),xyz(sub,surveyed)))
                            if np.min(street[pair]) < 22:
                                y = levels(ground, dtm, sub+n*.03)
                                colliders.append(quad(xyz(sub,y-.28),xyz(sub,np.maximum(y+.35,surveyed)),facing=n))
                            installed += np.linalg.norm(sub[1]-sub[0])
                        if fid == 14 and np.all(walk[pair]) and np.min(street[pair]) < 32 and outside_drop > .45:
                            parapets.append((sub, n, surveyed))
        if installed:
            totals[str(fid)] = float(installed)
    for edge, n, crest in parapets:
        walkside = edge-n*.26
        y = levels(ground,dtm,walkside)
        low = np.minimum(y-.12,crest)
        top = np.clip(crest, y+.68, y+1.12)
        top = np.maximum(top, low+.5)
        for points, facing in ((edge,n),(walkside,-n)):
            wall = quad(xyz(points,low),xyz(points,top),facing=facing)
            groups["bastion_masonry"].append(wall)
            colliders.append(wall)
        groups["stone_trim"].append(quad(xyz(edge+n*.028,top),xyz(walkside-n*.028,top)))
    # Report the full sets separately because crest lines can have two faces.
    crest = promenade_crest(ds,area,line,shapely.union_all(belts),exclusions,dtm,ground,groups,colliders)
    return {"wall_source_fids": sorted(BELT_FIDS), "masonry_face_lengths_m": totals,
            "parapet_length_m": crest+float(sum(np.linalg.norm(e[1]-e[0]) for e,_,_ in parapets)),
            "promenade_edge_pavement_fids": [307, 1809]}


def promenade_crest(ds, area, line, walls, exclusions, dtm, ground, groups, colliders):
    """Follow the shared wall/pavement edge at the upper pedestrian level."""
    run = 0.
    for fid, geom, _ in rows(ds,"AC_PED",source_bounds(area.bounds)):
        if fid not in (307,1809):
            continue
        pavement = local(shapely.make_valid(shapely.force_2d(geom)))
        for poly in shapely.get_parts(pavement):
            if poly.geom_type != "Polygon":
                continue
            ring = np.asarray(shapely.segmentize(poly.exterior,1.65).coords)
            spans = []
            for index,(a,b) in enumerate(zip(ring,ring[1:])):
                t = b-a
                width = np.linalg.norm(t)
                if width < .12:
                    continue
                n = t[::-1]*[1,-1]/width
                p = (a+b)/2
                if poly.covers(Point(p+.19*n)):
                    n *= -1
                mid = Point(p+.18*n)
                edge = np.vstack([a,b])
                if (walls.distance(mid) > .22 or line.distance(mid)>58
                        or exclusions.intersects(LineString(edge))):
                    continue
                inner = edge-.65*n
                surface_height = np.median([dtm(edge-offset*n) for offset in (.65,1.1,1.55)],axis=0)
                outer = dtm(edge+3.45*n)
                if np.mean(surface_height-outer) < .64:
                    continue
                if line.distance(mid) < 14:
                    road_xy = shapely.get_coordinates(shapely.line_interpolate_point(
                        line,shapely.line_locate_point(line,shapely.points(edge))))
                    road_y = dtm(road_xy)
                    surface_height = np.clip(surface_height,road_y-.76,road_y+.48)
                spans.append((index, edge, n, levels(ground,dtm,inner), outer, surface_height))
            starts = [0, *[i for i in range(1,len(spans)) if spans[i][0]!=spans[i-1][0]+1], len(spans)]
            for begin,end in zip(starts,starts[1:]):
                block = spans[begin:end]
                if not block:
                    continue
                surface_heights = np.array([s[-1] for s in block])
                nodes = np.r_[surface_heights[0,0],(surface_heights[1:,0]+surface_heights[:-1,1])*.5,
                              surface_heights[-1,1]]
                # Remove isolated raster returns across the sheer face. The
                # shared stations produce an unbroken cap on each source run.
                nodes = gaussian_filter1d(median_filter(nodes,size=5,mode="nearest"),1.75,mode="nearest")
                for i,(_,edge,n,walk,outer,_) in enumerate(block):
                    base_level = nodes[i:i+2]
                    top = base_level+.78
                    wall_side = edge+n*.16
                    inner_side = edge-n*.28
                    foot = edge+n*np.clip((base_level-outer)[:,None]*.16,.5,2.1)
                    out = quad(xyz(foot,np.minimum(outer-.55,base_level-.48)),xyz(wall_side,top))
                    in_face = quad(xyz(inner_side,np.minimum(walk-.24,base_level-.32)),xyz(inner_side,top),facing=-n)
                    cap = quad(xyz(inner_side-.032*n,top),xyz(wall_side+.035*n,top))
                    groups["bastion_masonry"].extend([out,in_face])
                    groups["stone_trim"].append(cap)
                    colliders.append(in_face)
                    run += np.linalg.norm(edge[1]-edge[0])
    return run


def san_giacomo(ds, line, ground, dtm, groups, colliders):
    near = line.interpolate(830)
    g = next(local(shapely.force_2d(g)) for fid,g,_ in rows(ds,"MN_MAU_MN_MAU_SUP",
                                                          source_bounds(near.buffer(30).bounds)) if fid==GATE_FID)
    ring = np.asarray(g.minimum_rotated_rectangle.exterior.coords)[:4]
    edges = np.roll(ring,-1,axis=0)-ring
    length = max(np.linalg.norm(edges,axis=1))
    depth = min(np.linalg.norm(edges,axis=1))
    across = edges[np.argmax(np.linalg.norm(edges,axis=1))]/length
    outward = across[::-1]*[1,-1]
    center = ring.mean(axis=0)
    if line.distance(Point(center+outward)) < line.distance(Point(center)):
        outward *= -1
    ends = np.array([-.45,.47])*depth
    spots = [(fid, np.array([p.x-ORIGIN[0], ORIGIN[1]-p.y]), p.z-ORIGIN[2])
             for fid,p,_ in rows(ds,"PT_QUO",source_bounds(near.buffer(33).bounds))
             if fid in (5320,12560)]
    if len(spots) != 2 or not all(np.isfinite(y) for _,_,y in spots):
        raise ValueError("missing San Giacomo approach spot height")
    stations = np.array([(p-center)@outward for _,p,_ in spots])
    elevations = np.array([y for _,_,y in spots])
    slope, datum = np.polyfit(stations,elevations,1)
    bases = datum+ends*slope
    span = min(3.9,length*.37)
    columns = length*.5
    rim = 7.4
    angles = np.linspace(np.pi,0,17)
    arch = np.column_stack([(span/2)*np.cos(angles), 3.34+1.55*np.sin(angles)])
    vault = []
    for z, base in zip(ends,bases):
        front = z > 0
        facemat = "gate_marble" if front else "gate_stone"
        # Segmental arch set into the inner wall and white stone outer face.
        for x in (-(columns+span*.5)/2,(columns+span*.5)/2):
            part = panel(center,across,outward,(columns-span*.5,rim,.79),(x,base+rim*.5-.10,z))
            groups[facemat].append(part)
            colliders.append(part)
        xy = center+z*outward+arch[:,:1]*across
        lower = xyz(xy,base+arch[:,1])
        upper = xyz(xy,base+rim-.10)
        span_faces = [(i,i+1,i+len(arch)) for i in range(len(arch)-1)]
        span_faces += [(i+1,i+len(arch)+1,i+len(arch)) for i in range(len(arch)-1)]
        groups[facemat].append(surface(np.vstack([lower,upper]),span_faces))
        thick = arch*np.array([1.13,1.])
        thick[:,1] += .28*np.sin(angles)
        nose = (.405 if front else -.405)*outward
        annulus = np.vstack([lower+xyz(np.tile(nose,(len(arch),1)),0),
                             xyz(center+z*outward+nose+thick[:,:1]*across,base+thick[:,1])])
        groups["gate_marble"].append(surface(annulus,span_faces))
        vault.append(lower)
        groups["gate_marble"].append(panel(center,across,outward,(length+.24,.32,1.22),(0,base+rim,z)))
        for x in (-5.25,-2.61,2.61,5.25) if front else (-3.05,3.05):
            if abs(x) > columns-.25:
                continue
            for width,h,y in ((.67,5.35,2.85),(.91,.34,5.57),(.89,.37,.31)):
                groups[facemat].append(panel(center,across,outward,(width,h,.42),(x,base+y,z+(.57 if front else -.53))))
        pediment = np.array([[-columns, rim], [columns, rim], [0., rim+1.55]])
        p = center+(z+(.13 if front else -.14))*outward+pediment[:,:1]*across
        groups[facemat].append(surface(xyz(p,base+pediment[:,1]),[(0,1,2)]))
        if front:
            groups["stone_trim"].append(panel(center,across,outward,(1.76,.86,.27),(0,base+6.14,z+.57)))
        else:
            for x in (-2.72,2.72):
                wall_lantern(groups,center+z*outward,across,-outward,x,base+3.66,.68)
    groups["vault"].append(surface(np.vstack(vault),span_faces))
    eave = max(bases)+rim
    roof_xy = np.array([center+x*across+z*outward for x,z in (
        (-columns,ends[0]),(columns,ends[0]),(columns,ends[1]),(-columns,ends[1]),
        (0,ends[0]),(0,ends[1]))])
    groups["terracotta"].append(surface(xyz(roof_xy,[eave]*4+[eave+1.55]*2),
                                         [(0,4,5),(0,5,3),(4,1,2),(4,2,5)]))
    for x in (-columns+.25,columns-.25):
        body = panel(center,across,outward,(.56,rim,depth),(x,eave-rim/2,0))
        groups["gate_stone"].append(body)
        colliders.append(body)
    # The outer threshold and raised approach stand above the bare-earth
    # raster. Span the observed upper deck to the outer surveyed spot.
    inner_join = -8.0
    distances = np.array([inner_join, ends[0], ends[1], max(stations)+.8])
    widths = np.array([span+2.7, span+1.15, span+1.12, span+1.2])
    deck_heights = datum+distances*slope
    inner_xy = center+distances[0]*outward
    deck_heights[0] = one_level(ground,dtm,inner_xy)+.045
    path_left = center+distances[:,None]*outward-.5*widths[:,None]*across
    path_right = center+distances[:,None]*outward+.5*widths[:,None]*across
    for i in range(len(distances)-1):
        pp = slice(i,i+2)
        z = deck_heights[pp]
        groups["stone_trim"].append(quad(xyz(path_left[pp],z),xyz(path_right[pp],z)))
        for side, inward in ((path_left,across),(path_right,-across)):
            edge = side[pp]
            floor = np.minimum(levels(ground,dtm,edge)-.16,z-.18)
            wall = quad(xyz(edge,floor),xyz(edge,z))
            groups["bastion_masonry"].append(wall)
            if i != 1:
                rail = quad(xyz(edge,z),xyz(edge,z+.84),facing=inward)
                groups["gate_stone"].append(rail)
                colliders.append(rail)
    return g, {"masonry_outline_fid": GATE_FID, "modeled_opening_width_m": span,
               "opening_dimensions_measured": False, "terrace_height_asl_m": (bases+360).tolist(),
               "pedestrian_deck_spot_fids": sorted(fid for fid,_,_ in spots),
               "deck_support": "visual beyond the playable carriageway"}


def road_details(line, road, triangles, ground, dtm, groups, colliders):
    strips = []
    for start, end in ((32, 99), (125, 349), (370, 714), (745, 795), (881, 967), (986, 1420), (1473, 1667)):
        strips.extend(substring(line,s,s+2.55).buffer(.052,cap_style="flat") for s in np.arange(start,end-2.55,7.05))
    for s, width in ((116.,5.4),(356.,5.1),(803.,5.8),(1430.,5.5)):
        p = np.asarray(line.interpolate(s).coords[0])
        t = np.asarray(line.interpolate(s+1).coords[0])-p
        t /= np.linalg.norm(t)
        n = t[::-1]*[1,-1]
        strips.extend(LineString(p+d*n+np.array([-1.26,1.26])[:,None]*t).buffer(.19,cap_style="flat")
                      for d in np.arange(-width*.5,width*.5,.73))
    bays = 0
    for start,end,side in ((41,85,-1),(220,258,-1),(690,740,-1),(1210,1320,-1),(1470,1535,-1)):
        for s in np.arange(start,end,5.3):
            p = np.asarray(line.interpolate(s).coords[0])
            t = np.asarray(line.interpolate(s+1).coords[0])-p
            t /= np.linalg.norm(t)
            n = side*t[::-1]*[1,-1]
            a,b = p+2.7*n,p+4.41*n
            segment = LineString([a,b])
            if not road.covers(segment.buffer(.055)):
                continue
            strips.append(segment.buffer(.055,cap_style="flat"))
            bays += 1
    drape_paint(strips,triangles,groups)
    furniture = 0
    fixtures = {74: 1, 151: 1, 260: 1, 340: 1, 441: 1, 530: 1, 632: 1, 748: 1, 863: -1,
                933: 1, 1012: 1, 1128: 1, 1230: 1, 1337: 1, 1418: 1, 1491: 1, 1600: 1}
    for s, side in fixtures.items():
        p = np.asarray(line.interpolate(s).coords[0])
        t = np.asarray(line.interpolate(s+1).coords[0])-p
        t /= np.linalg.norm(t)
        n = side*t[::-1]*[1,-1]
        options = p+np.arange(3.2,8.5,.20)[:,None]*n
        candidates = shapely.distance(shapely.points(options),road)
        safe, = np.nonzero((candidates > .75) & (candidates < 1.06))
        if len(safe) == 0:
            continue
        at = options[safe[0]]
        y = one_level(ground,dtm,at)
        post = panel(at,t,n,(.108,4.78,.108),(0,y+2.32,0))
        groups["lamp"].append(post)
        colliders.append(panel(at,t,n,(.15,1.30,.15),(0,y+.61,0)))
        groups["lamp"].append(panel(at,t,n,(.24,.40,.22),(0,y+.26,0)))
        wall_lantern(groups,at,t,-n,0,y+4.56,.36)
        if s in (151,340,530,748,1128,1418):
            pos = at+t*2.4+n*.42
            if road.distance(Point(pos)) > .73:
                z = one_level(ground,dtm,pos)
                for x in (-.69,.69):
                    seat_leg = panel(pos,t,n,(.14,.49,.39),(x,z+.21,0))
                    groups["lamp"].append(seat_leg)
                    colliders.append(seat_leg)
                groups["tree_trunk"].append(panel(pos,t,n,(1.84,.095,.46),(0,z+.49,0)))
                groups["tree_trunk"].append(panel(pos,t,n,(1.84,.41,.068),(0,z+.79,.22)))
        furniture += 1
    return {"paint_shapes":len(strips),"parking_dividers":bays,"provisional_lantern_locations":furniture}


def pavement_edges(ds, line, road, ground, dtm, groups):
    area = line.buffer(16)
    run = 0.
    for _, g, _ in rows(ds,"AC_PED",source_bounds(area.bounds)):
        for poly in shapely.get_parts(local(shapely.force_2d(g))):
            bound = poly.boundary.intersection(area)
            for section in shapely.get_parts(bound):
                if section.geom_type != "LineString" or section.length < 1:
                    continue
                coords = shapely.get_coordinates(shapely.segmentize(section,2.1))
                a,b = coords[:-1],coords[1:]
                d = np.linalg.norm(b-a, axis=1)
                midpoint = shapely.points((a+b)/2)
                s = shapely.line_locate_point(line,midpoint)
                close = shapely.distance(midpoint,road.boundary)<.12
                valid = (d>.22)&close&(s>37)&(s<line.length-29)
                for p,q,l in zip(a[valid],b[valid],d[valid]):
                    n = (q-p)[::-1]*[1,-1]/l
                    if not poly.covers(Point((p+q)/2+n*.12)):
                        n *= -1
                    xy = np.vstack([p,q])
                    h = levels(ground,dtm,xy+n*.17)+.105
                    road_level = levels(ground,dtm,xy-n*.04)
                    if max(abs(h-road_level))>.40:
                        continue
                    groups["stone_trim"].append(quad(xyz(xy,road_level-.06),xyz(xy,h)))
                    groups["stone_trim"].append(quad(xyz(xy,h),xyz(xy+n*.17,h)))
                    run += l
    return float(run)


def foreground_trees(ds, area, line, inbound, road, occupied, ground, dtm, groups):
    fids = []
    rng = np.random.default_rng(19018)
    sphere = trimesh.creation.icosphere(subdivisions=1)
    trunk = trimesh.creation.cylinder(radius=1, height=1, sections=7)
    trunk.apply_transform(trimesh.transformations.rotation_matrix(-np.pi/2,[1,0,0]))
    for fid, g, _ in rows(ds,"ALBERO",source_bounds(area.bounds)):
        p = local(shapely.force_2d(g))
        if (not area.covers(p) or p.distance(inbound)<43 or p.distance(FOOTPRINT)<8
                or road.distance(p)<.44 or occupied.distance(p)<.38):
            continue
        x,z = p.coords[0]
        y = one_level(ground,dtm,[x,z])
        s = line.project(p)
        broad = 140 < s < 765 or 950 < s < 1460 or fid % 9 != 0
        size = rng.uniform(.73,1.28)
        start = 3.15*size
        pole = trunk.copy()
        pole.apply_scale([.17*size,start+1.15,.16*size])
        pole.apply_translation([x,y+(start-1.15)/2,z])
        groups["tree_trunk"].append(pole)
        if broad:
            shapes = ((0,5.38,0,2.05,2.30,1.90),(-1.47,4.90,.64,1.46,1.53,1.42),
                      (1.48,5.22,.55,1.46,1.60,1.61),(.24,4.90,-1.45,1.67,1.48,1.36))
            mats = ["tree_crown","tree_crown_shade","crown_light","tree_crown"]
        else:
            shapes = ((0,5.4,0,.81,4.1,.82),(.04,7.8,0,.49,2.6,.47))
            mats = ["cypress"]*2
        for (dx,dy,dz,sx,sy,sz),name in zip(shapes,mats):
            crown = sphere.copy()
            crown.vertices *= rng.uniform(.88,1.12,(len(crown.vertices),1))
            crown.apply_scale(np.array([sx,sy,sz])*size)
            crown.apply_translation([x+dx*size,y+dy*size,z+dz*size])
            groups[name].append(crown)
        fids.append(fid)
    return fids


def streetscape(ds, line, inbound, road, dtm, ground, triangles, groups, colliders):
    area = line.buffer(65)
    occupied, report = volume_shells(ds, area, line, inbound, road, ground, dtm, groups, colliders)
    gate, report["porta_san_giacomo"] = san_giacomo(ds,line,ground,dtm,groups,colliders)
    report["fortifications"] = fortifications(ds,line.buffer(145),line,road,dtm,ground,gate,groups,colliders)
    report["street_details"] = road_details(line,road,triangles,ground,dtm,groups,colliders)
    report["street_details"]["stone_kerb_length_m"] = pavement_edges(ds,line,road,ground,dtm,groups)
    report["tree_fids"] = foreground_trees(ds,area,line,inbound,road,occupied.union(gate),ground,dtm,groups)
    return report

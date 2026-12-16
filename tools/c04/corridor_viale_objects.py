# SPDX-License-Identifier: GPL-3.0-only
"""Reference-derived details for Viale Vittorio Emanuele II."""
import numpy as np
import shapely
from shapely.geometry import LineString, Point
from shapely.ops import substring
from shapely.strtree import STRtree
import trimesh

from tools.c04.collision_condition import height
from tools.c04.corridor_sources import rows
from tools.c04.corridor_ground import local

GATE_FID = 22
GATE_REFERENCE = "https://www.lombardiabeniculturali.it/architetture/schede/BG020-00659/"


def panel(origin, tangent, outward, extents, at):
    """Make a hard-edged box in the facade or road's local frame."""
    mesh = trimesh.creation.box(extents=extents)
    transform = np.eye(4)
    transform[:3, 0] = [tangent[0], 0, tangent[1]]
    transform[:3, 2] = [outward[0], 0, outward[1]]
    xy = origin + tangent * at[0] + outward * at[2]
    transform[:3, 3] = [xy[0], at[1], xy[1]]
    if np.linalg.det(transform) < 0:
        transform[:3, 2] *= -1
    return mesh.apply_transform(transform)


def surface(coords, faces):
    return trimesh.Trimesh(vertices=coords, faces=faces, process=False)


def wall_lantern(groups, origin, tangent, outward, across, y, depth):
    groups["lamp"].append(panel(origin, tangent, outward, (.24,.09,.43), (across,y+.22,depth)))
    groups["lamp"].append(panel(origin, tangent, outward, (.26,.085,.29), (across,y-.18,depth+.13)))
    groups["lamp_glass"].append(panel(origin, tangent, outward, (.18,.34,.19), (across,y,depth+.13)))


def road_marks(line, road_triangles, groups):
    """Drape each paint fragment on the precise shared ground triangle."""
    strips = []
    # Gaps correspond to intersections and the entry forecourt. The older
    # imagery cannot establish the date or exact lengths of individual dashes.
    for lo, hi in ((47, 228), (242, 478), (493, 535), (548, 702), (713, 765)):
        strips.extend(substring(line, s, min(s + 2.8, hi)).buffer(.055, cap_style="flat")
                      for s in np.arange(lo, hi - 1.5, 6.6))
    # A zebra crossing is visible in the lower junction of the 2024 aerial.
    # Position refers to the eastbound carriageway, clear of the divider.
    for s, left, right in ((40.5, -2.35, 3.65), (810, -2.5, 2.5)):
        point = np.asarray(line.interpolate(s).coords[0])
        heading = np.asarray(line.interpolate(s + .5).coords[0]) - np.asarray(line.interpolate(s - .5).coords[0])
        heading /= np.linalg.norm(heading)
        cross = np.array([-heading[1], heading[0]])
        for offset in np.arange(left, right, .78):
            ends = point + np.array([-1.5, 1.5])[:, None] * heading + cross * offset
            strips.append(LineString(ends).buffer(.21, cap_style="flat"))
    return drape_paint(strips, road_triangles, groups)


def drape_paint(strips, road_triangles, groups):
    road_polys = shapely.polygons(road_triangles[:, :, [0, 2]])
    i, j = STRtree(road_polys).query(strips, predicate="intersects")
    intersections = shapely.intersection(np.asarray(strips)[i], road_polys[j])
    polygons, parent = shapely.get_parts(intersections, return_index=True)
    valid = (shapely.get_type_id(polygons) == 3) & (shapely.area(polygons) > 1e-6)
    tris, owner = shapely.get_parts(shapely.constrained_delaunay_triangles(polygons[valid]), return_index=True)
    if len(tris):
        xy = shapely.get_coordinates(tris).reshape(-1, 4, 2)[:, :3].reshape(-1, 2)
        y = height(np.repeat(road_triangles[j[parent[valid]][owner]], 3, axis=0), xy) + .008
        v = np.column_stack([xy[:, 0], y, xy[:, 1]])
        groups["paint"].append(surface(v, np.arange(len(v)).reshape(-1, 3)))
    return len(strips)


def gate(ds, route, ground, groups, colliders):
    """Build the three-bay gate within its surveyed plan envelope."""
    point = route.interpolate(790)
    envelope = next(local(shapely.force_2d(g)) for fid, g, _ in rows(
        ds, "MN_MAU_MN_MAU_SUP", point.buffer(25).bounds) if fid == GATE_FID)
    line = local(route)
    stations = shapely.get_coordinates(line.intersection(envelope))
    span = sorted(line.project(Point(p)) for p in stations)
    start, end = span[0], span[-1]
    near, far = np.asarray(line.interpolate(start).coords[0]), np.asarray(line.interpolate(end).coords[0])
    direction = (far - near) / np.linalg.norm(far - near)
    across = np.array([-direction[1], direction[0]])
    length = float((far - near) @ direction)
    levels = ground(np.vstack([near + direction * .15, far - direction * .15]))
    half = 8.45
    eave = float(max(levels)) + 6.94
    opening = ((-6.25, -4.43, 2.45, .91), (-2.6, 2.6, 2.44, 1.66), (4.43, 6.25, 2.45, .91))

    def arch_profile(left, right, spring, radius):
        t = np.linspace(np.pi, 0, 13)
        return np.column_stack(((left + right) / 2 + (right-left)/2 * np.cos(t), spring + radius * np.sin(t)))

    for d, apron in ((0., float(levels[0])), (length, float(levels[1]))):
        for lo, hi in zip([-half, *[o[1] for o in opening]], [*[o[0] for o in opening], half]):
            part = panel(near, across, direction, (hi-lo, 4.0, .54), ((lo+hi)/2, apron+1.85, d))
            groups["gate_stone"].append(part)
            # Collider is extracted from these visible pier faces.
            colliders.append(part)
        # Build every span directly between the opening profile and the
        # cornice. Slightly overlap the side piers to hide material seams.
        for left, right, spring, radius in opening:
            arch = arch_profile(left, right, spring, radius)
            a = near + d * direction
            low = a + arch[:, :1] * across
            bottom = np.column_stack([low[:, 0], apron + arch[:, 1], low[:, 1]])
            top = bottom.copy()
            top[:, 1] = eave
            v = np.vstack([bottom, top])
            count = len(arch)
            faces = [(i, i+1, count+i) for i in range(count-1)]
            faces += [(i+1, count+i+1, count+i) for i in range(count-1)]
            groups["gate_stone"].append(surface(v, faces))
            outer = arch_profile(left-.21, right+.21, spring, radius+.25)
            sign = -1 if d == 0 else 1
            xy = a + sign*.07*direction + outer[:, :1]*across
            trim = np.column_stack([xy[:,0], apron+outer[:,1], xy[:,1]])
            inner = bottom.copy()
            inner[:, [0,2]] += sign*.07*direction
            groups["stone_trim"].append(surface(np.vstack([inner, trim]), faces))
        for lo, hi in zip([-half, *[o[1] for o in opening]], [*[o[0] for o in opening], half]):
            lower = apron + 3.55
            groups["gate_stone"].append(panel(near, across, direction, (hi-lo, eave-lower, .54),
                                               ((lo+hi)/2, (eave+lower)/2, d)))
        for x in (-7.35, -3.60, 3.60, 7.35):
            sign = -1 if d == 0 else 1
            groups["stone_trim"].append(panel(near, across, direction, (.74, 6.15, .49),
                                               (x, apron+3., d+sign*.40)))
        for x in (-3.57, 3.57):
            outward = direction * (-1 if d == 0 else 1)
            wall_lantern(groups, near+d*direction, across, outward, x, apron+3.06, .65)
        for width, h, depth, y in ((17.4, .38, .82, 6.72), (16.9, .18, .97, 7.02)):
            groups["stone_trim"].append(panel(near, across, direction, (width,h,depth), (0,apron+y,d)))
        # Triangular central pediment and relief backing, visible on approach.
        side = -1 if d == 0 else 1
        roof = np.array([[-5.55,7.09],[5.55,7.09],[0.,8.73]])
        xy = near + (d+side*.24)*direction + roof[:, :1]*across
        groups["gate_stone"].append(surface(np.column_stack([xy[:,0], roof[:,1]+apron, xy[:,1]]), [[0,1,2]]))
        groups["stone_trim"].append(panel(near, across, direction, (2.12,.84,.16),(0.,apron+7.61,d+side*.38)))

    for left,right,spring,radius in opening:
        arch = arch_profile(left,right,spring,radius)
        arch = np.vstack([[left, -.15], arch, [right, -.15]])
        profile = []
        for pos,level in ((near,levels[0]),(far,levels[1])):
            xy = pos + arch[:, :1]*across
            profile.extend(np.column_stack([xy[:,0], arch[:,1]+level, xy[:,1]]))
        m = len(arch)
        faces = [(i,i+1,m+i) for i in range(m-1)] + [(i+1,m+i+1,m+i) for i in range(m-1)]
        groups["vault"].append(surface(profile, faces))
        # Only the vertical opening walls enter the chassis-only layer.
        colliders.append(surface(profile, [faces[i] for i in (0,m-2,m-1,2*m-3)]))
    roof = [(-8.66, -.15, 0), (8.66, -.15, 0), (8.66, length+.15, 0), (-8.66, length+.15, 0),
            (0., 4.5, 1.72), (0., length-4.5, 1.72)]
    xy = np.array([near + x*across + z*direction for x,z,_ in roof])
    groups["terracotta"].append(surface(np.column_stack([xy[:,0], eave+np.array(roof)[:,2], xy[:,1]]),
                                         [(0,1,4),(1,2,5),(1,5,4),(2,3,5),(3,0,4),(3,4,5)]))
    base = float(min(levels)) - .18
    for x in (-half, half):
        body = panel(near, across, direction, (.34,eave-base,length), (x,(eave+base)/2,length/2))
        groups["gate_stone"].append(body)
        colliders.append(body)
    return {"fid": GATE_FID, "reference": GATE_REFERENCE, "chainage_m": [start, end],
            "modeled_main_opening_m": [5.2, 4.1], "opening_dimensions_measured": False}

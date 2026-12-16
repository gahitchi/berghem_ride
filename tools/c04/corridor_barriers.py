# SPDX-License-Identifier: GPL-3.0-only
"""Close documented roadside barrier gaps without enclosing open road edges."""
from collections import defaultdict

import numpy as np
import shapely
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree

from tools.c04.corridor_hills_objects import wall_section
from tools.c04.corridor_heights import smooth
from tools.c04.corridor_mura_objects import levels, quad, xyz
from tools.c04.corridor_mura_panorama import source_bounds
from tools.c04.corridor_sources import ORIGIN, rows

# DBGT 020209 identifies rigid divisions separately from hedges and fences
# of unspecified material. Never infer a roadside barrier from grade alone.
RIGID_DIVISIONS = {"02", "13", "17", "18", "51", "52"}


def projected_faces(vertices, triangles):
    v = vertices[triangles]
    pairs = ((0,1),(0,2),(1,2))
    xz = v[:,:,[0,2]]
    j = np.argmax([np.linalg.norm(xz[:,a]-xz[:,b],axis=1) for a,b in pairs], axis=0)
    edge = np.stack([xz[np.arange(len(v)),np.array(pairs)[j,k]] for k in (0,1)],axis=1)
    return shapely.linestrings(edge), v[:,:,1].min(axis=1), v[:,:,1].max(axis=1)


def sampled_runs(source, spacing=2.):
    for line in shapely.get_parts(source):
        if line.geom_type!="LineString":
            continue
        coords = shapely.get_coordinates(line,include_z=True)
        xy = (coords[:,:2]-ORIGIN[:2]) * [1.,-1.]
        arc = np.r_[0.,np.cumsum(np.linalg.norm(np.diff(xy,axis=0),axis=1))]
        if arc[-1]<1.0 or not np.isfinite(coords[:,2]).all():
            continue
        at = np.unique(np.r_[arc, np.arange(0.,arc[-1],spacing)])
        pos = np.column_stack([np.interp(at,arc,xy[:,k]) for k in (0,1)])
        h = np.interp(at,arc,coords[:,2])-ORIGIN[2]
        for a,b,lo,hi in zip(pos[:-1],pos[1:],h[:-1],h[1:]):
            if np.linalg.norm(b-a)>.20:
                yield np.array([a,b]), np.array([lo,hi])


def reconcile(ds, lines, road, dtm, ground, vertices, triangles, groups, colliders, fence):
    axis=shapely.union_all(lines)
    search=axis.buffer(29.)
    carriageway=road.buffer(.23)
    edge, low, high=projected_faces(vertices, triangles)
    bvh=STRtree(edge)
    report=defaultdict(lambda: {"verified_existing_m":0., "added_m":0., "unresolved_m":0.})
    for fid, source, attrs in rows(ds,"EL_DIV",source_bounds(search.bounds)):
        kind=attrs.get("EL_DIV_TY")
        if kind not in RIGID_DIVISIONS:
            continue
        for xy, surveyed in sampled_runs(source):
            a,b=xy
            segment=LineString(xy)
            size=segment.length
            middle=segment.centroid
            off=road.distance(middle)
            if not .40<off<13. or axis.distance(middle)>27. or carriageway.intersects(segment):
                continue
            tangent=(b-a)/size
            normal=tangent[::-1]*[1.,-1.]
            if road.distance(Point(middle.x+normal[0],middle.y+normal[1]))>road.distance(Point(middle.x-normal[0],middle.y-normal[1])):
                normal*=-1
            near=levels(ground,dtm,xy+normal*.42)
            far=dtm(xy-normal*3.)
            if not np.isfinite(np.r_[near,far]).all() or np.min(near-far)<1.70:
                continue
            floor=near-.15
            # Keep source crests where the survey includes the structure.
            # Fences digitized at ground level get a typical metre-high rail.
            observed=surveyed-near
            if np.any((observed<-.65)|(observed>2.25)):
                report[fid]["unresolved_m"]+=size
                continue
            summit=np.where(observed>.48, surveyed, near+.95)
            samples=shapely.line_interpolate_point(segment,[.24,.5,.76],normalized=True)
            found=True
            for point in samples:
                i=bvh.query(point,predicate="dwithin",distance=.65)
                y=np.interp(segment.project(point,normalized=True),[0.,1.],near)
                if not np.any((low[i]<y+.3)&(high[i]>y+.48)):
                    found=False
                    break
            if found:
                report[fid]["verified_existing_m"]+=size
                continue
            # Keep at-grade junctions, standalone gate openings and existing
            # historical masonry on their accepted geometry.
            if kind=="02" or len(bvh.query(middle,predicate="dwithin",distance=.95)):
                report[fid]["unresolved_m"]+=size
                continue
            if kind in {"51","52"}:
                wall_section(xy,normal,floor,summit,.30,"bastion_masonry",groups,colliders,True)
            else:
                fence(xy,floor,summit,groups,colliders,towards=normal)
            report[fid]["added_m"]+=size
    return dict(report)


def fara_parapet(line, dtm, ground, vertices, triangles, groups, colliders):
    # Hills Review inherited the northern promenade contact skin from Mura.
    # Here LiDAR's pavement edge rises into the surveyed coping. Restore its
    # exposed wall height from the adjacent upper walking surface within the
    # existing wall footprint. No carriageway or pedestrian ramp is moved.
    pinned_edge=np.array([1044.2397,468.8444])
    outside=np.array([.1912176,.9815477])
    faces=vertices[triangles]
    covered=set()
    length=0.
    for tri in faces[np.linalg.norm(faces.mean(axis=1)[:,[0,2]]-pinned_edge,axis=1)<11.]:
        normal=np.cross(tri[1]-tri[0],tri[2]-tri[0])[[0,2]]
        if normal @ outside>=0.:
            continue
        xz=np.unique(tri[:,[0,2]],axis=0)
        if len(xz)!=2 or np.linalg.norm(xz[0]-xz[1])<.4:
            continue
        segment=LineString(xz)
        middle=segment.centroid
        if (segment.distance(Point(pinned_edge))>9. or line.distance(middle)<6. or
                abs((np.asarray(middle.coords[0])-pinned_edge) @ outside)>.42):
            continue
        key=tuple(map(tuple,xz))
        if key in covered:
            continue
        covered.add(key)
        old=np.asarray([tri[np.all(tri[:,[0,2]]==p,axis=1),1].max() for p in xz])
        # Match the adjoining promenade profile and blend into its coping.
        walk=levels(ground,dtm,xz-outside*.70)
        blend=smooth((9.-np.linalg.norm(xz-pinned_edge,axis=1))/5.)
        top=old+blend*np.maximum(0.,walk+.86-old)
        if np.max(top-old)<.02:
            continue
        inner=xz-outside*.012
        outer=xz+outside*.38
        front=quad(xyz(inner,np.minimum(old,walk-.19)),xyz(inner,top),facing=-outside)
        groups["bastion_masonry"].append(front)
        groups["bastion_masonry"].append(quad(xyz(outer,old-.09),xyz(outer,top),facing=outside))
        groups["stone_trim"].append(quad(xyz(inner,top),xyz(outer,top)))
        colliders.append(front)
        length+=segment.length
    return length

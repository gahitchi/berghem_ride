# SPDX-License-Identifier: GPL-3.0-only
"""Separate, provisional Porta Sant'Alessandro facade study.

Uses the pinned survey gap and the road through it, not approximate map POIs.
No surveyed gate dimensions, true placement, collision, or production admission.
Never replace the canonical inspection map with this candidate.
"""
import math
import shapely
from shapely.geometry import Polygon,box,LineString
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points
from shapely.affinity import affine_transform
from geo.world_mesh import Mesh,encode,decode,sha256
from geo.world_collection import DBGT

WALLS={14:"4a6cbd71f4fae7d6dd12aa61cf1c3888d4156b2e83dad5015bc0ce1b0bb8927d",
       38:"3adcde6377e7e12a388d5ba6e1a76114e7368844b4886eafbdcdd8362004da48"}
ROAD_FID=4710
ROAD_SHA="fbeb5dc378d746c306b25e7e99df4cee757ad365e8ae97247d34bbc16c39533f"
DEPTH=(-.25,3.75)
MIN_HEADROOM=3.0
HALF_MARGIN=.4
FACADE_HEIGHT=11.5
ROOF_RISE=1.6
SEGMENTS=32

def shape(row):
    polygons=[]
    for rings in row["original_polygon_rings_east_north_z"]:
        if not rings or any(len(r)<4 for r in rings):raise ValueError("invalid source rings")
        if any(len(p)!=3 or not all(math.isfinite(x) for x in p) for r in rings for p in r):
            raise ValueError("nonfinite source rings")
        p=Polygon([v[:2] for v in rings[0]],[[v[:2] for v in r] for r in rings[1:]])
        if not p.is_valid or p.area<=0:raise ValueError("invalid source footprint")
        polygons.append(p)
    g=shapely.union_all(polygons)
    if g.is_empty or not g.is_valid:raise ValueError("empty source footprint")
    return g

def arch(lo,hi,spring):
    radius=(hi-lo)/2
    mid=(hi+lo)/2
    return Polygon([(lo,-1),(hi,-1)]+[(mid+radius*math.cos(math.pi*i/SEGMENTS),
                      spring+radius*math.sin(math.pi*i/SEGMENTS)) for i in range(SEGMENTS+1)])

def shell(profile,depth,to_local,origin):
    # All local vertices deduplicated; both ends and every boundary are
    # closed with explicitly outward winding. No use of arbitrary repair.
    profile=orient(profile,sign=1.)
    vertices=[];triangles=[];lookup={}
    def vertex(u,y,d):
        p=tuple(to_local(u,y,d))
        if p not in lookup:
            lookup[p]=len(vertices);vertices.append((*p,len(vertices)))
        return lookup[p]
    def face(points):
        triangles.append((*(vertex(*p) for p in points),0,0))
    pieces=list(shapely.constrained_delaunay_triangles(profile).geoms)
    if not pieces or not all(profile.covers(p) and p.area>0 for p in pieces):
        raise ValueError("facade triangulation rejected")
    if abs(math.fsum(p.area for p in pieces)-profile.area)>1e-8:
        raise ValueError("facade triangulation area mismatch")
    d0,d1=depth
    for p in pieces:
        xy=list(orient(p,sign=1.).exterior.coords)[:-1]
        if len(xy)!=3:raise ValueError("not a triangle")
        face([(x,y,d0) for x,y in reversed(xy)])
        face([(x,y,d1) for x,y in xy])
    for ring in [profile.exterior,*profile.interiors]:
        for a,b in zip(list(ring.coords)[:-1],list(ring.coords)[1:]):
            face([(*a,d0),(*b,d0),(*b,d1)])
            face([(*a,d0),(*b,d1),(*a,d1)])
    return closed_mesh(origin,vertices,triangles)

def closed_mesh(origin,vertices,triangles):
    q=decode(encode(Mesh(tuple(origin),tuple(vertices),tuple(triangles),2)))
    edges={}
    for t in q.triangles:
        for a,b in zip(t[:3],(t[1],t[2],t[0])):
            k=tuple(sorted((a,b)))
            edges.setdefault(k,[]).append(a<b)
    if any(len(v)!=2 or v[0]==v[1] for v in edges.values()):
        raise ValueError("candidate shell not closed and consistently wound")
    return q

def hip_roof(width,to_local,origin):
    d0,d1=DEPTH
    overhang=.2;inset=(d1-d0)/2;mid=(d0+d1)/2
    p=[(-overhang,FACADE_HEIGHT,d0-overhang),(width+overhang,FACADE_HEIGHT,d0-overhang),
       (width+overhang,FACADE_HEIGHT,d1+overhang),(-overhang,FACADE_HEIGHT,d1+overhang),
       (inset,FACADE_HEIGHT+ROOF_RISE,mid),(width-inset,FACADE_HEIGHT+ROOF_RISE,mid)]
    v=[(*to_local(*a),i) for i,a in enumerate(p)]
    # Bottom normal down; roof planes outward/up.
    faces=[(0,1,2),(0,2,3),(0,4,5),(0,5,1),(1,5,2),
           (2,5,4),(2,4,3),(3,4,0)]
    return closed_mesh(origin,v,[(*f,0,0) for f in faces])

def build(evidence):
    if (evidence.get("zone_id")!="colle-aperto-01" or evidence.get("source_member_sha256")!=DBGT
            or evidence.get("production_admitted") is not False or evidence.get("identity_confirmed") is not False):
        raise ValueError("gate source inventory identity")
    origin=evidence["origin_east_north_height"]
    if len(origin)!=3 or not all(math.isfinite(v) for v in origin):raise ValueError("gate origin")
    rows=evidence["features"]
    if not isinstance(rows,list) or len(rows)>4096:raise ValueError("gate inventory budget")
    indexed={}
    for r in rows:
        key=(r["layer"],r["fid"])
        if key in indexed:raise ValueError("duplicate gate source identity")
        indexed[key]=r
    wall=[]
    for fid,digest in WALLS.items():
        r=indexed[("MU_DIV_MU_DIV_SUP",fid)]
        if r["source_geometry_wkb_sha256"]!=digest:raise ValueError("gate wall source digest changed")
        wall.append(shape(r))
    road=indexed[("AC_VEI",ROAD_FID)]
    if road["source_geometry_wkb_sha256"]!=ROAD_SHA:raise ValueError("gate road source digest changed")
    a,b=nearest_points(*wall)
    a=(a.x,a.y);b=(b.x,b.y);width=math.dist(a,b)
    # Pinned evidence must reproduce the previously observed physical gap.
    if abs(width-22.2349630084)>.001:raise ValueError("gate wall gap changed")
    u=((b[0]-a[0])/width,(b[1]-a[1])/width)
    v=(u[1],-u[0])
    def section(g):
        return affine_transform(g,[*u,*v,-math.fsum(x*y for x,y in zip(u,a)),
                                   -math.fsum(x*y for x,y in zip(v,a))])
    cross=shape(road).intersection(LineString([a,b]))
    if cross.geom_type!="LineString" or abs(cross.length-7.460)/1.0>.02:
        raise ValueError("gate road crossing changed")
    slab=box(0,DEPTH[0],width,DEPTH[1])
    road_sections=[]
    for r in rows:
        if r["layer"]!="AC_VEI":continue
        g=section(shape(r)).intersection(slab)
        if g.area>1e-8:
            road_sections.append((r,g))
    # Do not let a provisional facade mask or obstruct an unrelated road.
    if [r["fid"] for r,g in road_sections]!=[ROAD_FID]:
        raise ValueError("unexpected road in candidate facade slab")
    g=road_sections[0][1]
    lo,_,hi,_=g.bounds
    zmin,zmax=road["source_z_range"]
    if not all(math.isfinite(z) for z in (zmin,zmax)) or zmax<zmin:raise ValueError("invalid road heights")
    base=zmin-.3
    central=(lo-HALF_MARGIN,hi+HALF_MARGIN)
    spring=zmax+MIN_HEADROOM+.5-base
    # Side openings are deliberately approximate, not inferred pedestrian
    # passage widths. Only the carriage opening is road-constrained.
    left=central[0]/2;right=(central[1]+width)/2
    openings=[(left-1.1,left+1.1,2.4),(central[0],central[1],spring),(right-1.1,right+1.1,2.4)]
    if any(not (0<l<h<width) or s+(h-l)/2>=FACADE_HEIGHT for l,h,s in openings):
        raise ValueError("candidate arch outside envelope")
    if any(openings[i][1]>=openings[i+1][0] for i in range(2)):raise ValueError("overlapping openings")
    profile=box(0,0,width,FACADE_HEIGHT).difference(shapely.union_all([arch(*p) for p in openings]))
    if profile.geom_type!="Polygon" or not profile.is_valid or profile.interiors:
        raise ValueError("candidate facade topology")
    # Conservative vertical column across all road XY in the slab, using
    # highest original road vertex, not an interpolated or fitted datum.
    protected=box(lo,zmin-base,hi,zmax+MIN_HEADROOM-base)
    if profile.intersection(protected).area>1e-9:raise ValueError("gate candidate obstructs road clearance")
    def to_local(x,y,d):
        return (a[0]+u[0]*x+v[0]*d-origin[0],base+y-origin[2],
                origin[1]-a[1]-u[1]*x-v[1]*d)
    facade=shell(profile,DEPTH,to_local,origin)
    roof=hip_roof(width,to_local,origin)
    report={"scope":"porta_sant_alessandro_provisional_facade_study","source_member_sha256":DBGT,
            "source_wall_wkb_sha256":WALLS,"source_road_fid":ROAD_FID,"source_road_wkb_sha256":ROAD_SHA,
            "origin_east_north_height":origin,"wall_gap_endpoints_east_north":[a,b],"wall_gap_m":width,
            "road_cross_section_m":cross.length,"road_slab_projected_width_m":hi-lo,
            "road_source_height_range":road["source_z_range"],"candidate_base_m":base,
            "candidate_depth_interval_m":DEPTH,"candidate_facade_height_m":FACADE_HEIGHT,
            "candidate_roof_rise_m":ROOF_RISE,"candidate_openings":[list(x) for x in openings],
            "protected_road_headroom_m":MIN_HEADROOM,"projected_road_column_clear":True,
            "pedestrian_passage_clearance_verified":False,"survey_gate_identity_confirmed":False,
            "actual_arch_dimensions_verified":False,"actual_roof_dimensions_verified":False,
            "collision_enabled":False,"production_admitted":False,
            "parts":[{"id":"gate-facade-candidate","triangles":len(facade.triangles),"sha256":sha256(encode(facade))},
                     {"id":"gate-hip-roof-candidate","triangles":len(roof.triangles),"sha256":sha256(encode(roof))}]}
    return {"walls":[("gate-facade-candidate",facade)],"buildings":[("gate-hip-roof-candidate",roof)]},report

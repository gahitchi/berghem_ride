# SPDX-License-Identifier: GPL-3.0-only
"""Inspect source vehicle circulation polygons along the ordered BR-01 alignment.

A transverse polygon span is not necessarily a carriageway width: AC_VEI includes
junctions and parking areas. Boundary Z is retained as source evidence, never
converted into a road interior or camber without appropriate supporting data.
"""
import math
from collections import Counter
from osgeo import ogr,osr
from geo.cross_reference import srs
from geo.ordered_profile import section_path,SECTION_ORDER
from geo.road_reference import sample_path,quantile,projection
from geo.road_profile import tangent_samples

LAYER="AC_VEI"
HALF_SPAN=25.
SAMPLE_STEP=10.
MAX_FEATURES=20000
MAX_VERTICES=1000000
MAX_SAMPLES=10000

def transform():
    opts=osr.CoordinateTransformationOptions()
    opts.SetBallparkAllowed(False)
    opts.SetAreaOfInterest(9.5,45.5,10,45.9)
    tr=osr.CreateCoordinateTransformation(srs(32632),srs(7791),opts)
    if tr is None:raise ValueError("road surface horizontal transform unavailable")
    return tr

def rings(g):
    kind=ogr.GT_Flatten(g.GetGeometryType())
    if kind==ogr.wkbPolygon:
        for i in range(g.GetGeometryCount()):
            yield g.GetGeometryRef(i)
    elif kind==ogr.wkbMultiPolygon:
        for i in range(g.GetGeometryCount()):
            yield from rings(g.GetGeometryRef(i))
    else:raise ValueError("unexpected circulation area geometry")

def boundary_inventory(g):
    vertices=nonzero=0
    lo=hi=None
    for ring in rings(g):
        if ring.GetPointCount()<4:raise ValueError("invalid polygon ring")
        z_present=bool(ogr.GT_HasZ(ring.GetGeometryType()))
        for i in range(ring.GetPointCount()):
            x,y,z=ring.GetPoint(i)[:3]
            if not all(math.isfinite(v) for v in (x,y,z)):raise ValueError("nonfinite boundary vertex")
            vertices+=1
            if vertices>MAX_VERTICES:raise ValueError("polygon vertex budget exceeded")
            if z_present and z!=0:
                nonzero+=1
                lo=z if lo is None else min(lo,z)
                hi=z if hi is None else max(hi,z)
    return dict(vertices=vertices,nonzero_z_vertices=nonzero,source_z_min=lo,source_z_max=hi)

# Numerical tolerance for locating a GEOS-computed intersection on the
# original boundary segment. This is not a survey-accuracy tolerance.
BOUNDARY_XY_EPSILON=1e-5
BOUNDARY_Z_EPSILON=1e-6

def boundary_height(geometry,point):
    matches=[]
    missing=0
    for ring_id,ring in enumerate(rings(geometry)):
        has_z=bool(ogr.GT_HasZ(ring.GetGeometryType()))
        for i in range(ring.GetPointCount()-1):
            a,b=ring.GetPoint(i),ring.GetPoint(i+1)
            distance,t,_=projection(point,a,b)
            if distance>BOUNDARY_XY_EPSILON:continue
            if not has_z or a[2]==0 or b[2]==0:
                missing+=1
                continue
            if a[:2]==b[:2] and abs(a[2]-b[2])>BOUNDARY_Z_EPSILON:
                # A vertical boundary segment has no unique height at its XY.
                matches.extend([dict(ring=ring_id,segment=i,fraction=0.,z=a[2]),
                                dict(ring=ring_id,segment=i,fraction=1.,z=b[2])])
            else:
                z=a[2]+t*(b[2]-a[2])
                matches.append(dict(ring=ring_id,segment=i,fraction=t,z=z))
    row=dict(xy=list(point),status="no_boundary_match",source_z=None,
             source_segments=matches,missing_z_segments=missing)
    if not matches:
        if missing:row["status"]="missing_boundary_z"
        return row
    if missing or max(r["z"] for r in matches)-min(r["z"] for r in matches)>BOUNDARY_Z_EPSILON:
        row["status"]="ambiguous_boundary_z"
        return row
    row.update(status="candidate_boundary_z",source_z=matches[0]["z"])
    return row

def boundary_pair(geometry,point,normal,span):
    if span.get("span_m") is None:return None
    left=[point[i]+normal[i]*span["left_m"] for i in range(2)]
    right=[point[i]-normal[i]*span["right_m"] for i in range(2)]
    l=boundary_height(geometry,left)
    r=boundary_height(geometry,right)
    result=dict(left=l,right=r,status="unresolved_boundary_pair",
                left_minus_right_source_z=None,boundary_chord_percent=None,
                camber_verified=False)
    if l["source_z"] is not None and r["source_z"] is not None:
        dz=l["source_z"]-r["source_z"]
        result.update(status="candidate_boundary_pair",left_minus_right_source_z=dz,
                      boundary_chord_percent=100*dz/span["span_m"])
    return result

def line_parts(g):
    if g is None or g.IsEmpty():return
    kind=ogr.GT_Flatten(g.GetGeometryType())
    if kind==ogr.wkbLineString:
        if g.GetPointCount()>=2:yield g
    elif kind in (ogr.wkbMultiLineString,ogr.wkbGeometryCollection):
        for i in range(g.GetGeometryCount()):
            yield from line_parts(g.GetGeometryRef(i))

def transverse_span(geometry,point,normal,half_span=HALF_SPAN):
    # Work in source projected metres. Use only a polygon containing the
    # centre sample in its interior; a boundary point is not unique evidence.
    x,y=point;nx,ny=normal
    center=ogr.Geometry(ogr.wkbPoint);center.AddPoint_2D(x,y)
    if not geometry.Contains(center):return None
    line=ogr.Geometry(ogr.wkbLineString)
    line.AddPoint_2D(x-half_span*nx,y-half_span*ny)
    line.AddPoint_2D(x+half_span*nx,y+half_span*ny)
    intersection=geometry.Intersection(line)
    candidates=[]
    for part in line_parts(intersection):
        signed=[(part.GetX(i)-x)*nx+(part.GetY(i)-y)*ny for i in range(part.GetPointCount())]
        a,b=min(signed),max(signed)
        if a<0<b:
            candidates.append((a,b))
    if len(candidates)!=1:return None
    a,b=candidates[0]
    if a<=-half_span+1e-6 or b>=half_span-1e-6:
        return dict(status="truncated",span_m=None,left_m=None,right_m=None)
    return dict(status="candidate_polygon_span",span_m=b-a,left_m=b,right_m=-a)

def inspect(ds,middle):
    sections=middle["sections"]
    if tuple(s["street"] for s in sections)!=SECTION_ORDER or not sections[0].get("entire_street_traversed"):
        raise ValueError("invalid ordered middle for road surfaces")
    layer=ds.GetLayerByName(LAYER)
    if layer is None:raise ValueError("missing AC_VEI circulation area")
    ref=layer.GetSpatialRef()
    if ref is None:raise ValueError("missing circulation area CRS")
    ref=ref.Clone();ref.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    if not ref.IsSame(srs(7791)):raise ValueError("unexpected circulation area CRS")
    tr=transform()
    definition=layer.GetLayerDefn()
    fields=[definition.GetFieldDefn(i).GetName() for i in range(definition.GetFieldCount())]
    paths=[section_path(s) for s in sections]
    transformed=[]
    for path in paths:
        xy=[list(tr.TransformPoint(*p)[:2]) for p in path]
        if not all(math.isfinite(x) for p in xy for x in p):raise ValueError("nonfinite projected coordinates")
        transformed.append(xy)
    all_points=[p for path in transformed for p in path]
    xs=[p[0] for p in all_points];ys=[p[1] for p in all_points]
    layer.SetSpatialFilterRect(min(xs)-HALF_SPAN,min(ys)-HALF_SPAN,max(xs)+HALF_SPAN,max(ys)+HALF_SPAN)
    areas=[];invalid=empty=vertex_count=nonzero=0
    for f in layer:
        if len(areas)+invalid+empty>=MAX_FEATURES:raise ValueError("surface feature budget exceeded")
        g=f.GetGeometryRef()
        if g is None or g.IsEmpty():empty+=1;continue
        inv=boundary_inventory(g)
        vertex_count+=inv["vertices"];nonzero+=inv["nonzero_z_vertices"]
        if vertex_count>MAX_VERTICES:raise ValueError("surface vertex budget exceeded")
        flat=g.Clone();flat.FlattenTo2D()
        if not flat.IsValid():invalid+=1;continue
        attrs={k:str(f.GetField(k)) for k in fields if k.upper().startswith("AC_VEI")}
        areas.append((f.GetFID(),flat,flat.GetEnvelope(),attrs,inv,g.Clone()))
    layer.SetSpatialFilter(None)
    if not areas:raise ValueError("no valid circulation areas in route envelope")
    result=[];count=0
    for section,path in zip(sections,transformed):
        samples=[];status=Counter();spans=[];boundary_status=Counter();chords=[]
        # Sample in the DBGT frame at 10 m chainage. No alignment rescaling.
        points=list(sample_path(path,SAMPLE_STEP))
        for i,(p,d) in enumerate(points):
            count+=1
            if count>MAX_SAMPLES:raise ValueError("surface sample budget exceeded")
            a=points[max(i-1,0)][0];b=points[min(i+1,len(points)-1)][0]
            dx,dy=b[0]-a[0],b[1]-a[1]
            n=math.hypot(dx,dy)
            row=dict(source_chainage_m=d,xy=p,status="undefined_direction",span_m=None)
            if n>1e-8:
                normal=(-dy/n,dx/n)
                candidates=[]
                for oid,g,env,attrs,inv,original in areas:
                    if env[0]<=p[0]<=env[1] and env[2]<=p[1]<=env[3]:
                        center=ogr.Geometry(ogr.wkbPoint);center.AddPoint_2D(*p)
                        if g.Intersects(center):
                            candidates.append((oid,g,attrs,inv,original))
                row["intersecting_polygon_count"]=len(candidates)
                if len(candidates)>1:row["status"]="overlapping_or_boundary_polygons"
                elif not candidates:row["status"]="no_polygon"
                else:
                    oid,g,attrs,inv,original=candidates[0]
                    span=transverse_span(g,p,normal)
                    row["polygon_id"]=oid
                    row["source_attributes"]=attrs
                    row["boundary_z_inventory"]=inv
                    if span is None:row["status"]="boundary_or_unresolved_span"
                    else:
                        row.update(span)
                        if span["span_m"] is not None:
                            spans.append(span["span_m"])
                            pair=boundary_pair(original,p,normal,span)
                            row["boundary_pair"]=pair
                            boundary_status[pair["status"]]+=1
                            if pair["boundary_chord_percent"] is not None:
                                chords.append(pair["boundary_chord_percent"])
            status[row["status"]]+=1;samples.append(row)
        result.append(dict(street=section["street"],sample_count=len(samples),
            status_counts=dict(status),candidate_span_count=len(spans),
            median_candidate_span_m=quantile(spans,.5),p05_candidate_span_m=quantile(spans,.05),
            p95_candidate_span_m=quantile(spans,.95),
            boundary_pair_status_counts=dict(boundary_status),
            boundary_pair_count=len(chords),
            median_signed_boundary_chord_percent=quantile(chords,.5),
            p95_absolute_boundary_chord_percent=quantile(list(map(abs,chords)),.95),
            samples=samples))
    return dict(source_layer=LAYER,source_crs="EPSG:7791",sample_step_m=SAMPLE_STEP,
        maximum_cross_section_half_span_m=HALF_SPAN,source_fields=fields,
        valid_polygons=len(areas),invalid_polygons=invalid,empty_polygons=empty,
        boundary_vertices=vertex_count,nonzero_boundary_z_vertices=nonzero,
        sections=result,sample_count=count,polygon_span_not_carriageway_width=True,
        boundary_chord_is_not_camber=True,road_width_verified=False,camber_verified=False,vertical_datum_verified=False,
        collision_surface_generated=False,world_compiler_admitted=False)

def summary(receipt):
    return {**receipt,"sections":[{k:v for k,v in r.items() if k!="samples"} for r in receipt["sections"]]}

# SPDX-License-Identifier: GPL-3.0-only
"""Classify source-height disagreement without altering or admitting either source."""
import math
from collections import defaultdict
import numpy as np
from osgeo import ogr,osr

# Diagnostic region only: 2 km square in DBGT projected coordinates around Piazza Vecchia.
# Anchor: https://www.visitbergamo.net/en/oggetto/piazza-vecchia/
ANCHOR_LON_LAT=(9.662792,45.704150)
HALF_WINDOW_M=1000
CELL_M=250
THRESHOLDS=(0.5,1.0,2.0,5.0,10.0,20.0)
CATEGORY_FIELDS=("PT_QUO_SED","PT_QUO_RIL","PT_QUO_SCA","FONTE","SCALA","MD_UPDSTY")
MAX_CATEGORIES=128
# Regione Lombardia class 050102, PT_QUO_SED, official coded-value domain.
# https://www.cartografia.servizirl.it/arcgis5/rest/services/BaseMap/DBGT_Strato05_Orografia/MapServer/32?f=pjson
GROUND_CODES=frozenset(("01","0101","0102","0103","0104"))
def surface_group(code):
    if code in GROUND_CODES:return "ground"
    if code=="0301":return "structure_foot"
    if code=="0302":return "roof_or_eaves"
    if code=="03":return "unspecified_structure"
    if code=="02":return "water"
    return "other_or_unknown"

def category(value):
    if value is None or not str(value).strip():
        return "<missing>"
    text=str(value).strip()
    if len(text)>120:
        raise ValueError("unexpected category length")
    return text

def summarize(values):
    a=np.asarray(values,dtype=np.float64)
    if a.size==0:
        return dict(count=0,median_signed=None,median_absolute=None,p95_absolute=None,
                    rmse=None,max_absolute=None,above={str(v):0 for v in THRESHOLDS})
    if not np.isfinite(a).all():
        raise ValueError("nonfinite residual")
    mag=np.abs(a)
    return dict(count=int(a.size),median_signed=float(np.median(a)),
                median_absolute=float(np.median(mag)),p95_absolute=float(np.percentile(mag,95)),
                rmse=float(np.sqrt(np.mean(a*a))),max_absolute=float(mag.max()),
                above={str(v):int((mag>v).sum()) for v in THRESHOLDS})

def local_sample(grid,gt,x,y):
    # Derivative of the bilinear source patch, expressed in source units per grid unit.
    c=(x-gt[0])/gt[1]-.5
    r=(y-gt[3])/gt[5]-.5
    if not math.isfinite(c) or not math.isfinite(r):
        return None
    i,j=math.floor(c),math.floor(r)
    if i<0 or j<0 or i+1>=grid.shape[1] or j+1>=grid.shape[0]:
        return None
    a=grid[j:j+2,i:i+2]
    if not np.isfinite(a).all():
        return None
    u,v=c-i,r-j
    height=(1-v)*((1-u)*a[0,0]+u*a[0,1])+v*((1-u)*a[1,0]+u*a[1,1])
    dx=((1-v)*(a[0,1]-a[0,0])+v*(a[1,1]-a[1,0]))/gt[1]
    dy=((1-u)*(a[1,0]-a[0,0])+u*(a[1,1]-a[0,1]))/gt[5]
    return float(height),math.hypot(dx,dy)

def slope_class(g):
    if g<.05:return "0_to_5_percent"
    if g<.15:return "5_to_15_percent"
    if g<.30:return "15_to_30_percent"
    return "30_percent_or_more"

def anchor_xy():
    src=osr.SpatialReference();dst=osr.SpatialReference()
    if src.ImportFromEPSG(4326)!=0 or dst.ImportFromEPSG(7791)!=0:
        raise ValueError("anchor CRS unavailable")
    for s in (src,dst):
        s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    opts=osr.CoordinateTransformationOptions()
    opts.SetBallparkAllowed(False)
    opts.SetAreaOfInterest(9.5,45.5,10.0,45.9)
    tr=osr.CreateCoordinateTransformation(src,dst,opts)
    if tr is None:raise ValueError("anchor operation unavailable")
    x,y,_=tr.TransformPoint(*ANCHOR_LON_LAT)
    if not math.isfinite(x) or not math.isfinite(y):raise ValueError("invalid anchor")
    return x,y

def classify(records,grid,gt,anchor,max_points=100_000,district=None):
    grouped={f:defaultdict(list) for f in CATEGORY_FIELDS}
    slopes=defaultdict(list)
    cells=defaultdict(list)
    overall=[];inside=[];outside=[];attribute_deltas=[]
    mismatches=missing_attribute=unmatched=processed=0
    worst=[]
    semantic=defaultdict(list)
    district_groups=defaultdict(list)
    district_inside=[];district_outside=[]
    for rec in records:
        processed+=1
        if processed>max_points:raise ValueError("point budget exceeded")
        x,y,z=rec["xyz"]
        if not all(math.isfinite(v) for v in (x,y,z)):raise ValueError("nonfinite point")
        q=rec.get("height_attribute")
        if q is None:
            missing_attribute+=1
        else:
            q=float(q)
            if not math.isfinite(q):raise ValueError("nonfinite height attribute")
            delta=q-z
            attribute_deltas.append(delta)
            mismatches+=abs(delta)>0.001
        sampled=local_sample(grid,gt,x,y)
        if sampled is None:
            unmatched+=1;continue
        h,slope=sampled
        err=z-h
        overall.append(err)
        group=surface_group(category(rec["categories"].get("PT_QUO_SED")))
        semantic[group].append(err)
        if district is not None:
            pt=ogr.Geometry(ogr.wkbPoint)
            pt.AddPoint_2D(x,y)
            if district.Intersects(pt):
                district_inside.append(err)
                district_groups[group].append(err)
            else:
                district_outside.append(err)
        is_inside=abs(x-anchor[0])<=HALF_WINDOW_M and abs(y-anchor[1])<=HALF_WINDOW_M
        (inside if is_inside else outside).append(err)
        slopes[slope_class(slope)].append(err)
        cell=(math.floor(x/CELL_M)*CELL_M,math.floor(y/CELL_M)*CELL_M)
        cells[cell].append(err)
        for f,value in rec["categories"].items():
            if f not in grouped:raise ValueError("unexpected category")
            d=grouped[f]
            d[category(value)].append(err)
            if len(d)>MAX_CATEGORIES:raise ValueError("category budget exceeded")
        if abs(err)>10:
            worst.append(dict(fid=rec["fid"],x=x,y=y,source_z=z,terrain=h,
                residual=err,inside_diagnostic_window=is_inside,categories=rec["categories"]))
    if not overall:raise ValueError("no matched spot heights")
    if len(inside)+len(outside)!=len(overall):raise ValueError("region accounting mismatch")
    by_grid=[dict(east_min=x,north_min=y,**summarize(v)) for (x,y),v in sorted(cells.items())]
    worst.sort(key=lambda r:(-abs(r["residual"]),r["fid"]))
    if sum(map(len,semantic.values()))!=len(overall):
        raise ValueError("surface accounting mismatch")
    if district is not None and len(district_inside)+len(district_outside)!=len(overall):
        raise ValueError("district accounting mismatch")
    return dict(surface_semantics={k:summarize(v) for k,v in sorted(semantic.items())},
        official_district=None if district is None else dict(
            id=109,inside=summarize(district_inside),outside=summarize(district_outside),
            inside_surface_semantics={k:summarize(v) for k,v in sorted(district_groups.items())},
            game_scope_approved=False),
        frame_hypothesis="EPSG:7791 numeric alignment only",
        processed=processed,unmatched=unmatched,overall=summarize(overall),
        diagnostic_window=dict(anchor_lon_lat=list(ANCHOR_LON_LAT),anchor_dbgt_xy=list(anchor),
            half_width_m=HALF_WINDOW_M,official_boundary=False,inside=summarize(inside),outside=summarize(outside)),
        grid_cell_size_m=CELL_M,grid_cells=by_grid,
        slope_groups={k:summarize(v) for k,v in sorted(slopes.items())},
        source_category_groups={f:{k:summarize(v) for k,v in sorted(d.items())} for f,d in grouped.items() if d},
        height_attribute_vs_geometry_z=dict(missing=missing_attribute,above_one_millimetre=int(mismatches),
            residual_definition="PT_QUO_Q minus geometry Z",**summarize(attribute_deltas)),
        largest_residuals=worst[:100],large_residual_count=len(worst),
        source_modified=False,crs_assigned=False,vertical_datum_verified=False,
        geometry_validated=False,world_compiler_admitted=False)

def inspect(ds,grid,gt,district=None):
    layer=ds.GetLayerByName("PT_QUO")
    if layer is None:raise ValueError("expected primary PT_QUO layer")
    ref=layer.GetSpatialRef()
    expected=osr.SpatialReference();expected.ImportFromEPSG(7791)
    if ref is None:raise ValueError("spot layer CRS missing")
    ref=ref.Clone()
    for s in (ref,expected):s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    if not ref.IsSame(expected):raise ValueError("unexpected spot layer CRS")
    definition=layer.GetLayerDefn()
    fields={definition.GetFieldDefn(i).GetName().upper():i for i in range(definition.GetFieldCount())}
    active=[f for f in CATEGORY_FIELDS if f in fields]
    def records():
        layer.ResetReading()
        for f in layer:
            g=f.GetGeometryRef()
            if g is None or g.IsEmpty() or ogr.GT_Flatten(g.GetGeometryType())!=ogr.wkbPoint or not ogr.GT_HasZ(g.GetGeometryType()):
                raise ValueError("unexpected spot geometry")
            yield dict(fid=f.GetFID(),xyz=tuple(g.GetPoint(0)[:3]),
                height_attribute=f.GetField(fields["PT_QUO_Q"]) if "PT_QUO_Q" in fields else None,
                categories={k:category(f.GetField(fields[k])) for k in active})
    result=classify(records(),grid,gt,anchor_xy(),district=district)
    result["available_category_fields"]=active
    result["height_attribute_available"]="PT_QUO_Q" in fields
    return result

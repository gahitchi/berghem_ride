# SPDX-License-Identifier: GPL-3.0-only
"""Independent pinned DBGT road-element survey intake for BR-01.
Original Z is retained; transformation is explicitly horizontal only.
Uninterpreted attributes do not establish road material, grade or connectivity.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import tempfile
from osgeo import ogr,gdal,osr
from geo.archive import digest,extract
from geo.cross_reference import PIN_DBGT,srs
from geo.road_reference import named_paths,envelope,audit_matches,MAX_IDS,MAX_VERTICES

LAYER="EL_STR"
def transform_xy():
    opts=osr.CoordinateTransformationOptions()
    opts.SetBallparkAllowed(False)
    opts.SetAreaOfInterest(9.5,45.5,10.0,45.9)
    tr=osr.CreateCoordinateTransformation(srs(7791),srs(32632),opts)
    if tr is None:raise ValueError("horizontal operation unavailable")
    return tr

def lines(g):
    kind=ogr.GT_Flatten(g.GetGeometryType())
    if not ogr.GT_HasZ(g.GetGeometryType()):
        raise ValueError("road geometry has no Z")
    if kind==ogr.wkbLineString:
        if g.GetPointCount()<2:raise ValueError("short road line")
        yield g
    elif kind==ogr.wkbMultiLineString:
        for i in range(g.GetGeometryCount()):
            yield from lines(g.GetGeometryRef(i))
    else:raise ValueError("unexpected road geometry family")

def inspect(ds,paths,max_features=MAX_IDS,middle=None):
    layer=ds.GetLayerByName(LAYER)
    if layer is None:raise ValueError("missing DBGT EL_STR")
    actual=layer.GetSpatialRef()
    if actual is None:raise ValueError("missing road CRS")
    actual=actual.Clone();actual.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    if not actual.IsSame(srs(7791)):raise ValueError("unexpected DBGT road CRS")
    tr=transform_xy()
    # Read full city layer within explicit feature/vertex budgets; filter after transformation
    # to avoid treating different projected realizations as exactly interchangeable.
    bounds=envelope(paths)
    xmin,ymin,xmax,ymax=bounds
    definition=layer.GetLayerDefn()
    fields=[definition.GetFieldDefn(i).GetName() for i in range(definition.GetFieldCount())]
    candidates=[];scanned=vertices=missing=0
    domains={k:Counter() for k in fields if k.upper().startswith("EL_STR") and not k.upper().endswith("ID")}
    for f in layer:
        scanned+=1
        if scanned>max_features:raise ValueError("DBGT road feature budget exceeded")
        g=f.GetGeometryRef()
        if g is None or g.IsEmpty():
            missing+=1;continue
        output=[]
        for line in lines(g):
            points=[]
            for i in range(line.GetPointCount()):
                vertices+=1
                if vertices>MAX_VERTICES:raise ValueError("DBGT road vertex budget exceeded")
                x,y,z=line.GetPoint(i)[:3]
                if not all(math.isfinite(v) for v in (x,y,z)):raise ValueError("nonfinite DBGT road point")
                tx,ty,_=tr.TransformPoint(x,y)
                if not all(math.isfinite(v) for v in (tx,ty)):raise ValueError("invalid projected point")
                points.append([tx,ty,z])
            if min(p[0] for p in points)<=xmax and max(p[0] for p in points)>=xmin and min(p[1] for p in points)<=ymax and max(p[1] for p in points)>=ymin:
                output.append(points)
        if not output:continue
        for k,c in domains.items():
            value=str(f.GetField(k))
            if len(c)<128 or value in c:c[value]+=1
        # Do not translate unverified local attribute codes into municipal coded domains.
        candidates.append(dict(attributes={"OBJECTID":f.GetFID(),"Tipo_ElementoStradale":None,
                                           "Fondo":None,"Sede":None},geometry={"paths":output}))
    if not candidates:raise ValueError("no DBGT road elements in corridor envelope")
    r=audit_matches(paths,candidates)
    from geo.road_profile import profile
    r['candidate_profile']=profile(paths,candidates)
    if middle is not None:
        from geo.ordered_profile import build_profile
        r['ordered_profile']=build_profile(middle,candidates)
        from geo.sequence_match import audit as sequence_audit
        r['sequence_hypothesis']=sequence_audit(middle,candidates)
        from geo.road_surfaces import inspect as inspect_surfaces
        r['surface_evidence']=inspect_surfaces(ds,middle)
    r.update(layer=LAYER,source_crs="EPSG:7791",comparison_crs="EPSG:32632",
             horizontal_transform_only=True,source_z_preserved=True,
             scanned_features=scanned,scanned_vertices=vertices,empty_source_geometries=missing,
             source_fields=fields,raw_attribute_counts={k:dict(v) for k,v in domains.items()},
             road_types_interpreted=False,road_identity_verified=False)
    return r

def audit(archive,named,middle=None):
    paths=named_paths(named)
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"dbgt.gpkg"
        source=extract(archive,"dbgt.gpkg",path,max_bytes=768*1024*1024)
        if source["sha256"]!=PIN_DBGT:raise ValueError("DBGT primary member changed")
        ds=gdal.OpenEx(str(path),gdal.OF_VECTOR|gdal.OF_READONLY,allowed_drivers=["GPKG"])
        if ds is None:raise ValueError("unreadable DBGT source")
        result=inspect(ds,paths,middle=middle)
        ds=None
    return dict(result,member_sha256=source["sha256"],archive_sha256=source["archive_sha256"])

def main():
    p=argparse.ArgumentParser()
    p.add_argument("archive",type=Path);p.add_argument("named",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--topology",type=Path)
    a=p.parse_args()
    middle=None
    if a.topology:
        import hashlib
        topology=json.loads(a.topology.read_text())
        if not topology["source_inspected"] or topology["named_response_sha256"]!=hashlib.sha256(a.named.read_bytes()).hexdigest():
            raise ValueError("named topology source mismatch")
        middle=topology["ordered_middle_candidate"]
        if middle is None:raise ValueError("ordered middle unavailable")
    r=audit(a.archive,json.loads(a.named.read_text()),middle=middle)
    if a.topology:r["topology_receipt_sha256"]=digest(a.topology)
    a.output.write_text(json.dumps(r,sort_keys=True,indent=2,allow_nan=False)+"\n")
    from geo.road_profile import summary
    compact={k:v for k,v in r.items() if k not in ("raw_attribute_counts","candidate_profile","ordered_profile","sequence_hypothesis","surface_evidence")}
    compact["candidate_profile_summary"]=summary(r["candidate_profile"])
    if "ordered_profile" in r:
        from geo.ordered_profile import summary as ordered_summary
        compact["ordered_profile_summary"]=ordered_summary(r["ordered_profile"])
    if "sequence_hypothesis" in r:
        from geo.sequence_match import summary as sequence_summary
        compact["sequence_hypothesis_summary"]=sequence_summary(r["sequence_hypothesis"])
    if "surface_evidence" in r:
        from geo.road_surfaces import summary as surface_summary
        compact["surface_evidence_summary"]=surface_summary(r["surface_evidence"])
    print(json.dumps(compact,sort_keys=True,allow_nan=False))
if __name__=="__main__":
    main()

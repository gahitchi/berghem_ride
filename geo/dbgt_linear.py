# SPDX-License-Identifier: GPL-3.0-only
"""Surveyed linear structures and poles; preserve evidence without dimensions."""
import math
from osgeo import ogr
import shapely
from shapely.geometry import LineString,Point,box
from geo.br01_corridor import get_layer
from geo.dbgt_roads import lines
from geo.br01_roadside import source_local

def collect(ds,bounds,origin):
    window=box(*bounds)
    rows=[];points=[];rejected=[];missing=[];count=vertices=0
    for name in ("EL_DIV_EL_DIV_TRA_SG","PALO"):
        if ds.GetLayerByName(name) is None:
            missing.append(name);continue
        try:layer=get_layer(ds,name)
        except ValueError as exc:
            missing.append(name+": "+str(exc));continue
        layer.SetSpatialFilterRect(*bounds)
        for f in layer:
            count+=1
            if count>12000:raise ValueError("linear evidence feature budget")
            fid=f.GetFID()
            try:
                g=f.GetGeometryRef()
                if g is None or g.IsEmpty() or not ogr.GT_HasZ(g.GetGeometryType()):
                    raise ValueError("source geometry lacks XYZ")
                attrs={f.GetDefnRef().GetFieldDefn(i).GetName():str(f.GetField(i)) for i in range(f.GetFieldCount())}
                if any(len(v)>1024 for v in attrs.values()):raise ValueError("source attribute budget")
                if name=="PALO":
                    if ogr.GT_Flatten(g.GetGeometryType())!=ogr.wkbPoint:raise ValueError("not a pole point")
                    xyz=list(g.GetPoint(0)[:3])
                    if not window.covers(Point(*xyz[:2])):continue
                    points.append({"id":[name,fid],"p":source_local(xyz,origin),"kind":"pole_unknown",
                                   "source_xyz":xyz,"source_attributes":attrs})
                    continue
                parts=[]
                for line in lines(g):
                    xyz=[list(line.GetPoint(i)[:3]) for i in range(line.GetPointCount())]
                    vertices+=len(xyz)
                    if vertices>100000:raise RuntimeError("linear evidence vertex budget")
                    if not all(math.isfinite(v) for p in xyz for v in p):raise ValueError("nonfinite XYZ")
                    shape=LineString([p[:2] for p in xyz])
                    if not shape.is_valid or shape.length<=0:raise ValueError("invalid source line")
                    if window.intersects(shape):
                        parts.append({"source_xyz":xyz,"local_xyz":[source_local(p,origin) for p in xyz]})
                if parts:rows.append({"id":[name,fid],"parts":parts,"source_attributes":attrs})
            except (ValueError,shapely.errors.GEOSException) as exc:
                rejected.append({"layer":name,"fid":fid,"reason":str(exc)[:240]})
        layer.SetSpatialFilter(None)
    rows.sort(key=lambda r:r["id"]);points.sort(key=lambda r:r["id"])
    return {"lines":rows,"points":points,"rejected":rejected,"missing_layers":missing,
            "scanned_features":count,"scanned_line_vertices":vertices,
            "source_classification_verified":False,"dimensions_verified":False,
            "collision_enabled":False,"production_admitted":False}

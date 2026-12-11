# SPDX-License-Identifier: GPL-3.0-only
"""Evidence-only landmark candidate inventory. Never assigns landmark identity."""
import math
from osgeo import ogr,osr
from geo.world_mesh import sha256
from shapely.geometry import Point

RADIUS_M=45.
MAX_FEATURES=4096
MAX_CANDIDATES=64
MAX_SOURCE_VERTICES=200000
PORTIONS={"01":"ground_supported","03":"portico_ceiling_base_semantics_unresolved","04":"underpass_intrados"}

def locators(zone):
    e0,n0,e1,n1=zone["bounds"]
    src=osr.SpatialReference();dst=osr.SpatialReference()
    src.ImportFromEPSG(4326);dst.ImportFromEPSG(7791)
    for s in (src,dst):s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    op=osr.CoordinateTransformation(src,dst)
    out={}
    for lm in zone["landmarks"]:
        rows=[]
        sources=[
            ("registered",lm.get("locator_wgs84_lon_lat"),lm.get("locator_source")),
            ("alternative",lm.get("other_locator",{}).get("lon_lat"),lm.get("other_locator",{}).get("source"))]
        extra=lm.get("additional_locators",[])
        if not isinstance(extra,list) or len(extra)>8:raise ValueError("additional locator budget")
        sources.extend((p["id"],p["lon_lat"],p["source"]) for p in extra)
        for key,pair,url in sources:
            if pair is None:continue
            lon,lat=pair
            e,n,*_=op.TransformPoint(lon,lat)
            if not all(math.isfinite(x) for x in (e,n)) or not (e0<=e<=e1 and n0<=n<=n1):
                raise ValueError("landmark locator outside registered zone: "+lm["id"])
            rows.append({"kind":key,"source":url,"lon_lat":pair,"east_north":[e,n]})
        out[lm["id"]]=rows
    return out

class Inventory:
    def __init__(self,zone,origin):
        self.zone=zone
        self.origin=origin
        self.locators=locators(zone)
        self.rows=[]
        self.source_vertices=0
    def add(self,layer,fid,shape,geometry,attrs,rings):
        if len(self.rows)>=MAX_FEATURES:raise ValueError("zone feature inventory budget")
        e,n,h=self.origin
        distances={}
        for lm,ls in self.locators.items():
            ds=[float(shape.distance(Point(*p["east_north"]))) for p in ls]
            if ds and min(ds)<=RADIUS_M:distances[lm]=ds
        # Keep every selected valid feature: changing a locator must not
        # discard potentially relevant original geometry.
        # Retain exact ring XYZ observations, even for an outline-only
        # feature. No point elevations inferred from the flattened footprint.
        xyz=[]
        if ogr.GT_HasZ(geometry.GetGeometryType()):
            kind=ogr.GT_Flatten(geometry.GetGeometryType())
            polygons=[geometry] if kind==ogr.wkbPolygon else [geometry.GetGeometryRef(i) for i in range(geometry.GetGeometryCount())] if kind==ogr.wkbMultiPolygon else []
            for p in polygons:
                rr=[]
                for i in range(p.GetGeometryCount()):
                    ring=p.GetGeometryRef(i)
                    self.source_vertices+=ring.GetPointCount()
                    if self.source_vertices>MAX_SOURCE_VERTICES:raise ValueError("zone source vertex budget")
                    coords=[list(ring.GetPoint(j)[:3]) for j in range(ring.GetPointCount())]
                    if not all(math.isfinite(v) for pt in coords for v in pt):
                        raise ValueError("nonfinite original zone vertex")
                    rr.append(coords)
                xyz.append(rr)
        row={"layer":layer,"fid":fid,"bounds_east_north":list(shape.bounds),
             "source_geometry_wkb_sha256":sha256(bytes(geometry.ExportToIsoWkb())),
             "original_polygon_rings_east_north_z":xyz,
             "portion_semantics":PORTIONS.get(str(attrs.get("UN_VOL_POR"))) if layer=="UN_VOL" else None,
             "footprint_area_m2":float(shape.area),"source_z_range":list(geometry.GetEnvelope3D()[4:6]),
             "local_rings_xz":rings,"locator_distances_m":distances,
             "attributes":{k:str(v) if v is not None else None for k,v in attrs.items()},
             "status":"pending","compiled_parts":[],"identity_confirmed":False}
        self.rows.append(row)
        return row
    def report(self):
        landmarks=[]
        for lm in self.zone["landmarks"]:
            k=lm["id"];ls=self.locators[k]
            candidates=sorted((r for r in self.rows if k in r["locator_distances_m"]),
                              key=lambda r:(min(r["locator_distances_m"][k]),r["layer"],r["fid"]))
            # Preserve the complete feature inventory separately; shortlist only.
            def brief(r):
                return {"layer":r["layer"],"fid":r["fid"],"status":r["status"],
                        "portion_semantics":r["portion_semantics"],
                        "distances_m":r["locator_distances_m"][k]}
            by_layer={}
            for r in candidates:
                by_layer.setdefault(r["layer"],[]).append(brief(r))
            landmarks.append({"id":k,"locators":ls,"identity_confirmed":False,
                              "candidate_count":len(candidates),
                              "candidate_counts_by_layer":{layer:len(rows) for layer,rows in by_layer.items()},
                              "candidates_by_layer":{layer:rows[:MAX_CANDIDATES] for layer,rows in by_layer.items()},
                              "candidates":[brief(r) for r in candidates[:MAX_CANDIDATES]]})
        return {"schema_version":1,"zone_id":self.zone["id"],"origin_east_north_height":list(self.origin),
                "source_member_sha256":self.zone["source_member_sha256"],"locator_radius_m":RADIUS_M,
                "landmarks":landmarks,"features":self.rows,"feature_inventory_scope":"all_valid_selected_polygons",
                "identity_confirmed":False,
                "production_admitted":False}

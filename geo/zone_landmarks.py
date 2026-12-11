# SPDX-License-Identifier: GPL-3.0-only
"""Evidence-only landmark candidate inventory. Never assigns landmark identity."""
import math
from osgeo import osr
from shapely.geometry import Point

RADIUS_M=45.
MAX_FEATURES=4096
MAX_CANDIDATES=64

def locators(zone):
    e0,n0,e1,n1=zone["bounds"]
    src=osr.SpatialReference();dst=osr.SpatialReference()
    src.ImportFromEPSG(4326);dst.ImportFromEPSG(7791)
    for s in (src,dst):s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    op=osr.CoordinateTransformation(src,dst)
    out={}
    for lm in zone["landmarks"]:
        rows=[]
        for key,pair,url in (
            ("registered",lm.get("locator_wgs84_lon_lat"),lm.get("locator_source")),
            ("alternative",lm.get("other_locator",{}).get("lon_lat"),lm.get("other_locator",{}).get("source"))):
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
    def add(self,layer,fid,shape,geometry,attrs,rings):
        if len(self.rows)>=MAX_FEATURES:raise ValueError("zone feature inventory budget")
        e,n,h=self.origin
        distances={}
        for lm,ls in self.locators.items():
            ds=[float(shape.distance(Point(*p["east_north"]))) for p in ls]
            if ds and min(ds)<=RADIUS_M:distances[lm]=ds
        if not distances:return None
        row={"layer":layer,"fid":fid,"bounds_east_north":list(shape.bounds),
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
            landmarks.append({"id":k,"locators":ls,"identity_confirmed":False,
                              "candidate_count":len(candidates),
                              "candidates":[{"layer":r["layer"],"fid":r["fid"],"status":r["status"],
                                             "distances_m":r["locator_distances_m"][k]}
                                            for r in candidates[:MAX_CANDIDATES]]})
        return {"schema_version":1,"zone_id":self.zone["id"],"origin_east_north_height":list(self.origin),
                "source_member_sha256":self.zone["source_member_sha256"],"locator_radius_m":RADIUS_M,
                "landmarks":landmarks,"features":self.rows,"identity_confirmed":False,
                "production_admitted":False}

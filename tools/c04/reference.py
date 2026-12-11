#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""C04 D0: independent reference layers, not a game-world compiler.

Read the pinned DBGT package and a small dated OpenStreetMap snapshot.
Keep the datasets separate. Produce QGIS-ready EPSG:7791 GeoPackages
and a diagnostic geometry comparison, never a fused source database.
"""
import argparse
import datetime
import hashlib
import json
import math
from pathlib import Path
import tempfile
import subprocess
import xml.etree.ElementTree as ET

from osgeo import ogr,osr
import shapely
from shapely.geometry import LineString,Polygon,Point,box
from shapely.ops import unary_union
from geo.archive import extract
from geo.world_collection import DBGT,read_bounded

# Broad discovery window only. Intentionally NOT a frozen reconstruction
# extent. Includes old core, approach and surrounding mapped street names.
WINDOW=(550950.,5061380.,551550.,5062000.)
OLD_CORE=(551120.,5061520.,551340.,5061740.)
# MU_DIV and MU_SOS are attribute-only tables in the pinned DBGT.
# Keep the actual spatial surface layers; no invented CLASSREF join.
LAYERS=("AC_VEI","AC_PED","UN_VOL","MU_DIV_MU_DIV_SUP","MU_SOS_MSOS_SUP","ALBERO","PALO")
OSM_LIMIT=12*1024*1024
MAX_FEATURES=20000
API="https://api.openstreetmap.org/api/0.6/map"
ATTRIBUTION="© OpenStreetMap contributors — https://www.openstreetmap.org/copyright"
ORTHO="https://territorio.comune.bergamo.it/arcgis/rest/services/AtlanteBG/Ortofoto2023_CGR/MapServer"
REGIONAL_WMS="https://www.cartografia.servizirl.it/arcgis5/services/BaseMap/Ortofoto2024/ImageServer/WMSServer"

def srs(epsg):
    a=osr.SpatialReference()
    if a.ImportFromEPSG(epsg)!=0:raise ValueError("CRS unavailable")
    a.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return a

def dump(path,value):
    with path.open("x",encoding="utf-8") as f:
        json.dump(value,f,sort_keys=True,indent=2,allow_nan=False);f.write("\n")

def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def osm_url():
    op=osr.CoordinateTransformation(srs(7791),srs(4326))
    e,n,E,N=WINDOW
    points=[op.TransformPoint(x,y) for x in (e,E) for y in (n,N)]
    bounds=[min(p[0] for p in points)-.00002,min(p[1] for p in points)-.00002,
            max(p[0] for p in points)+.00002,max(p[1] for p in points)+.00002]
    return API+"?bbox="+",".join(f"{v:.7f}" for v in bounds)

def acquire(path):
    url=osm_url()
    if path.exists():raise ValueError("refusing to overwrite snapshot")
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        f=Path(tmp)/"source.osm"
        subprocess.run(["curl","--fail","--silent","--show-error","--proto","=https",
                        "--connect-timeout","15","--max-time","60","--max-filesize",str(OSM_LIMIT),
                        "--user-agent","BergamoRide-C04-reference-audit (github.com/gahitchi/berghem_ride)",
                        "--output",str(f),url],check=True)
        parse_osm(f)
        import os
        os.link(f,path)
    dump(path.with_suffix(".receipt.json"),{"source":url,"retrieved_at_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "sha256":digest(path),"bytes":path.stat().st_size,"license":"ODbL-1.0","attribution":ATTRIBUTION})

def tags(el):
    out={}
    for t in el.findall("tag"):
        key=t.attrib["k"];value=t.attrib["v"]
        if key in out or len(key)>256 or len(value)>2048:raise ValueError("OSM tag budget")
        out[key]=value
    return out

def parse_osm(path):
    raw=read_bounded(path,OSM_LIMIT)
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():raise ValueError("XML declarations prohibited")
    root=ET.fromstring(raw)
    if root.tag!="osm" or root.get("version")!="0.6":raise ValueError("not OSM 0.6")
    op=osr.CoordinateTransformation(srs(4326),srs(7791))
    nodes={};meta={};ways=[];relations=0
    for el in root:
        if el.tag=="node":
            i=int(el.attrib["id"]);lon=float(el.attrib["lon"]);lat=float(el.attrib["lat"])
            if i in nodes or not -180<=lon<=180 or not -90<=lat<=90 or len(nodes)>=50000:
                raise ValueError("invalid or excessive OSM nodes")
            e,n,*_=op.TransformPoint(lon,lat)
            if not all(math.isfinite(x) for x in (e,n)):raise ValueError("invalid projected node")
            nodes[i]=(e,n)
            t=tags(el)
            if t:meta[i]=(t,el.get("timestamp"),el.get("version"))
        elif el.tag=="way":ways.append(el)
        elif el.tag=="relation":relations+=1
        elif el.tag not in ("bounds","note","meta"):raise ValueError("unexpected OSM element")
    if len(ways)>MAX_FEATURES or relations>MAX_FEATURES:raise ValueError("OSM element budget")
    win=box(*WINDOW)
    roads=[];buildings=[];places=[];omissions=[];seen=set()
    for el in ways:
        i=int(el.attrib["id"]);t=tags(el)
        if i in seen:raise ValueError("duplicate OSM way")
        seen.add(i)
        if not ("highway" in t or "building" in t or "building:part" in t or
                "historic" in t or t.get("name")):continue
        refs=[int(n.attrib["ref"]) for n in el.findall("nd")]
        if len(refs)>10000:raise ValueError("OSM way node budget")
        if len(refs)<2 or any(n not in nodes for n in refs):
            omissions.append({"way":i,"reason":"incomplete_nodes"});continue
        coords=[nodes[n] for n in refs]
        info={"osm_id":i,"osm_type":"way","timestamp":el.get("timestamp"),"version":el.get("version"),"tags":t}
        if "highway" in t and t.get("area")!="yes":
            line=LineString(coords)
            if line.is_valid and line.length>0 and line.intersects(win):roads.append((line,info))
        if ("building" in t or "building:part" in t or "historic" in t or t.get("area")=="yes") and refs[0]==refs[-1] and len(refs)>=4:
            p=Polygon(coords)
            if not p.is_valid or p.area<=0:
                omissions.append({"way":i,"reason":"invalid_polygon"});continue
            if p.intersects(win):
                if ("building" in t and t["building"]!="no") or ("building:part" in t and t["building:part"]!="no"):
                    buildings.append((p,info))
                elif t.get("name") or "historic" in t:places.append((p.representative_point(),info))
    for i,(t,ts,v) in meta.items():
        if not (t.get("name") or "historic" in t or t.get("highway")=="bus_stop" or "public_transport" in t):continue
        p=Point(nodes[i])
        if win.covers(p):places.append((p,{"osm_id":i,"osm_type":"node","timestamp":ts,"version":v,"tags":t}))
    if not roads or len(roads)+len(buildings)+len(places)>MAX_FEATURES:raise ValueError("empty or oversized OSM reference")
    return {"osm_roads":roads,"osm_buildings":buildings,"osm_places":places}, {"nodes":len(nodes),"ways":len(ways),"relations_not_reconstructed":relations,"omissions":omissions}

def add_field(layer,name,kind):
    if layer.CreateField(ogr.FieldDefn(name,kind))!=0:raise ValueError("field creation failed")

def set_field(f,k,v):
    if v is not None:f.SetField(k,v)

def create_gpkg(path):
    ds=ogr.GetDriverByName("GPKG").CreateDataSource(str(path))
    if ds is None:raise ValueError("GeoPackage creation failed")
    return ds

def write_osm(path,groups):
    ds=create_gpkg(path)
    for name,rows in groups.items():
        kind={"osm_roads":ogr.wkbLineString,"osm_buildings":ogr.wkbPolygon,"osm_places":ogr.wkbPoint}[name]
        layer=ds.CreateLayer(name,srs(7791),kind)
        for k,t in (("osm_id",ogr.OFTInteger64),("osm_type",ogr.OFTString),("name",ogr.OFTString),
                    ("timestamp",ogr.OFTString),("version",ogr.OFTString),("tags_json",ogr.OFTString)):
            add_field(layer,k,t)
        if layer.StartTransaction()!=0:raise ValueError("transaction failed")
        for g,info in rows:
            f=ogr.Feature(layer.GetLayerDefn())
            for k in ("osm_id","osm_type","timestamp","version"):set_field(f,k,info[k])
            set_field(f,"name",info["tags"].get("name"))
            set_field(f,"tags_json",json.dumps(info["tags"],ensure_ascii=False,sort_keys=True))
            if f.SetGeometry(ogr.CreateGeometryFromWkb(g.wkb))!=0 or layer.CreateFeature(f)!=0:raise ValueError("OSM feature write failed")
        if layer.CommitTransaction()!=0:raise ValueError("transaction commit failed")
    ds=None

def copy_dbgt(source,path):
    ds=ogr.Open(str(source),0)
    if ds is None:raise ValueError("DBGT open failed")
    output=create_gpkg(path)
    counts={};polys=[];omissions=[]
    for name in LAYERS:
        layer=ds.GetLayerByName(name)
        if layer is None:raise ValueError("missing expected DBGT layer "+name)
        source_srs=layer.GetSpatialRef()
        if source_srs is None:raise ValueError("missing CRS "+name)
        source_srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        if not source_srs.IsSame(srs(7791)):raise ValueError("unexpected DBGT CRS "+name)
        layer.SetSpatialFilterRect(*WINDOW)
        dst=output.CreateLayer("dbgt_"+name,srs(7791),layer.GetGeomType())
        add_field(dst,"source_fid",ogr.OFTInteger64)
        add_field(dst,"attributes_json",ogr.OFTString)
        add_field(dst,"geometry_sha256",ogr.OFTString)
        counts[name]=0
        if dst.StartTransaction()!=0:raise ValueError("transaction failed")
        for f in layer:
            if sum(counts.values())>=MAX_FEATURES:raise ValueError("DBGT feature budget")
            g=f.GetGeometryRef()
            if g is None or g.IsEmpty():
                omissions.append({"layer":name,"fid":f.GetFID(),"reason":"empty_geometry"});continue
            raw=bytes(g.ExportToIsoWkb())
            q=ogr.Feature(dst.GetLayerDefn())
            q.SetField("source_fid",f.GetFID())
            q.SetField("attributes_json",json.dumps({k:None if v is None else str(v) for k,v in f.items().items()},ensure_ascii=False,sort_keys=True))
            q.SetField("geometry_sha256",hashlib.sha256(raw).hexdigest())
            if q.SetGeometry(g)!=0 or dst.CreateFeature(q)!=0:raise ValueError("DBGT feature write failed")
            counts[name]+=1
            if name=="AC_VEI":
                p=shapely.force_2d(shapely.from_wkb(raw))
                if p.is_valid and not p.is_empty and p.geom_type in ("Polygon","MultiPolygon"):polys.append(p)
                else:omissions.append({"layer":name,"fid":f.GetFID(),"reason":"invalid_road_for_comparison"})
        if dst.CommitTransaction()!=0:raise ValueError("transaction commit failed")
        layer.SetSpatialFilter(None)
    output=None;ds=None
    if not polys:raise ValueError("no valid surveyed road polygons")
    return counts,unary_union(polys),omissions

def compare(groups,road):
    win=box(*WINDOW);old=box(*OLD_CORE)
    named=[];target=[]
    for g,r in groups["osm_roads"]:
        t=r["tags"];name=t.get("name","")
        clipped=g.intersection(win)
        if clipped.length<=0:continue
        item={"osm_id":r["osm_id"],"name":name,"highway":t["highway"],"bridge":t.get("bridge"),"tunnel":t.get("tunnel"),
              "layer":t.get("layer"),"access":t.get("access"),
              "length_m":clipped.length,"inside_old_core_length_m":clipped.intersection(old).length,
              "inside_dbgt_road_length_m":clipped.intersection(road).length}
        if name:named.append(item)
        if "colle aperto" in name.casefold():target.append((clipped,item))
    pois=[{"osm_id":r["osm_id"],"osm_type":r["osm_type"],"name":r["tags"].get("name"),"east_north":[g.x,g.y],
           "inside_old_core":old.covers(g),"tags":r["tags"]} for g,r in groups["osm_places"]
          if any(k in r["tags"].get("name","").casefold() for k in ("colle aperto","marianna","sant'alessandro","sant’alessandro","adalberto"))]
    merged=unary_union([g for g,_ in target]) if target else None
    return {"named_road_segments":named,"colle_aperto_named_segments":[r for _,r in target],
            "colle_aperto_named_bounds":list(merged.bounds) if merged is not None else None,
            "colle_aperto_named_length_m":merged.length if merged is not None else None,
            "colle_aperto_named_inside_old_core_m":merged.intersection(old).length if merged is not None else None,
            "named_landmark_candidates":pois,"dbgt_road_union_area_in_discovery_window_m2":road.intersection(win).area,
            "method":"OSM mapped centreline vs surveyed projected road union; not accuracy or legal access proof"}

def build(archive,snapshot,output):
    output.mkdir(parents=True,exist_ok=False)
    groups,stats=parse_osm(snapshot)
    write_osm(output/"osm-reference.gpkg",groups)
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        source=Path(tmp)/"dbgt.gpkg"
        source_receipt=extract(archive,"dbgt.gpkg",source,max_bytes=768*1024*1024)
        if source_receipt["sha256"]!=DBGT:raise ValueError("DBGT source hash mismatch")
        counts,road,omissions=copy_dbgt(source,output/"dbgt-reference.gpkg")
    report={"scope":"c04_d0_discovery_only","discovery_window_epsg7791":WINDOW,"old_core_epsg7791":OLD_CORE,
            "dbgt_member_sha256":DBGT,"dbgt_archive_sha256":source_receipt["archive_sha256"],
            "dbgt_counts":counts,"dbgt_omissions":omissions,"osm_sha256":digest(snapshot),"osm_counts":{k:len(v) for k,v in groups.items()},
            "osm_parse":stats,"osm_attribution":ATTRIBUTION,"osm_license":"ODbL-1.0",
            "comparison":compare(groups,road),"orthophoto_services":{"municipal_2023":ORTHO,"regional_2024_wms":REGIONAL_WMS},
            "imagery_acquired":False,"imagery_reuse_verified":False,"reference_epoch_verified":False,
            "independent_control_verified":False,"reconstruction_bounds_frozen":False,"production_admitted":False,
            "outputs":{p.name:{"sha256":digest(p),"bytes":p.stat().st_size} for p in output.glob("*.gpkg")}}
    dump(output/"reference.json",report)
    (output/"README.txt").write_text("C04 D0 discovery reference — NOT a verified reconstruction.\n"
      "Load both separate GeoPackages in QGIS; use project EPSG:7791. Compare DBGT roads/footprints with OSM named ways and landmarks.\n"
      "OSM attribution: "+ATTRIBUTION+"; ODbL 1.0. DBGT: Regione Lombardia, CC BY 4.0, selected features with original coordinates.\n"
      "2023 municipal imagery: "+ORTHO+"\n2024 regional WMS (consultation only): "+REGIONAL_WMS+"\n"
      "No imagery included. Keep data separate; review rights before derived assets. Relations not reconstructed.\n"
      "Reference comparison does not establish accuracy, identity, vertical datum or final boundaries.\n",encoding="utf-8")
    print(json.dumps({"dbgt_counts":counts,"osm_counts":report["osm_counts"],
                       "colle_aperto_named_bounds":report["comparison"]["colle_aperto_named_bounds"],
                       "colle_aperto_named_length_m":report["comparison"]["colle_aperto_named_length_m"],
                       "colle_aperto_named_inside_old_core_m":report["comparison"]["colle_aperto_named_inside_old_core_m"],
                       "production_admitted":False},sort_keys=True))
    return report

def self_test():
    from osgeo import gdal
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);p=root/"test.osm"
        op=osr.CoordinateTransformation(srs(7791),srs(4326))
        pts=[op.TransformPoint(x,y) for x,y in ((551200,5061600),(551250,5061600),(551250,5061610),(551200,5061610))]
        p.write_text('<osm version="0.6">'+''.join(f'<node id="{i+1}" lon="{lon}" lat="{lat}"/>' for i,(lon,lat,*_) in enumerate(pts))+
          '<way id="10"><nd ref="1"/><nd ref="2"/><tag k="highway" v="residential"/><tag k="name" v="Largo Colle Aperto"/></way>'+
          '<way id="11"><nd ref="1"/><nd ref="2"/><nd ref="3"/><nd ref="4"/><nd ref="1"/><tag k="building" v="yes"/></way>'+
          '<way id="12"><nd ref="1"/><nd ref="99"/><tag k="highway" v="residential"/></way></osm>')
        groups,stats=parse_osm(p)
        assert len(groups["osm_roads"])==len(groups["osm_buildings"])==1 and len(stats["omissions"])==1
        r=compare(groups,box(551199,5061599,551251,5061601))
        assert abs(r["colle_aperto_named_length_m"]-50)<.01 and r["colle_aperto_named_inside_old_core_m"]>49.99,r
        write_osm(root/"osm.gpkg",groups)
        ds=ogr.Open(str(root/"osm.gpkg"))
        assert ds.GetLayerByName("osm_roads").GetFeatureCount()==1
        assert ds.GetLayerByName("osm_buildings").GetFeatureCount()==1
        ds=None
    print("C04 D0 SELF-TEST PASS (synthetic OSM parser, projection, GeoPackage and comparison only)")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--dbgt-archive",type=Path)
    p.add_argument("--osm",type=Path)
    p.add_argument("--acquire-osm",action="store_true")
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.self_test:self_test();return
    if not a.dbgt_archive or not a.osm or not a.output:p.error("archive, OSM and output required")
    if a.acquire_osm:
        a.osm.parent.mkdir(parents=True,exist_ok=True)
        acquire(a.osm)
    build(a.dbgt_archive,a.osm,a.output)

if __name__=="__main__":
    main()

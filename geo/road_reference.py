# SPDX-License-Identifier: GPL-3.0-only
"""Inspect source road-element XYZ near the user-selected street alignment.
Nearest-road matches and junction proximity are diagnostics, not route admission.
"""
import argparse
from collections import defaultdict, Counter
import hashlib
import json
import math
from pathlib import Path
from urllib.parse import urlencode
from geo.san_vigilio import PRIMARY,TARGETS,normalize,audit as audit_names
from geo.source_probe import fetch

LAYER="https://territorio.comune.bergamo.it/arcgis/rest/services/AtlanteBG/CatastoStrade/MapServer/3"
FIELDS=("OBJECTID","Tipo_ElementoStradale","ClassFunzionale","ClassificaAmministrativa","Stato","Fondo","Sede","Carreggiata")
STEP=5.0
MATCH_RADIUS=5.0
BIN=20.0
MAX_IDS=10000
MAX_VERTICES=500000
EXCLUDED_TYPES={"pedonale","ciclabile"}

def named_paths(data):
    result=audit_names(data)
    if not result["target_streets_present"]:
        raise ValueError("missing primary streets")
    paths=defaultdict(list)
    for f in data["features"]:
        key=TARGETS.get(normalize(f["attributes"]["toponimo"]))
        if key in PRIMARY:
            paths[key].extend(f["geometry"]["paths"])
    return paths

def envelope(paths,padding=40):
    points=[p for rows in paths.values() for line in rows for p in line]
    if not points:raise ValueError("empty corridor")
    xs=[p[0] for p in points];ys=[p[1] for p in points]
    return [min(xs)-padding,min(ys)-padding,max(xs)+padding,max(ys)+padding]

def query_url(**params):
    return LAYER+"/query?"+urlencode(params)

def ids_response(data):
    if data.get("error") or data.get("exceededTransferLimit"):
        raise ValueError("road object ID query failed or truncated")
    ids=data.get("objectIds")
    if not isinstance(ids,list) or not 1<=len(ids)<=MAX_IDS or any(type(i) is not int or i<0 for i in ids) or len(set(ids))!=len(ids):
        raise ValueError("invalid road object ID inventory")
    return sorted(ids)

def read_batch(data,expected):
    sr=data.get("spatialReference",{})
    if data.get("error") or data.get("exceededTransferLimit") or data.get("geometryType")!="esriGeometryPolyline" or sr.get("latestWkid",sr.get("wkid"))!=32632 or data.get("hasZ") is not True:
        raise ValueError("invalid road-element response or CRS: "+json.dumps({k:data.get(k) for k in ("error","exceededTransferLimit","geometryType","spatialReference","hasZ","hasM")} | {"response_keys":sorted(data),"object_id_count":len(data.get("objectIds") or []), "feature_count":len(data.get("features") or [])},sort_keys=True))
    features=data.get("features")
    if not isinstance(features,list):
        raise ValueError("missing road elements")
    ids=[f["attributes"]["OBJECTID"] for f in features]
    if sorted(ids)!=sorted(expected):
        raise ValueError("road-element response differs from requested ID set")
    return features

def batch_query(batch):
    # ArcGIS 10.71 may return an ID-only envelope for objectIds queries.
    # An explicit bounded numeric predicate requests feature records instead.
    if not 1<=len(batch)<=200 or any(type(i) is not int or i<0 for i in batch):
        raise ValueError("invalid feature batch")
    return query_url(where="OBJECTID IN ("+",".join(map(str,batch))+")",
                     outFields=",".join(FIELDS),returnIdsOnly="false",
                     returnCountOnly="false",returnGeometry="true",returnZ="true",
                     returnM="false",outSR=32632,f="json")

def geometry_query(batch,mode):
    if mode=="full":
        return batch_query(batch)
    if mode=="geometry_only":
        return query_url(where="OBJECTID IN ("+",".join(map(str,batch))+")",
            outFields="OBJECTID",returnGeometry="true",returnZ="true",outSR=32632,f="json")
    if mode=="default_geometry":
        return query_url(where="OBJECTID IN ("+",".join(map(str,batch))+")",
            outFields="OBJECTID",returnZ="true",outSR=32632,f="json")
    if mode=="single_object":
        return query_url(objectIds=",".join(map(str,batch)),outFields="OBJECTID",
            returnGeometry="true",returnZ="true",outSR=32632,f="json")
    raise ValueError("unapproved geometry query mode")

def geometry_probe(oid,root):
    diagnostics=[]
    for mode in ("full","geometry_only","default_geometry","single_object"):
        p=root/("probe-"+mode+".json")
        try:
            fetch(geometry_query([oid],mode),p,2*1024*1024,30)
            data=json.loads(p.read_text())
            features=data.get("features") or []
            diagnostic=dict(mode=mode,keys=sorted(data),feature_count=len(features),
                first_feature_keys=sorted(features[0]) if features else [],
                geometry_type=data.get("geometryType"),has_z=data.get("hasZ"),
                spatial_reference=data.get("spatialReference"),error=data.get("error"))
            diagnostics.append(diagnostic)
            print("ROAD_GEOMETRY_PROBE "+json.dumps(diagnostic,sort_keys=True))
            rows=read_batch(data,[oid])
            if not rows[0].get("geometry",{}).get("paths"):
                raise ValueError("geometry paths absent")
            return mode,diagnostics
        except (ValueError,RuntimeError,KeyError,OSError) as exc:
            print("ROAD_GEOMETRY_PROBE_REJECT "+mode+" "+str(exc))
        except Exception as exc:
            print("ROAD_GEOMETRY_PROBE_REJECT "+mode+" "+type(exc).__name__+": "+str(exc))
    raise ValueError("no query mode returned explicit XYZ road geometry; "+json.dumps(diagnostics,sort_keys=True))

def acquire(paths,root):
    bounds=envelope(paths)
    if (bounds[2]-bounds[0])*(bounds[3]-bounds[1])>25_000_000:
        raise ValueError("road query area budget exceeded")
    q=query_url(where="1=1",geometry=",".join(map(str,bounds)),geometryType="esriGeometryEnvelope",
                inSR=32632,spatialRel="esriSpatialRelIntersects",returnIdsOnly="true",f="json")
    p=root/"road-ids.json"
    fetch(q,p,2*1024*1024,60)
    ids=ids_response(json.loads(p.read_text()))
    mode,diagnostics=geometry_probe(ids[0],root)
    features=[];hashes=[]
    for offset in range(0,len(ids),200):
        batch=ids[offset:offset+200]
        q=geometry_query(batch,mode)
        p=root/f"roads-{offset}.json"
        fetch(q,p,16*1024*1024,60)
        raw=p.read_bytes()
        hashes.append(hashlib.sha256(raw).hexdigest())
        rows=read_batch(json.loads(raw),batch)
        if mode!="full":
            # Geometry-only variants lack surface/structure attributes. Fetch those
            # separately and join by exact ID rather than guessing categories.
            ap=root/f"attributes-{offset}.json"
            fetch(query_url(where="OBJECTID IN ("+",".join(map(str,batch))+")",
                            outFields=",".join(FIELDS),returnGeometry="false",f="json"),
                  ap,16*1024*1024,60)
            attr_raw=ap.read_bytes()
            hashes.append(hashlib.sha256(attr_raw).hexdigest())
            attrs=json.loads(attr_raw)
            if attrs.get("error") or attrs.get("exceededTransferLimit"):
                raise ValueError("attribute batch failed")
            items=attrs.get("features") or []
            ids2=[f["attributes"]["OBJECTID"] for f in items]
            if sorted(ids2)!=batch:
                raise ValueError("attribute ID mismatch")
            byid={f["attributes"]["OBJECTID"]:f["attributes"] for f in items}
            for row in rows:
                row["attributes"]=byid[row["attributes"]["OBJECTID"]]
        features.extend(rows)
    return features,dict(query_bounds=bounds,object_ids=len(ids),response_sha256s=hashes,
                         geometry_query_mode=mode,geometry_probe=diagnostics)

def projection(p,a,b):
    dx=b[0]-a[0];dy=b[1]-a[1]
    d=dx*dx+dy*dy
    t=max(0.,min(1.,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/d)) if d else 0.
    x=a[0]+t*dx;y=a[1]+t*dy
    return math.hypot(p[0]-x,p[1]-y),t,(x,y)

def sample_path(path,step=STEP):
    if step<=0:raise ValueError("invalid sample step")
    length=0.;next_s=step
    yield path[0][:2],0.
    for a,b in zip(path,path[1:]):
        d=math.hypot(b[0]-a[0],b[1]-a[1])
        if d==0:continue
        while next_s<length+d:
            t=(next_s-length)/d
            yield [a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])],next_s
            next_s+=step
        length+=d
    if length>0:
        yield path[-1][:2],length

def key_range(lo,hi):
    return range(math.floor(lo/BIN),math.floor(hi/BIN)+1)

class Index:
    def __init__(self,features):
        self.bins=defaultdict(list)
        self.segments=[]
        self.vertex_count=0
        self.types=Counter()
        self.surfaces=Counter()
        self.structures=Counter()
        self.z_available_segments=0
        for feature in features:
            a=feature["attributes"];oid=a["OBJECTID"]
            kind=a.get("Tipo_ElementoStradale");surface=a.get("Fondo");structure=a.get("Sede")
            self.types[str(kind)]+=1;self.surfaces[str(surface)]+=1;self.structures[str(structure)]+=1
            paths=feature.get("geometry",{}).get("paths")
            if not isinstance(paths,list) or not paths:raise ValueError("missing road geometry")
            for path in paths:
                if not isinstance(path,list) or len(path)<2:raise ValueError("invalid road path")
                self.vertex_count+=len(path)
                if self.vertex_count>MAX_VERTICES:raise ValueError("road vertex budget exceeded")
                for p in path:
                    if not isinstance(p,list) or len(p)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) for v in p):
                        raise ValueError("invalid source XYZ")
                    if not (548000<=p[0]<=556000 and 5055000<=p[1]<=5065000):
                        raise ValueError("road vertex outside municipality envelope")
                for p,q in zip(path,path[1:]):
                    h=math.hypot(q[0]-p[0],q[1]-p[1])
                    if h==0:continue
                    z_ok=p[2]!=0 and q[2]!=0
                    self.z_available_segments+=int(z_ok)
                    i=len(self.segments)
                    self.segments.append((p,q,oid,kind,surface,structure,z_ok))
                    xs=key_range(min(p[0],q[0])-MATCH_RADIUS,max(p[0],q[0])+MATCH_RADIUS)
                    ys=key_range(min(p[1],q[1])-MATCH_RADIUS,max(p[1],q[1])+MATCH_RADIUS)
                    if len(xs)*len(ys)>10000:raise ValueError("segment index budget exceeded")
                    for x in xs:
                        for y in ys:self.bins[x,y].append(i)
    def candidates(self,p):
        hits=[]
        for i in self.bins.get((math.floor(p[0]/BIN),math.floor(p[1]/BIN)),()):
            a,b,oid,kind,surface,structure,z_ok=self.segments[i]
            if kind in EXCLUDED_TYPES:continue
            d,t,_=projection(p,a,b)
            if d<=MATCH_RADIUS:
                z=a[2]+t*(b[2]-a[2]) if z_ok else None
                hits.append((d,oid,z,kind,surface,structure))
        hits.sort(key=lambda r:(r[0],r[1]))
        return hits

def quantile(values,q):
    if not values:return None
    a=sorted(values)
    i=(len(a)-1)*q
    lo=math.floor(i);hi=math.ceil(i)
    return a[lo]+(a[hi]-a[lo])*(i-lo)

def audit_matches(paths,features):
    idx=Index(features)
    rows={}
    for key in PRIMARY:
        count=matched=usable=ambiguous=0
        distances=[];heights=[];material=Counter();structure=Counter()
        for path in paths[key]:
            for p,s in sample_path(path):
                count+=1
                hits=idx.candidates(p)
                if not hits:continue
                matched+=1
                d,oid,z,kind,surface,level=hits[0]
                distances.append(d)
                material[str(surface)]+=1;structure[str(level)]+=1
                # Nearby plausible alternatives with divergent heights or structural categories
                # remain ambiguous; do not silently select a deck over a ground road.
                near=[h for h in hits if h[0]<=d+1.0]
                conflict=any(h[5]!=level or (z is not None and h[2] is not None and abs(z-h[2])>.5) for h in near)
                if conflict:ambiguous+=1
                elif z is not None:
                    usable+=1;heights.append(z)
        rows[key]=dict(samples=count,matched_within_5m=matched,unmatched=count-matched,
                       nearest_distance_median_m=quantile(distances,.5),nearest_distance_p95_m=quantile(distances,.95),
                       nonzero_unambiguous_candidate_z=usable,ambiguous=ambiguous,
                       candidate_z_min=min(heights) if heights else None,candidate_z_max=max(heights) if heights else None,
                       nearest_surface_categories=dict(material),nearest_structure_categories=dict(structure))
    joins=[]
    for a,b in zip(PRIMARY,PRIMARY[1:]):
        best=None
        for u,v in ((a,b),(b,a)):
            for line in paths[u]:
                for p in (line[0],line[-1]):
                    for other in paths[v]:
                        for j,(q,r) in enumerate(zip(other,other[1:])):
                            d,t,xy=projection(p,q,r)
                            cand=(d,u,v,p[:2],list(xy),j,t)
                            if best is None or cand[0]<best[0]:best=cand
        d,u,v,p,xy,j,t=best
        joins.append(dict(from_street=a,to_street=b,minimum_endpoint_to_polyline_m=d,
                          endpoint_street=u,other_street=v,endpoint_xy=p,closest_xy=xy,
                          other_segment_index=j,other_fraction=t,connectivity_verified=False))
    return dict(road_elements=len(features),road_vertices=idx.vertex_count,road_segments=len(idx.segments),
                nonzero_z_segments=idx.z_available_segments,element_type_counts=dict(idx.types),
                source_surface_counts=dict(idx.surfaces),source_structure_counts=dict(idx.structures),
                sample_step_m=STEP,match_radius_m=MATCH_RADIUS,street_coverage=rows,
                junction_diagnostics=joins,route_connectivity_verified=False,
                road_elevation_validated=False,vertical_datum_verified=False,
                current_pavement_verified=False,world_compiler_admitted=False,
                interpretation="Nearest candidate is not road identity or proof of connection; no terrain or road source altered. Entire named paths sampled, not clipped route.")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("named",type=Path);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    r={"source_layer":LAYER,"source_inspected":False}
    try:
        paths=named_paths(json.loads(a.named.read_text()))
        features,receipt=acquire(paths,a.output)
        r.update(receipt)
        r.update(audit_matches(paths,features))
        from geo.road_profile import profile,summary
        profiles=profile(paths,features)
        (a.output/"profile.json").write_text(json.dumps(profiles,sort_keys=True,indent=2,allow_nan=False)+"\n")
        r["candidate_profile_summary"]=summary(profiles)
        r["named_response_sha256"]=hashlib.sha256(a.named.read_bytes()).hexdigest()
        r["source_inspected"]=True
    except Exception as e:
        r["error"]=f"{type(e).__name__}: {e}"
    finally:
        (a.output/"receipt.json").write_text(json.dumps(r,sort_keys=True,indent=2,allow_nan=False)+"\n")
        print(json.dumps(r,sort_keys=True,allow_nan=False))
    return 0 if r["source_inspected"] else 1
if __name__=="__main__":
    raise SystemExit(main())

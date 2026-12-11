# SPDX-License-Identifier: GPL-3.0-only
"""Export a local compiled BR-01 map to offline HTML and GLB; stdlib only.

Every face comes from a checked BRMESH payload. No geometry repair, invented
coverage, physics changes, or imagery acquisition. Preserve local outputs.
"""
import argparse
import json
import math
from pathlib import Path
import re
import shutil
import struct
import tempfile
from geo.world_mesh import decode,sha256,MAX_PAYLOAD
from geo.world_collection import read_bounded,DBGT,DTM

LAYERS={
    "terrain":("br01_visual_terrain_overlay","source_mosaic_sha256",DTM,[.25,.36,.19]),
    "road":("br01_experimental_road_riding","source_member_sha256",DBGT,[.25,.26,.28]),
    "pedestrian":("br01_pedestrian_overlay","source_member_sha256",DBGT,[.55,.53,.49]),
    "buildings":("br01_volumetric_building_overlay","source_member_sha256",DBGT,[.67,.61,.52]),
    "walls":("br01_wall_overlay","source_member_sha256",DBGT,[.53,.49,.42]),
    "retaining":("br01_retaining_overlay","source_member_sha256",DBGT,[.46,.45,.40]),
}
MAX_TOTAL_BYTES=128*1024*1024
MAX_TOTAL_TRIANGLES=2_000_000

def checked_mesh(path,row,origin,version):
    data=read_bounded(path,MAX_PAYLOAD)
    q=decode(data)
    if (len(data)!=row.get("payload_bytes") or sha256(data)!=row.get("payload_sha256")
            or q.origin!=tuple(origin) or q.version!=version or not q.triangles
            or len(q.vertices)!=row.get("vertex_count") or len(q.triangles)!=row.get("triangle_count")):
        raise ValueError("mesh identity mismatch: "+str(path))
    return q,len(data)

def collect(road):
    raw=read_bounded(road/"manifest.json",32*1024*1024)
    m=json.loads(raw)
    if (m.get("kind")!=LAYERS["road"][0] or m.get("source_member_sha256")!=DBGT
            or m.get("production_admitted") is not False or m.get("terrain_road_fusion") is not False):
        raise ValueError("not a diagnostic BR-01 riding bundle")
    origin=m["origin_east_north_height"]
    q,total=checked_mesh(road/"mesh.brmesh",m,origin,1)
    groups={"road":[("road",q)]}
    manifest_hashes={"road":sha256(raw)}
    omissions={}
    for layer,(kind,field,expected,_) in LAYERS.items():
        if layer=="road":continue
        root=road/layer
        if not root.exists():
            omissions[layer]="not generated"
            continue
        try:
            raw=read_bounded(root/(layer+".json"),4*1024*1024)
            r=json.loads(raw)
            if (r.get("kind")!=kind or r.get(field)!=expected or r.get("road_payload_sha256")!=m["payload_sha256"]
                    or r.get("origin_east_north_height")!=origin or r.get("production_admitted") is not False
                    or r.get("visual_only") is not True or r.get("collision_enabled") is not False):
                raise ValueError("overlay identity mismatch")
            if layer=="terrain":
                if r.get("horizontal_hypothesis")!="numeric_identity_only" or r.get("vertical_datum_verified") is not False:
                    raise ValueError("terrain registration hypothesis missing")
            rows=r["parts"]
            if not isinstance(rows,list) or len(rows)>64:raise ValueError("part budget")
            seen=set();staged=[];size=0
            for row in rows:
                name=row["id"]
                if not isinstance(name,str) or not re.fullmatch(layer+r"-[0-9]{3}",name) or name in seen:
                    raise ValueError("part identity")
                seen.add(name)
                mesh,n=checked_mesh(root/name/"mesh.brmesh",row,origin,2)
                size+=n
                if size>32*1024*1024 or total+size>MAX_TOTAL_BYTES:raise ValueError("overlay byte budget")
                staged.append((name,mesh))
            if size!=r.get("payload_bytes"):raise ValueError("overlay aggregate size")
            groups[layer]=staged
            manifest_hashes[layer]=sha256(raw)
            total+=size
            if layer=="terrain":
                terrain_ped=r.get("pedestrian_manifest_sha256")
                terrain_buildings=r.get("buildings_manifest_sha256")
        except (OSError,ValueError,TypeError,KeyError) as exc:
            omissions[layer]="rejected: "+str(exc)
    if "terrain" in groups and terrain_ped!=manifest_hashes.get("pedestrian"):
        groups.pop("terrain");manifest_hashes.pop("terrain")
        omissions["terrain"]="pedestrian mask identity mismatch"
    if "terrain" in groups and terrain_buildings is not None and terrain_buildings!=manifest_hashes.get("buildings"):
        groups.pop("terrain");manifest_hashes.pop("terrain")
        omissions["terrain"]="building mask identity mismatch"
    if sum(len(q.triangles) for g in groups.values() for _,q in g)>MAX_TOTAL_TRIANGLES:
        raise ValueError("inspection triangle budget")
    points=[]
    if (road/"roadside.json").exists():
        try:
            raw=read_bounded(road/"roadside.json",4*1024*1024)
            r=json.loads(raw)
            if (r.get("kind")!="br01_roadside_point_inventory" or r.get("source_member_sha256")!=DBGT
                    or r.get("road_payload_sha256")!=m["payload_sha256"] or r.get("origin_east_north_height")!=origin
                    or r.get("production_admitted") is not False or r.get("visual_only") is not True
                    or r.get("collision_enabled") is not False):
                raise ValueError("point inventory identity")
            if not isinstance(r["points"],list) or len(r["points"])>4096:raise ValueError("point budget")
            staged=[];seen=set()
            for row in r["points"]:
                p=row["local_xyz"];s=row["source_xyz"];key=(row["layer"],row["feature_id"])
                if (key in seen or key[0] not in ("ALBERO","MN_ARR","PALO") or type(key[1]) is not int or key[1]<0
                        or len(p)!=3 or len(s)!=3 or not all(math.isfinite(x) for x in p+s)):
                    raise ValueError("point record")
                seen.add(key)
                expected=(s[0]-origin[0],s[2]-origin[2],origin[1]-s[1])
                if s[2]==0 or max(abs(a-b) for a,b in zip(p,expected))>.005:raise ValueError("point transform")
                staged.append({"p":p,"kind":str(row.get("kind_candidate","unknown"))[:32],"id":list(key)})
            points=staged
            manifest_hashes["roadside"]=sha256(raw)
        except (OSError,ValueError,TypeError,KeyError) as exc:
            omissions["roadside"]="rejected: "+str(exc)
    else:omissions["roadside"]="not generated"
    route=m.get("route_guide",{}).get("points_xz_m",[])
    if not isinstance(route,list) or len(route)>4096 or any(not isinstance(p,list) or len(p)!=2 or not all(math.isfinite(x) and abs(x)<=10000 for x in p) for p in route):
        raise ValueError("invalid route guide")
    return m,groups,points,route,manifest_hashes,omissions

def write_glb(path,groups,part_colors=None):
    # Canonical x east, y up, z south is glTF right-handed. No rescaling.
    blob=bytearray();views=[];accessors=[];meshes=[];nodes=[];materials=[]
    def add(data,target):
        while len(blob)%4:blob.append(0)
        i=len(views);views.append({"buffer":0,"byteOffset":len(blob),"byteLength":len(data),"target":target})
        blob.extend(data)
        return i
    for layer in LAYERS:
        if not groups.get(layer):continue
        material=len(materials)
        materials.append({"name":layer+" (provisional)","doubleSided":True,"pbrMetallicRoughness":{
            "baseColorFactor":[*LAYERS[layer][3],1],"metallicFactor":0,"roughnessFactor":.9}})
        for name,q in groups[layer]:
            part_material=material
            if part_colors and name in part_colors:
                color=part_colors[name]
                if len(color)!=3 or any(not math.isfinite(x) or not 0<=x<=1 for x in color):
                    raise ValueError("invalid provisional part color")
                part_material=len(materials)
                materials.append({"name":name+" (provisional)","doubleSided":True,"pbrMetallicRoughness":{
                    "baseColorFactor":[*color,1],"metallicFactor":0,"roughnessFactor":.9}})
            v=b"".join(struct.pack("<3f",*p[:3]) for p in q.vertices)
            t=b"".join(struct.pack("<3I",*f[:3]) for f in q.triangles)
            av=len(accessors)
            accessors.append({"bufferView":add(v,34962),"componentType":5126,"count":len(q.vertices),"type":"VEC3",
                              "min":[min(p[i] for p in q.vertices) for i in range(3)],
                              "max":[max(p[i] for p in q.vertices) for i in range(3)]})
            ai=len(accessors)
            accessors.append({"bufferView":add(t,34963),"componentType":5125,"count":3*len(q.triangles),"type":"SCALAR"})
            nodes.append({"name":name,"mesh":len(meshes)})
            meshes.append({"primitives":[{"attributes":{"POSITION":av},"indices":ai,"material":part_material,"mode":4}]})
    model={"asset":{"version":"2.0","generator":"BergamoRide diagnostic map export"},
           "scene":0,"scenes":[{"nodes":list(range(len(nodes)))}],"nodes":nodes,"meshes":meshes,
           "materials":materials,"buffers":[{"byteLength":len(blob)}],"bufferViews":views,"accessors":accessors}
    j=json.dumps(model,separators=(",",":"),allow_nan=False).encode()
    j+=b" "*((-len(j))%4)
    blob.extend(b"\0"*((-len(blob))%4))
    with path.open("xb") as f:
        f.write(struct.pack("<4sII",b"glTF",2,12+8+len(j)+8+len(blob)))
        f.write(struct.pack("<I4s",len(j),b"JSON"));f.write(j)
        f.write(struct.pack("<I4s",len(blob),b"BIN\0"));f.write(blob)

def write_html(path,groups,points,route,omissions,footprints=None,regional_only=False,terrain_grid=None,survey_lines=None,survey_points=None):
    # Indexed XZ faces from exact decoded payloads. Keep layer groups and
    # source points separate; no basemap, network requests or external JS.
    layers={}
    for key in LAYERS:
        if key not in groups or (key=="terrain" and terrain_grid is not None):continue
        layers[key]=[{"v":[[v[0],v[2]] for v in q.vertices],"t":[list(t[:3]) for t in q.triangles]} for _,q in groups[key]]
    data=json.dumps({"layers":layers,"points":points,"route":route,"omissions":omissions,"footprints":footprints or {},"regional_only":regional_only,"terrain_grid":terrain_grid,"survey_lines":survey_lines or [],"survey_points":survey_points or []},
                    separators=(",",":"),allow_nan=False).replace("<","\\u003c")
    template=Path(__file__).with_name("br01_inspector.html").read_text(encoding="utf-8")
    if template.count("/* BR01_DATA */")!=1:raise ValueError("inspection template marker")
    with path.open("x",encoding="utf-8") as f:f.write(template.replace("/* BR01_DATA */",data))

def export(road,output):
    if output.exists():raise ValueError("inspection output already exists")
    m,groups,points,route,hashes,omissions=collect(road)
    output.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".map-inspection-",dir=output.parent))
    try:
        write_glb(stage/"map.glb",groups)
        write_html(stage/"map.html",groups,points,route,omissions)
        receipt={"scope":"local_visual_inspection","source_member_sha256":DBGT,
                 "road_payload_sha256":m["payload_sha256"],"origin_east_north_height":m["origin_east_north_height"],
                 "manifest_sha256":hashes,"layers":{k:{"parts":len(g),"vertices":sum(len(q.vertices) for _,q in g),
                 "triangles":sum(len(q.triangles) for _,q in g)} for k,g in groups.items()},
                 "roadside_points_html_only":len(points),"omissions":omissions,
                 "production_admitted":False,"gameplay_verified":False,"geographic_accuracy_verified":False,
                 "source_rights_reviewed":False,"artifacts":{n:sha256((stage/n).read_bytes()) for n in ("map.html","map.glb")}}
        (stage/"receipt.json").write_text(json.dumps(receipt,indent=2,sort_keys=True,allow_nan=False)+"\n")
        if output.exists():raise ValueError("inspection output appeared")
        stage.rename(output)
        return receipt
    except BaseException:
        shutil.rmtree(stage)
        raise

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("road",type=Path)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(export(a.road,a.output),indent=2,sort_keys=True))
if __name__=="__main__":
    main()

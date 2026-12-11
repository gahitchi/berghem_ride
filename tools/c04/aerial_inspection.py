# SPDX-License-Identifier: GPL-3.0-only
"""Export a source-bound orthophoto drape and existing surveyed volume shells.

Offline inspection only. No new building inference, terrain correction,
collision, final textures, source fusion or production admission.
Reuses BRMESH decoder, BR01 surveyed shell compiler and trimesh glTF export.
"""
import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import struct
import numpy as np
from osgeo import gdal, ogr, osr
from PIL import Image
import trimesh
from geo.world_mesh import decode, sha256, MAX_PAYLOAD
from geo.world_collection import read_bounded, DBGT
from geo.br01_buildings import shell

BOUNDS=(551100.,5061500.,551400.,5061770.)
CORE=[551120.,5061520.,551340.,5061740.]
MAX_JSON=4*1024*1024
MAX_GLTF=24*1024*1024
PIN_AERIAL="5252dffb8e8262d8a0900e9bd776c365543025d346f3407da03dd5d5853b804a"
PIN_GROUND="f82edc60873827a572640c65d0a113ed5f8d51d4854f84bb9ac35ff61eca0905"
PIN_INVENTORY="d68ec8a29fedb3e171611867c5f36e197194a608d7eb9c597207cdbf619eb756"
PIN_PAVED="029a4858965dcf7a75301633e853002ee8e2be34efe422a0913ced049775cb77"

def record(path):
    return json.loads(read_bounded(path,MAX_JSON))

def inputs(ground,paved,inventory,aerial):
    m=record(ground/"manifest.json")
    raw=read_bounded(ground/"mesh.brmesh",MAX_PAYLOAD)
    p=record(paved/"manifest.json")
    inv_raw=read_bounded(inventory,MAX_JSON)
    inv=json.loads(inv_raw)
    if (sha256(raw)!=PIN_GROUND or m.get("payload_sha256")!=PIN_GROUND
            or m.get("kind")!="c04_full_ground_transition_diagnostic"
            or m.get("screening_length_parameter_m")!=5
            or m.get("paved_payload_sha256")!=PIN_PAVED or p.get("payload_sha256")!=PIN_PAVED
            or p.get("source_inventory_sha256")!=PIN_INVENTORY or sha256(inv_raw)!=PIN_INVENTORY
            or p.get("source_member_sha256")!=DBGT or inv.get("source_member_sha256")!=DBGT
            or p.get("bounds_epsg7791")!=CORE or inv.get("zone_id")!="colle-aperto-01"
            or any(r.get("production_admitted") is not False for r in (m,p,inv))):
        raise ValueError("not the pinned diagnostic source set")
    q=decode(raw)
    if q.version!=2 or list(q.origin)!=m["origin_east_north_height"] or len(q.vertices)!=m["vertex_count"] or len(q.triangles)!=m["triangle_count"]:
        raise ValueError("ground manifest mismatch")
    a=record(aerial/"receipt.json");tiff=aerial/"reference.tif"
    image_raw=read_bounded(tiff,4*1024*1024)
    if (a.get("scope")!="c04_cached_aerial_reference" or a.get("provider")!="wmts"
            or a.get("image_acquired") is not True or a.get("license")!="CC-BY-4.0"
            or a.get("reference_sha256")!=PIN_AERIAL or sha256(image_raw)!=PIN_AERIAL
            or a.get("reference_bounds_epsg7791")!=list(BOUNDS)
            or a.get("production_admitted") is not False):
        raise ValueError("aerial source identity mismatch")
    ds=gdal.OpenEx(str(tiff),gdal.OF_RASTER|gdal.OF_READONLY,allowed_drivers=["GTiff"])
    target=osr.SpatialReference();target.ImportFromEPSG(7791);target.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    s=ds.GetSpatialRef() if ds else None
    if s is not None:s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    if (ds is None or s is None or not s.IsSame(target)
            or (ds.RasterXSize,ds.RasterYSize,ds.RasterCount)!=(600,540,4)
            or max(abs(x-y) for x,y in zip(ds.GetGeoTransform(),(BOUNDS[0],.5,0.,BOUNDS[3],0.,-.5)))>1e-6):
        raise ValueError("aerial grid mismatch")
    rgb=ds.ReadAsArray()
    if rgb.shape!=(4,540,600) or rgb.dtype!=np.uint8 or not np.all(rgb[3]>0):
        raise ValueError("invalid aerial coverage")
    ds=None
    return q,inv,Image.fromarray(rgb[:3].transpose(1,2,0)),a

def mesh_arrays(q):
    v=np.asarray([r[:3] for r in q.vertices],dtype=np.float32)
    f=np.asarray([r[:3] for r in q.triangles],dtype=np.uint32)
    return v,f

def polygon(rings):
    p=ogr.Geometry(ogr.wkbPolygon25D)
    for coords in rings:
        if len(coords)<4 or coords[0]!=coords[-1]:raise ValueError("invalid source ring")
        r=ogr.Geometry(ogr.wkbLinearRing)
        for x,y,z in coords:
            if not all(math.isfinite(v) for v in (x,y,z)):raise ValueError("invalid coordinate")
            r.AddPoint(x,y,z)
        if p.AddGeometry(r)!=0:raise ValueError("ring construction")
    return p

def export(q,inv,image,a,output):
    v,f=mesh_arrays(q);e,n,h=q.origin
    if np.any(np.cross(v[f[:,1]]-v[f[:,0]],v[f[:,2]]-v[f[:,0]])[:,1]<=0):
        raise ValueError("invalid ground winding")
    x0,y0,x1,y1=BOUNDS
    # Compute UV in double precision before glTF float conversion. Trimesh
    # stores lower-left UV; glTF exporter converts to upper-left UV.
    x=v[:,0].astype(np.float64);z=v[:,2].astype(np.float64)
    uv=np.column_stack(((e+x-x0)/(x1-x0),(n-z-y0)/(y1-y0)))
    if np.any((uv<0)|(uv>1)):raise ValueError("ground outside image")
    ground=trimesh.Trimesh(vertices=v,faces=f,process=False,
        visual=trimesh.visual.TextureVisuals(uv=uv,material=trimesh.visual.material.PBRMaterial(
            name="AGEA aerial reference",baseColorTexture=image,metallicFactor=0,roughnessFactor=1,doubleSided=True)))
    scene=trimesh.Scene()
    scene.add_geometry(ground,node_name="C04_ground_screen5_diagnostic",geom_name="C04_ground")
    volumes=[];omissions=[]
    mat=trimesh.visual.material.PBRMaterial(name="DBGT coarse mass",baseColorFactor=[.68,.64,.56,1.],
                 metallicFactor=0,roughnessFactor=1,doubleSided=True)
    for row in inv["features"]:
        if row["layer"]!="UN_VOL":continue
        attrs=row["attributes"];por=attrs.get("UN_VOL_POR")
        if attrs.get("UN_VOL_EX")!="02" or por not in ("01","04"):
            omissions.append({"fid":row["fid"],"reason":"unresolved extrusion/portion"});continue
        for j,rings in enumerate(row["original_polygon_rings_east_north_z"]):
            height=float(attrs["UN_VOL_QE"])
            # Existing source-constrained shell, including actual intrados
            # geometry for POR04; no invented arch or mass for missing POIs.
            b=shell(polygon(rings),q.origin,height,relative=True,include_underside=por=="04")
            bv,bf=mesh_arrays(b);name=f'UN_VOL_{row["fid"]}_{j}'
            if len(volumes)>=128 or name in scene.geometry:raise ValueError("building budget/identity")
            scene.add_geometry(trimesh.Trimesh(vertices=bv,faces=bf,process=False,
                         visual=trimesh.visual.TextureVisuals(material=mat)),node_name=name,geom_name=name)
            volumes.append({"name":name,"source_wkb_sha256":row["source_geometry_wkb_sha256"],
                          "portion":por,"relative_height_m":height,"triangles":len(bf)})
    def post(tree):
        # Preserve source photo colours: reference drape, not PBR game art.
        items=[m for m in tree.get("materials",[]) if m.get("name")=="AGEA aerial reference"]
        if len(items)!=1:raise ValueError("missing aerial material")
        items[0].setdefault("extensions",{})["KHR_materials_unlit"]={}
        tree.setdefault("extensionsUsed",[]).append("KHR_materials_unlit")
    blob=trimesh.exchange.gltf.export_glb(scene,include_normals=True,tree_postprocessor=post)
    if len(blob)>MAX_GLTF:raise ValueError("GLB budget")
    loaded=trimesh.load(io.BytesIO(blob),file_type="glb",force="scene",process=False)
    g=loaded.geometry["C04_ground"]
    if not np.array_equal(g.vertices,v) or not np.array_equal(g.faces,f) or np.max(np.abs(g.visual.uv-uv))>1e-6:
        raise ValueError("ground/UV changed on round trip")
    if len(loaded.geometry)!=1+len(volumes) or any(len(loaded.geometry[r["name"]].faces)!=r["triangles"] for r in volumes):
        raise ValueError("volume export mismatch")
    # Inspect the actual glTF UV accessor independently of the importer.
    jl,tag=struct.unpack_from("<I4s",blob,12)
    model=json.loads(blob[20:20+jl])
    if tag!=b"JSON" or "KHR_materials_unlit" not in model["extensionsUsed"]:raise ValueError("GLB material")
    gmesh=next(m for m in model["meshes"] if m["name"]=="C04_ground")
    ac=model["accessors"][gmesh["primitives"][0]["attributes"]["TEXCOORD_0"]]
    bv=model["bufferViews"][ac["bufferView"]]
    if ac["componentType"]!=5126 or ac["count"]!=len(v) or ac["type"]!="VEC2" or bv.get("byteStride",8)!=8:
        raise ValueError("UV encoding")
    off=20+jl+8+bv.get("byteOffset",0)+ac.get("byteOffset",0)
    tex=np.frombuffer(blob,dtype="<f4",count=len(v)*2,offset=off).reshape(-1,2)
    if np.max(np.abs(tex[:,0]-uv[:,0]))>1e-6 or np.max(np.abs(tex[:,1]-(1-uv[:,1])))>1e-6:
        raise ValueError("texture coordinate orientation")
    output.mkdir(parents=True,exist_ok=False)
    with (output/"ground-and-survey-masses.glb").open("xb") as file:file.write(blob)
    report={"scope":"c04_aerial_ground_and_survey_mass_inspection","ground_candidate":"screen-5 illustrative only",
        "ground_payload_sha256":PIN_GROUND,"paved_payload_sha256":PIN_PAVED,
        "source_inventory_sha256":PIN_INVENTORY,"aerial_reference_sha256":PIN_AERIAL,
        "origin_east_north_height":list(q.origin),"ground_vertices":len(v),"ground_triangles":len(f),
        "ground_geometry_roundtrip_exact":True,"uv_roundtrip_verified":True,
        "building_shell_parts":len(volumes),"building_shell_triangles":sum(r["triangles"] for r in volumes),
        "building_shells":volumes,"omissions":omissions,"glb_sha256":sha256(blob),
        "aerial_attribution":a["attribution"],"aerial_license":"CC-BY-4.0",
        "dbgt_attribution":"Regione Lombardia DBGT, CC BY 4.0, original surveyed volume extrusions",
        "ground_elevation_verified":False,"geographic_accuracy_verified":False,"collision_enabled":False,
        "production_admitted":False}
    with (output/"receipt.json").open("x") as file:json.dump(report,file,indent=2,sort_keys=True,allow_nan=False)
    with (output/"README.txt").open("x") as file:file.write(
        "Diagnostic inspection only; no collision or production admission. EPSG:7791 origin "+str(q.origin)+".\n"
        "Ground uses middle screening parameter as illustration, not selected final terrain.\n"
        "Orthophoto includes roofs, trees, vehicles and shadows; not a final ground material.\n"
        "Existing coarse extrusions omit La Marianna and Porta Sant'Alessandro.\n"
        +a["attribution"]+"\nRegione Lombardia DBGT, CC BY 4.0.\n")
    print(json.dumps({k:v for k,v in report.items() if k!="building_shells"},sort_keys=True))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ground",type=Path,required=True);p.add_argument("--paved",type=Path,required=True)
    p.add_argument("--inventory",type=Path,required=True);p.add_argument("--aerial",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    export(*inputs(a.ground,a.paved,a.inventory,a.aerial),a.output)
if __name__=="__main__":main()

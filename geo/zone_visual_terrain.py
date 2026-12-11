# SPDX-License-Identifier: GPL-3.0-only
"""Zone-only visual terrain exclusion. Reuses the canonical clipping compiler.

Roads, pedestrian surfaces and ground-supported buildings win the visual
footprint. Elevated underpasses must never be treated as ground buildings.
No vertical correction, reconstructed walls, collision or seam qualification.
"""
import shapely
from shapely.geometry import Polygon
from geo.br01_terrain_overlay import clipped_tile,MAX_OVERLAY_OMITTED_AREA,MAX_OMISSIONS
from geo.world_mesh import decode,sha256,encode

CLEARANCE=.02
MAX_TRIANGLES=400000
MAX_VERTICES=250000

def footprints(mesh):
    for t in mesh.triangles:
        xy=[(mesh.vertices[i][0],mesh.vertices[i][2]) for i in t[:3]]
        p=Polygon(xy)
        if p.area>0:yield p

def build(groups,origin,records):
    ground={r["id"] for r in records if r["layer"]=="UN_VOL" and r.get("portion")=="01"}
    mask_parts=[]
    used=set()
    for layer in ("road","pedestrian","buildings"):
        for name,q in groups.get(layer,[]):
            if q.origin!=tuple(origin):raise ValueError("zone visual source frame mismatch")
            if layer=="buildings" and name not in ground:continue
            if layer=="buildings":used.add(name)
            mask_parts.extend(footprints(q))
            if len(mask_parts)>MAX_TRIANGLES:raise ValueError("zone visual mask budget")
    if not mask_parts or used!=ground:raise ValueError("zone visual mask source coverage mismatch")
    exact=shapely.union_all(mask_parts)
    if exact.is_empty or not exact.is_valid:raise ValueError("invalid zone source mask")
    mask=exact.buffer(CLEARANCE,quad_segs=4)
    shapely.prepare(mask)
    shapely.prepare(exact)
    output=[];reports=[];area=0.;omissions=vertices=triangles=0
    for name,q in groups.get("terrain",[]):
        raw,counts=clipped_tile(q,origin,mask)
        area+=counts["quantization_omitted_area_nominal"]
        omissions+=len(counts["quantization_omissions"])
        if area>MAX_OVERLAY_OMITTED_AREA or omissions>MAX_OMISSIONS:
            raise ValueError("zone visual omission budget")
        row={"id":name,"input_payload_sha256":sha256(encode(q)),**counts}
        if raw is not None:
            mesh=decode(raw)
            for p in footprints(mesh):
                if exact.intersects(p) and exact.intersection(p).area>1e-10:
                    raise ValueError("zone terrain overlaps source footprint after quantization")
            vertices+=len(mesh.vertices);triangles+=len(mesh.triangles)
            if vertices>MAX_VERTICES or triangles>MAX_TRIANGLES:raise ValueError("zone terrain output budget")
            row.update(output_payload_sha256=sha256(raw),output_triangles=len(mesh.triangles),output_vertices=len(mesh.vertices))
            output.append((name,mesh))
        else:
            row.update(output_payload_sha256=None,output_triangles=0,output_vertices=0)
        reports.append(row)
    if not reports or not output:raise ValueError("empty zone terrain preview")
    return output,{"kind":"zone_visual_surface_exclusion","clearance_m":CLEARANCE,
                   "ground_supported_parts_masked":len(used),"source_mask_area_m2":exact.area,
                   "triangle_count":triangles,"vertex_count":vertices,"tiles":reports,
                   "quantization_omissions":omissions,"quantization_omitted_area_nominal":area,
                   "nonterrain_geometry_modified":False,"terrain_road_fusion":False,
                   "terrain_registration_verified":False,"terrain_collision":False,
                   "landmarks_reconstructed":False,"production_admitted":False}

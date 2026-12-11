# SPDX-License-Identifier: GPL-3.0-only
"""Experimental, visual-only terrain around a BR-01 riding bundle.

Numerically align the unassigned native grid with road EPSG:7791 coordinates
only under an explicit hypothesis. Never infer a CRS, fit a vertical offset,
replace a road triangle or enable terrain collision. Clip the canonical TIN
against the existing road footprint, preserving planar source-cell heights.
"""
import argparse
import json
import math
from pathlib import Path
import tempfile
import shutil
import shapely
from shapely.geometry import Polygon,box
from geo.terrain_mesh import open_mosaic,read_open_tile,GRID,SHAPE,TILE,MOSAIC_SHA,ARCHIVE_SHA
from geo.world_mesh import Mesh,encode,decode,sha256,publish,MAX_PAYLOAD,MAX_VERTICES,MAX_TRIANGLES,VERTEX
from geo.world_collection import read_bounded,DBGT
from geo.br01_pedestrian_overlay import read_pedestrian

MAX_TILES=64
MAX_BYTES=32*1024*1024
MAX_OVERLAY_VERTICES=500000
# Provisional visual-only omission budgets for unrepresentable clip slivers.
MAX_SLIVER_AREA=1e-4
MAX_TILE_OMITTED_AREA=.01
MAX_OVERLAY_OMITTED_AREA=.1
MAX_OMISSIONS=4096

def polygon_pieces(g):
    if g.is_empty:
        return
    if g.geom_type=="Polygon":
        if g.area>0:yield g
    elif g.geom_type in ("MultiPolygon","GeometryCollection"):
        for p in g.geoms:yield from polygon_pieces(p)

# Numerical area budget only for GEOS roundoff in polygon triangulation.
# Distinct from the existing float32 sliver omission budget.
MAX_COVERAGE_ROUNDOFF_PER_TRIANGLE=1e-10
MAX_COVERAGE_ROUNDOFF_PER_OVERLAY=1e-5

def triangulation_coverage(polygons,triangles):
    if not polygons or not triangles:
        raise ValueError("empty positive-area terrain coverage")
    expected=shapely.union_all(polygons)
    actual=shapely.union_all(triangles)
    # A GeometryCollection may contain zero-area lines/points. A surface
    # compiler must compare only polygonal coverage, not those components.
    if expected.equals(actual):
        difference=0.
    else:
        difference=float(expected.symmetric_difference(actual).area)
    overlap=max(0.,math.fsum(t.area for t in triangles)-actual.area)
    error=difference+overlap
    if not math.isfinite(error) or error>MAX_COVERAGE_ROUNDOFF_PER_TRIANGLE:
        raise ValueError(f"clipped terrain coverage mismatch: difference={difference:.12g}, overlap={overlap:.12g}")
    return error

def clipped_tile(mesh,origin,road_mask,keep=None):
    e,n,h=origin
    de,dn,dh=mesh.origin
    points=[(de+v[0]-e,dh+v[1]-h,n-dn+v[2],v[3]) for v in mesh.vertices]
    verts=[];tris=[];lookup={}
    counts={"input_triangles":len(mesh.triangles),"retained_whole":0,"removed":0,"clipped":0,
            "quantization_omissions":[],"quantization_omitted_area_nominal":0.,
            "triangulation_coverage_roundoff_area_m2":0.}
    def vertex(p):
        key=tuple(p)
        if key not in lookup:
            lookup[key]=len(verts)
            verts.append(key)
        return lookup[key]
    def emit(a,b,c,source,clipped=False):
        # Local X/Z orientation is clockwise for upward-facing triangles.
        signed=(b[0]-a[0])*(c[2]-a[2])-(b[2]-a[2])*(c[0]-a[0])
        if signed==0:raise ValueError("degenerate clipped triangle")
        if signed>0:b,c=c,b
        q=[VERTEX.unpack(VERTEX.pack(*p)) for p in (a,b,c)]
        if any(max(abs(p[i]-v[i]) for i in range(3))>.001 for p,v in zip((a,b,c),q)):
            raise ValueError("terrain float quantization exceeds canonical tolerance")
        qa,qb,qc=q
        quantized_signed=(qb[0]-qa[0])*(qc[2]-qa[2])-(qb[2]-qa[2])*(qc[0]-qa[0])
        if quantized_signed>=0:
            # A clipped polygon can leave an area below the float32
            # coordinate resolution. Do not emit a zero-area or reversed
            # triangle, move road edges, or relax the mesh validator.
            area=abs(signed)*.5
            new_total=counts["quantization_omitted_area_nominal"]+area
            if (not clipped or area>MAX_SLIVER_AREA or new_total>MAX_TILE_OMITTED_AREA
                    or len(counts["quantization_omissions"])>=MAX_OMISSIONS):
                raise ValueError("unrepresentable terrain triangle exceeds visual omission budget")
            counts["quantization_omissions"].append({"source_cell":source,"area_nominal":area,
                "reason":"float32_projected_triangle_collapsed_or_reversed"})
            counts["quantization_omitted_area_nominal"]=new_total
            return
        tris.append((vertex(a),vertex(b),vertex(c),0,source))
    for t in mesh.triangles:
        a,b,c=(points[i] for i in t[:3])
        footprint=Polygon([(p[0],p[2]) for p in (a,b,c)])
        # Optional bounded presentation: clip only at the selected scenery
        # edge, retaining the original planar source-triangle interpolation.
        candidate=footprint
        if keep is not None and not keep.covers(footprint):
            if not keep.intersects(footprint):
                counts["removed"]+=1
                continue
            candidate=footprint.intersection(keep)
        if candidate.is_empty or candidate.area==0:
            counts["removed"]+=1
            continue
        remainder=candidate
        if road_mask.intersects(candidate) and candidate.intersection(road_mask).area>0:
            remainder=candidate.difference(road_mask)
        if remainder.is_empty or remainder.area==0:
            counts["removed"]+=1
            continue
        if candidate is footprint and remainder is candidate:
            emit(a,b,c,t[4]);counts["retained_whole"]+=1
            continue
        counts["clipped"]+=1
        # Interpolate solely on the original canonical terrain triangle.
        ux,uz=b[0]-a[0],b[2]-a[2]
        vx,vz=c[0]-a[0],c[2]-a[2]
        det=ux*vz-uz*vx
        originals={(p[0],p[2]):p for p in (a,b,c)}
        def point(x,z):
            if (x,z) in originals:return originals[x,z]
            dx,dz=x-a[0],z-a[2]
            u=(dx*vz-dz*vx)/det
            v=(ux*dz-uz*dx)/det
            if min(u,v,1-u-v)<-1e-8:raise ValueError("clipped vertex outside source triangle")
            return (x,a[1]+u*(b[1]-a[1])+v*(c[1]-a[1]),z,0xffffffff)
        pieces=[]
        polygons=list(polygon_pieces(remainder))
        for poly in polygons:
            if not poly.is_valid:raise ValueError("invalid clipped footprint")
            for tri in shapely.constrained_delaunay_triangles(poly).geoms:
                xy=list(tri.exterior.coords)[:-1]
                if len(xy)!=3 or tri.area<=0 or not poly.covers(tri):
                    raise ValueError("unexpected clipped terrain triangle")
                emit(*(point(x,z) for x,z in xy),t[4],clipped=True)
                pieces.append(tri)
        counts["triangulation_coverage_roundoff_area_m2"]+=triangulation_coverage(polygons,pieces)
        if counts["triangulation_coverage_roundoff_area_m2"]>MAX_COVERAGE_ROUNDOFF_PER_OVERLAY:
            raise ValueError("tile triangulation coverage roundoff budget")
    if len(verts)>MAX_VERTICES or len(tris)>MAX_TRIANGLES:
        raise ValueError("clipped tile exceeds mesh budget")
    if not tris:return None,counts
    if any(abs(v)>10000 for p in verts for v in p[:3]):
        raise ValueError("terrain extent budget")
    data=encode(Mesh(origin,tuple(verts),tuple(tris),2))
    return data,counts

def select_tiles(road_shape,origin,radius,selection=None):
    """Select complete source-cell tiles by intersection with road corridor.

    Tile ownership remains the original integer grid; the corridor is a
    selection filter only, not a resampling or clipping boundary.
    """
    e,n,_=origin
    if selection is None:selection=road_shape.buffer(radius)
    if selection.is_empty or not selection.is_valid:
        raise ValueError("invalid terrain selection corridor")
    xmin,zmin,xmax,zmax=selection.bounds
    col0=math.floor(e+xmin-GRID[0]-.5)
    col1=math.ceil(e+xmax-GRID[0]-.5)
    row0=math.floor(GRID[3]-(n-zmin)-.5)
    row1=math.ceil(GRID[3]-(n-zmax)-.5)
    width,height=SHAPE
    c0,c1=max(0,col0-1),min(width-2,col1)
    r0,r1=max(0,row0-1),min(height-2,row1)
    if c0>c1 or r0>r1:raise ValueError("no terrain tiles in hypothesis window")
    candidate_count=(c1//TILE-c0//TILE+1)*(r1//TILE-r0//TILE+1)
    if candidate_count>4096:raise ValueError("terrain candidate tile scan budget")
    shapely.prepare(selection)
    tiles=[]
    for y in range(r0//TILE,r1//TILE+1):
        for x in range(c0//TILE,c1//TILE+1):
            c,r=x*TILE,y*TILE
            cend,rend=min(c+TILE,width-1),min(r+TILE,height-1)
            lo_x=GRID[0]+c+.5-e
            hi_x=GRID[0]+cend+.5-e
            lo_z=n-(GRID[3]-r-.5)
            hi_z=n-(GRID[3]-rend-.5)
            if selection.intersects(box(lo_x,lo_z,hi_x,hi_z)):
                tiles.append((x,y))
    if not 1<=len(tiles)<=MAX_TILES:raise ValueError("terrain selected tile budget")
    return tiles,candidate_count


def building_mask(road,road_sha,origin):
    """Reuse the checked extrusion footprint, not inferred roof/ground heights."""
    from geo.br01_facades import extract_faces,MAX_FEATURES
    from geo.br01_inspect import checked_mesh
    root=road/"buildings"
    raw=read_bounded(root/"buildings.json",4*1024*1024)
    m=json.loads(raw)
    if (m.get("kind")!="br01_volumetric_building_overlay" or m.get("source_layer")!="UN_VOL"
            or m.get("source_member_sha256")!=DBGT or m.get("road_payload_sha256")!=road_sha
            or m.get("origin_east_north_height")!=list(origin)
            or m.get("visual_only") is not True or m.get("collision_enabled") is not False
            or m.get("production_admitted") is not False or m.get("surface_model")!="source_extrusion_envelope"):
        raise ValueError("building terrain mask identity mismatch")
    rows=m["parts"]
    if not isinstance(rows,list) or not 1<=len(rows)<=64:
        raise ValueError("building terrain mask batch budget")
    shapes=[];elevated=0;total=0;seen=set()
    import re
    for row in rows:
        ident=row["id"]
        if not isinstance(ident,str) or not re.fullmatch(r"buildings-[0-9]{3}",ident) or ident in seen:
            raise ValueError("building terrain mask batch identity")
        seen.add(ident)
        q,size=checked_mesh(root/ident/"mesh.brmesh",row,origin,2)
        total+=size
        if total>MAX_BYTES:raise ValueError("building terrain mask byte budget")
        nv=nt=0
        for index,f in enumerate(row["features"]):
            if f["vertex_start"]!=nv or f["triangle_start"]!=nt:raise ValueError("noncontiguous shell inventory")
            shape,_=extract_faces(q,f,index)
            nv+=f["vertex_count"];nt+=f["triangle_count"]
            if f.get("underpass_intrados_visual_only") is True:
                elevated+=1
            else:
                shapes.append(shape)
            if len(shapes)+elevated>MAX_FEATURES:raise ValueError("building terrain mask feature budget")
        if nv!=len(q.vertices) or nt!=len(q.triangles):raise ValueError("incomplete shell inventory")
    if total!=m["payload_bytes"]:raise ValueError("building terrain mask aggregate size mismatch")
    mask=shapely.union_all(shapes)
    if not mask.is_valid:raise ValueError("invalid building terrain mask")
    return mask,sha256(raw),len(shapes),elevated

def build(road,mosaic,receipt,radius,clearance,clip_to_selection=False):
    if shapely.__version__!="2.1.2":
        raise RuntimeError("requires pinned Shapely 2.1.2")
    if not math.isfinite(radius) or not 25<=radius<=250 or not math.isfinite(clearance) or not .005<=clearance<=.20:
        raise ValueError("invalid visual extent or clearance")
    manifest=json.loads(read_bounded(road/"manifest.json",4*1024*1024))
    payload=read_bounded(road/"mesh.brmesh",MAX_PAYLOAD)
    mesh=decode(payload)
    if (manifest.get("kind")!="br01_experimental_road_riding" or manifest.get("production_admitted") is not False
            or manifest.get("source_member_sha256")!=DBGT or mesh.version!=1 or not mesh.triangles
            or sha256(payload)!=manifest.get("payload_sha256") or len(payload)!=manifest.get("payload_bytes")
            or list(mesh.origin)!=manifest["origin_east_north_height"]):
        raise ValueError("road bundle identity mismatch")
    e,n,h=mesh.origin
    road_shape=shapely.union_all([Polygon([(mesh.vertices[i][0],mesh.vertices[i][2]) for i in t[:3]]) for t in mesh.triangles])
    if not road_shape.is_valid or road_shape.is_empty:raise ValueError("invalid road footprint")
    # Small explicit gap in visual mesh prevents quantized overlap and z-fighting.
    # No road edge movement, elevation edit or implicit terrain/road fusion.
    pedestrian=read_pedestrian(road,sha256(payload),mesh.origin)
    occupied=road_shape if pedestrian is None else shapely.union_all([road_shape,pedestrian[0]])
    building_sha=None
    ground_parts=elevated_parts=0
    building_area=0.
    if "detailed_zone" in manifest:
        # A registered zone has a source-bound building overlay. Keep the
        # underpass ground intact; never treat an elevated shell as a base.
        ground,building_sha,ground_parts,elevated_parts=building_mask(road,sha256(payload),mesh.origin)
        building_area=float(ground.area)
        occupied=shapely.union_all([occupied,ground])
    mask=occupied.buffer(clearance)
    shapely.prepare(mask)
    from geo.zone_scenery import selection
    area,selection_info=selection(road_shape,radius,manifest,mesh.origin)
    tiles,candidate_count=select_tiles(road_shape,mesh.origin,radius,area)
    bounded=clip_to_selection or "detailed_zone" in manifest
    keep=area if bounded else None
    if keep is not None:shapely.prepare(keep)
    shapely.prepare(occupied)
    ds=open_mosaic(mosaic,json.loads(read_bounded(receipt,2*1024*1024)))
    output=road/"terrain"
    if output.exists():raise ValueError("terrain overlay already exists")
    staging=Path(tempfile.mkdtemp(prefix=".terrain-overlay-",dir=road))
    parts=[];empty=[];total_bytes=total_vertices=0
    omitted_area=0.;omissions=0;coverage_roundoff=0.
    try:
        for x,y in tiles:
            data,source=read_open_tile(ds,x,y)
            q=decode(data)
            out,counts=clipped_tile(q,mesh.origin,mask,keep)
            omitted_area+=counts["quantization_omitted_area_nominal"]
            coverage_roundoff+=counts["triangulation_coverage_roundoff_area_m2"]
            if coverage_roundoff>MAX_COVERAGE_ROUNDOFF_PER_OVERLAY:
                raise ValueError("overlay triangulation coverage roundoff budget")
            omissions+=len(counts["quantization_omissions"])
            if omitted_area>MAX_OVERLAY_OMITTED_AREA or omissions>MAX_OMISSIONS:
                raise ValueError("terrain overlay visual omission budget")
            if out is None:
                empty.append({"tile":[x,y],"source_payload_sha256":sha256(data),"counts":counts,
                              "unavailable_cells":source["unavailable_cells"]})
                continue
            decoded=decode(out)
            # Verify actual serialized terrain triangles do not enter road footprint.
            triangles=[Polygon([(decoded.vertices[i][0],decoded.vertices[i][2]) for i in t[:3]]) for t in decoded.triangles]
            if any(occupied.intersection(t).area>0 for t in triangles if occupied.intersects(t)):
                raise ValueError("quantized terrain overlaps accepted source footprint mask")
            if keep is not None:
                # The canonical float32 coordinate contract allows 1 mm.
                # Check the emitted footprint against that envelope, without
                # expanding the actual clipping boundary.
                envelope=keep.buffer(.002)
                shapely.prepare(envelope)
                if any(not envelope.covers(t) for t in triangles):
                    raise ValueError("quantized terrain exceeds scenery boundary tolerance")
            total_bytes+=len(out);total_vertices+=len(decoded.vertices)
            if total_bytes>MAX_BYTES or total_vertices>MAX_OVERLAY_VERTICES:
                raise ValueError("terrain overlay aggregate budget")
            ident=f"terrain-{len(parts):03d}"
            row={"id":ident,"tile":[x,y],"payload_sha256":sha256(out),"payload_bytes":len(out),
                 "source_payload_sha256":sha256(data),"source_cell_window":source["cell_window"],
                 "vertex_count":len(decoded.vertices),"triangle_count":len(decoded.triangles),
                 "counts":counts,"unavailable_cells":source["unavailable_cells"],
                 "origin_east_north_height":list(mesh.origin),"production_admitted":False,
                 "visual_only":True}
            publish(staging/ident,out,row)
            parts.append(row)
        if not parts:raise ValueError("empty terrain overlay")
        report={"schema_version":1,"kind":"br01_visual_terrain_overlay",
                "source_archive_sha256":ARCHIVE_SHA,"source_mosaic_sha256":MOSAIC_SHA,
                "road_payload_sha256":sha256(payload),"origin_east_north_height":list(mesh.origin),
                "pedestrian_manifest_sha256":None if pedestrian is None else pedestrian[1],
                "buildings_manifest_sha256":building_sha,
                "ground_supported_building_parts_masked":ground_parts,
                "elevated_building_parts_excluded_from_mask":elevated_parts,
                "building_footprint_mask_area_m2":building_area,
                "radius_m":radius,"road_visual_clearance_m":clearance,"parts":parts,"empty_tiles":empty,
                "tile_selection":"whole_source_tiles_intersecting_scenery_selection",
                "scenery_selection":selection_info,
                "clip_to_scenery_selection":bounded,"scenery_boundary_float_tolerance_m":.002 if bounded else None,
                "candidate_tile_count":candidate_count,"selected_tile_count":len(tiles),
                "payload_bytes":total_bytes,"horizontal_hypothesis":"numeric_identity_only",
                "crs_assigned":False,"vertical_datum_verified":False,"vertical_offset_fitted":False,
                "geographic_accuracy_verified":False,"source_rights_reviewed":False,
                "visual_only":True,"collision_enabled":False,"terrain_road_fusion":False,
                "production_admitted":False,"source_heights_modified":False,
                "quantization_omissions":omissions,"quantization_omitted_area_nominal":omitted_area,
                "triangulation_coverage_roundoff_area_m2":coverage_roundoff,
                "quantization_omission_policy":"only clipped triangles not representable with positive projected float32 area",
                "clip_model":"piecewise planar interpolation on original canonical terrain triangles",
                "vertex_source_key":"original DTM sample key; 0xffffffff denotes clipped interpolated vertex",
                "triangle_source_key":"original NW cell sample key"}
        (staging/"terrain.json").write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n")
        if output.exists():raise ValueError("overlay destination appeared")
        staging.rename(output)
        return report
    except BaseException:
        shutil.rmtree(staging)
        raise
    finally:
        ds=None

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("road",type=Path)
    p.add_argument("mosaic",type=Path)
    p.add_argument("mosaic_receipt",type=Path)
    p.add_argument("--assume-numeric-alignment",action="store_true",required=True,
                   help="explicitly opt in to an unverified visual alignment")
    p.add_argument("--radius-m",type=float,default=100)
    p.add_argument("--road-clearance-m",type=float,default=.02)
    p.add_argument("--clip-to-selection",action="store_true",help="bound visual terrain to selected scenery instead of full source tiles; automatic for registered zones")
    a=p.parse_args()
    r=build(a.road,a.mosaic,a.mosaic_receipt,a.radius_m,a.road_clearance_m,a.clip_to_selection)
    print(json.dumps({k:r[k] for k in ("kind","payload_bytes","horizontal_hypothesis","visual_only","collision_enabled","production_admitted")},sort_keys=True))

if __name__=="__main__":
    main()

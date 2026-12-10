# SPDX-License-Identifier: GPL-3.0-only
"""Compile pinned DBGT polygon boundaries into diagnostic, constrained TINs.

No height fitting, polygon repair, guessed pavement type, terrain carving or
vertical-level inference. Each feature is independently traceable; collection
overlaps block composition, not the inspection of individual source polygons.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import tempfile
import shutil
import shapely
from shapely.geometry import Polygon, MultiPolygon, box
from shapely.strtree import STRtree
from osgeo import gdal,ogr,osr
from geo.archive import digest,extract
from geo.cross_reference import PIN_DBGT,srs
from geo.world_mesh import Mesh,encode,decode,sha256,UNKNOWN_MATERIAL,MAX_VERTICES,MAX_TRIANGLES
from geo.world_mesh import publish

LAYERS=("AC_VEI","AR_STR","AC_PED")
MAX_FEATURES=512
MAX_RING_VERTICES=4096
MAX_TOTAL_VERTICES=250000
MAX_PARTS=128
MAX_WINDOW_METRES=5000
MAX_OVERLAP_PAIRS=100000
REQUIRED_SHAPELY="2.1.2"

def dependency_check():
    if shapely.__version__!=REQUIRED_SHAPELY or shapely.geos_version<(3,10,0):
        raise RuntimeError("requires Shapely 2.1.2 with GEOS >= 3.10")
    return dict(shapely_version=shapely.__version__,geos_version=shapely.geos_version_string,
                gdal_version=gdal.VersionInfo("RELEASE_NAME"))

def polygon_parts(g):
    if g is None or g.IsEmpty() or not ogr.GT_HasZ(g.GetGeometryType()):
        raise ValueError("empty or non-3D source polygon")
    kind=ogr.GT_Flatten(g.GetGeometryType())
    if kind==ogr.wkbPolygon:
        yield g
    elif kind==ogr.wkbMultiPolygon:
        if g.GetGeometryCount()>MAX_PARTS:raise ValueError("polygon part budget exceeded")
        for i in range(g.GetGeometryCount()):
            p=g.GetGeometryRef(i)
            if ogr.GT_Flatten(p.GetGeometryType())!=ogr.wkbPolygon or not ogr.GT_HasZ(p.GetGeometryType()):
                raise ValueError("invalid polygon part")
            yield p
    else:raise ValueError("unsupported polygon family")

def source_rings(poly):
    rings=[];seen=set();count=0
    for ring_id in range(poly.GetGeometryCount()):
        ring=poly.GetGeometryRef(ring_id)
        n=ring.GetPointCount()
        if n<4:
            raise ValueError(f"source ring {ring_id} has too few points ({n})")
        if n>MAX_RING_VERTICES+1:
            raise ValueError(f"source ring {ring_id} exceeds point budget ({n}; limit {MAX_RING_VERTICES+1})")
        if not ogr.GT_HasZ(ring.GetGeometryType()):
            raise ValueError(f"source ring {ring_id} lacks Z ({n} points)")
        raw=[tuple(ring.GetPoint(i)[:3]) for i in range(n)]
        if raw[0]!=raw[-1]:raise ValueError("unclosed XYZ ring")
        points=raw[:-1]
        for x,y,z in points:
            if not all(math.isfinite(v) for v in (x,y,z)) or z==0:
                raise ValueError("missing or nonfinite boundary height")
            if (x,y) in seen:raise ValueError("duplicate or touching boundary XY")
            seen.add((x,y))
        count+=len(points)
        if count>MAX_RING_VERTICES:raise ValueError(f"polygon vertex budget exceeded ({count}; limit {MAX_RING_VERTICES})")
        rings.append(points)
    if not rings:raise ValueError("missing exterior ring")
    return rings

def edge(a,b):
    return tuple(sorted((a,b)))

def polygon_from_xy(rings):
    p=Polygon(rings[0],rings[1:])
    if p.is_empty or not p.is_valid or p.area<=0:
        raise ValueError("invalid polygon; no repair attempted")
    return p

def validate_cover(poly,triangles,indices,required_edges):
    """Check exact edge incidence and polygon coverage, without area-only acceptance."""
    counts=Counter(edge(t[i],t[(i+1)%3]) for t in indices for i in range(3))
    if {e for e,n in counts.items() if n==1}!=required_edges or any(n not in (1,2) for n in counts.values()):
        raise ValueError("triangulation failed boundary edge incidence")
    if len(set(tuple(sorted(t)) for t in indices))!=len(indices):
        raise ValueError("duplicate triangles")
    if any(t.is_empty or not t.is_valid or t.area<=0 or not poly.covers(t) for t in triangles):
        raise ValueError("triangle outside polygon or degenerate")
    union=shapely.union_all(triangles)
    if not union.equals(poly):
        raise ValueError("triangle union does not equal source polygon")
    area_error=abs(math.fsum(t.area for t in triangles)-poly.area)
    if area_error>max(1e-8,poly.area*1e-10):
        raise ValueError("overlapping or incomplete triangle area")
    return area_error

def compile_polygon(poly,part_index):
    rings=source_rings(poly)
    # Subtract exact f64 source origin before triangulation and f32 quantization.
    east,north,_=rings[0][0]
    origin=(east,north,0.)
    vertices=[];table=[];local_rings=[];ring_indices=[];lookup={}
    for ri,ring in enumerate(rings):
        ids=[];local=[]
        for vi,(x,y,z) in enumerate(ring):
            xy=(x-east,y-north)
            if xy in lookup:raise ValueError("duplicate local boundary XY")
            idx=len(vertices);lookup[xy]=idx
            ids.append(idx);local.append(xy)
            vertices.append((xy[0],z,-xy[1],idx))
            table.append(dict(source_key=idx,part=part_index,ring=ri,vertex=vi,
                              source_xyz=[x,y,z]))
        ring_indices.append(ids);local_rings.append(local)
    polygon=polygon_from_xy(local_rings)
    required={edge(r[i],r[(i+1)%len(r)]) for r in ring_indices for i in range(len(r))}
    result=shapely.constrained_delaunay_triangles(polygon)
    triangles=[];indices=[]
    for t in result.geoms:
        if len(indices)>=MAX_TRIANGLES or t.geom_type!="Polygon" or len(t.interiors):
            raise ValueError("unexpected constrained triangle output")
        xy=list(t.exterior.coords)[:-1]
        if len(xy)!=3 or any(tuple(p) not in lookup for p in xy):
            raise ValueError("triangulator introduced or lost source vertex")
        a,b,c=(lookup[tuple(p)] for p in xy)
        # XY east/north counterclockwise maps to local X/Y(up)/Z(south) +Y.
        u,v,w=(vertices[i] for i in (a,b,c))
        cross=(v[2]-u[2])*(w[0]-u[0])-(v[0]-u[0])*(w[2]-u[2])
        if cross==0:raise ValueError("degenerate constrained triangle")
        if cross<0:b,c=c,b
        # Rotate cyclically for stable ordering without reversing winding.
        ids=(a,b,c)
        i=ids.index(min(ids));ids=ids[i:]+ids[:i]
        indices.append(ids);triangles.append(t)
    if not indices or len(vertices)>MAX_VERTICES:
        raise ValueError("empty or unbounded triangulation")
    area_error=validate_cover(polygon,triangles,indices,required)
    if set(i for t in indices for i in t)!=set(range(len(vertices))):
        raise ValueError("not every source vertex was retained")
    records=tuple((*t,UNKNOWN_MATERIAL,part_index) for t in sorted(indices))
    payload=encode(Mesh(origin,tuple(vertices),records))
    q=decode(payload)
    # Independently validate the quantized XY footprint, including holes and
    # edge incidence. Quantization must not introduce crossing or collapse.
    qxy=[(v[0],-v[2]) for v in q.vertices]
    qp=polygon_from_xy([[qxy[i] for i in r] for r in ring_indices])
    qtris=[Polygon([qxy[i] for i in t[:3]]) for t in q.triangles]
    quantized_error=validate_cover(qp,qtris,[t[:3] for t in q.triangles],required)
    max_error=max(abs(v[j]-w[j]) for v,w in zip(vertices,q.vertices) for j in range(3))
    report=dict(part=part_index,origin_east_north_height=list(origin),
        vertex_count=len(vertices),triangle_count=len(records),ring_count=len(rings),
        hole_count=len(rings)-1,source_area_m2=polygon.area,
        quantized_area_m2=qp.area,triangulation_area_error_m2=area_error,
        quantized_triangle_area_error_m2=quantized_error,
        max_local_quantization_error_source_units=max_error,
        boundary_edges_preserved=True,source_vertices_retained=True,
        no_added_vertices=True,source_vertex_table=table,
        ring_source_keys=ring_indices,triangle_source_key="source_part_index",
        payload_sha256=sha256(payload),payload_bytes=len(payload),
        interior_height_model="unverified_piecewise_planar_boundary_TIN",
        material_table={"0":"unknown_unqualified"},camber_verified=False,
        geographic_accuracy_verified=False,vertical_datum_verified=False,
        production_admitted=False,world_compiler_admitted=False,diagnostic_geometry=True)
    # Return original source-frame polygon for inter-feature overlap diagnostics.
    footprint=Polygon([p[:2] for p in rings[0]],[[p[:2] for p in r] for r in rings[1:]])
    return payload,report,footprint

def select_features(layer,bounds,fids):
    if fids:
        if len(fids)>MAX_FEATURES or len(set(fids))!=len(fids) or min(fids)<0:
            raise ValueError("invalid feature selection")
        for fid in sorted(fids):
            f=layer.GetFeature(fid)
            if f is None:raise ValueError(f"source feature {fid} missing")
            yield f
    else:
        if bounds is None or len(bounds)!=4 or not all(math.isfinite(x) for x in bounds):
            raise ValueError("explicit source-frame bounds required")
        x0,y0,x1,y1=bounds
        if not (0<x1-x0<=MAX_WINDOW_METRES and 0<y1-y0<=MAX_WINDOW_METRES):
            raise ValueError("source window exceeds bound")
        layer.SetSpatialFilterRect(*bounds)
        for f in layer:
            yield f

def overlap_report(rows):
    if not rows:return []
    footprints=[r[2] for r in rows];tree=STRtree(footprints);pairs=[];checked=0
    for i,g in enumerate(footprints):
        for j0 in tree.query(g):
            j=int(j0)
            if j<=i:continue
            checked+=1
            if checked>MAX_OVERLAP_PAIRS:raise ValueError("overlap pair budget exceeded")
            area=g.intersection(footprints[j]).area
            if area>0:
                pairs.append(dict(a=rows[i][0],b=rows[j][0],intersection_area_m2=area,
                                  vertical_relation="unresolved",composition_allowed=False))
    return sorted(pairs,key=lambda p:(p["a"],p["b"]))

def compile_layer(gpkg,layer_name,output,bounds=None,fids=None):
    dependencies=dependency_check()
    if layer_name not in LAYERS:raise ValueError("unsupported source layer")
    if digest(gpkg)!=PIN_DBGT:raise ValueError("DBGT primary member checksum mismatch")
    ds=gdal.OpenEx(str(gpkg),gdal.OF_VECTOR|gdal.OF_READONLY,allowed_drivers=["GPKG"])
    if ds is None:raise ValueError("unreadable DBGT member")
    layer=ds.GetLayerByName(layer_name)
    if layer is None:raise ValueError("missing requested source layer")
    ref=layer.GetSpatialRef()
    if ref is None:raise ValueError("missing source CRS")
    ref=ref.Clone();ref.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    if not ref.IsSame(srs(7791)):raise ValueError("unexpected source CRS")
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    output.mkdir()
    compiled=[];rejected=[];footprints=[];total_vertices=0;scanned=0
    try:
        for f in select_features(layer,bounds,fids):
            scanned+=1
            if scanned>MAX_FEATURES:raise ValueError("source feature budget exceeded")
            fid=f.GetFID()
            if fid<0:raise ValueError("invalid source feature ID")
            staged=[]
            try:
                for i,poly in enumerate(polygon_parts(f.GetGeometryRef())):
                    payload,report,footprint=compile_polygon(poly,i)
                    total_vertices+=report["vertex_count"]
                    if total_vertices>MAX_TOTAL_VERTICES:
                        raise RuntimeError("total source vertex budget exceeded")
                    staged.append((payload,report,footprint))
                if not staged:raise ValueError("empty feature")
                if not MultiPolygon([r[2] for r in staged]).is_valid:
                    raise ValueError("invalid complete feature footprint")
            except (ValueError,shapely.errors.GEOSException) as e:
                rejected.append(dict(feature_id=fid,reason=str(e)))
                continue
            attrs={f.GetDefnRef().GetFieldDefn(i).GetName():str(f.GetField(i)) for i in range(f.GetFieldCount())}
            for payload,report,footprint in staged:
                name=f"{layer_name}-{fid}-{report['part']}"
                report.update(schema_version=1,tile_id=name,source_layer=layer_name,
                    source_feature_id=fid,source_member_sha256=PIN_DBGT,source_crs="EPSG:7791",
                    vertical_datum="unresolved",source_attributes=attrs,
                    horizontal_transform="none",vertical_transform="none",
                    source_identity_verified=True,release_rights_reviewed=False,**dependencies)
                publish(output/name,payload,report)
                compiled.append(dict(id=name,feature_id=fid,part=report["part"],
                    manifest=f"{name}/manifest.json",payload_sha256=report["payload_sha256"],
                    manifest_sha256=digest(output/name/"manifest.json"),
                    vertices=report["vertex_count"],triangles=report["triangle_count"]))
                footprints.append((name,report,footprint))
        overlaps=overlap_report(footprints)
        result=dict(schema_version=1,source_member_sha256=PIN_DBGT,source_layer=layer_name,
            source_crs="EPSG:7791",selection_bounds=bounds,selection_feature_ids=fids,
            scanned_features=scanned,compiled_parts=compiled,rejected_features=rejected,
            positive_area_overlaps=overlaps,selection_complete=scanned>0 and not rejected,
            selected_coverage_not_full_road=True,terrain_composition_allowed=False,
            production_admitted=False,world_compiler_admitted=False,**dependencies)
        # Collection manifest is the completion marker, not a gameplay approval.
        (output/"collection.json").write_text(json.dumps(result,sort_keys=True,indent=2,allow_nan=False)+"\n")
        return result
    except BaseException:
        shutil.rmtree(output)
        raise

def main():
    p=argparse.ArgumentParser()
    p.add_argument("archive",type=Path)
    p.add_argument("--layer",choices=LAYERS,required=True)
    sel=p.add_mutually_exclusive_group(required=True)
    sel.add_argument("--bounds",type=float,nargs=4,metavar=("MIN_E","MIN_N","MAX_E","MAX_N"))
    sel.add_argument("--fid",type=int,action="append")
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        gpkg=Path(temp)/"dbgt.gpkg"
        source=extract(a.archive,"dbgt.gpkg",gpkg,max_bytes=768*1024*1024)
        if source["sha256"]!=PIN_DBGT:raise ValueError("pinned DBGT member changed")
        report=compile_layer(gpkg,a.layer,a.output,a.bounds,a.fid)
    print(json.dumps({k:v for k,v in report.items() if k not in ("compiled_parts","positive_area_overlaps")},
        sort_keys=True,allow_nan=False))
    # Refuse to report a fully compiled selection when any feature was rejected.
    return 0 if report["selection_complete"] and report["compiled_parts"] else 1
if __name__=="__main__":
    raise SystemExit(main())

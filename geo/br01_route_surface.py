# SPDX-License-Identifier: GPL-3.0-only
"""BR-01 source-road continuity and numeric terrain-registration diagnostics.

Inspect serialized source geometry, never fill gaps, fit offsets, or admit
collision. Horizontal route support is exact in the planar geometry model;
terrain residuals are sampled and have no verified common vertical datum.
"""
import argparse
import json
import math
from pathlib import Path
import statistics

from shapely import union_all
from shapely.geometry import LineString, Point, Polygon
from shapely.strtree import STRtree
from geo.world_mesh import Mesh

MAX_PAIRS = 200000
MAX_SAMPLES = 4096
HEIGHT_TOL = 0.001  # numerical comparison only, not a rideability tolerance


class Surface:
    def __init__(self, mesh):
        self.faces = [tuple(mesh.vertices[i] for i in t[:3]) for t in mesh.triangles]
        self.polygons = [Polygon([(v[0], v[2]) for v in f]) for f in self.faces]
        if not self.polygons or any(not p.is_valid or p.area <= 0 for p in self.polygons):
            raise ValueError("invalid road triangles")
        self.tree = STRtree(self.polygons)

    def height(self, index, x, z):
        a,b,c = self.faces[index]
        ux,uz = b[0]-a[0],b[2]-a[2]
        vx,vz = c[0]-a[0],c[2]-a[2]
        dx,dz = x-a[0],z-a[2]
        det = ux*vz-uz*vx
        return a[1]+(dx*vz-dz*vx)/det*(b[1]-a[1])+(ux*dz-uz*dx)/det*(c[1]-a[1])

    def heights(self, point):
        return [self.height(int(i),point.x,point.y)
                for i in self.tree.query(point,predicate="intersects")]


def line_parts(geometry):
    if geometry.geom_type == "LineString" and geometry.length > 0:
        yield geometry
    elif geometry.geom_type in ("MultiLineString","GeometryCollection"):
        for part in geometry.geoms:
            yield from line_parts(part)


def audit_route(mesh, points):
    if not 2 <= len(points) <= 4096:
        raise ValueError("route point budget")
    if any(len(p)!=2 or not all(math.isfinite(x) and abs(x)<=10000 for x in p) for p in points):
        raise ValueError("invalid route points")
    route = LineString(points)
    if not 0 < route.length <= 500.00001:
        raise ValueError("route length budget")
    surface = Surface(mesh)
    rows=[]; base=0.; pairs=0; previous=None; jumps=[]
    for a,b in zip(points,points[1:]):
        line=LineString([a,b])
        length=line.length
        if length<=0:
            raise ValueError("zero-length route segment")
        events={0.:[[],[]],length:[[],[]]}
        for index in surface.tree.query(line,predicate="intersects"):
            i=int(index)
            pairs+=1
            if pairs>MAX_PAIRS:
                raise ValueError("route triangle pair budget")
            for piece in line_parts(line.intersection(surface.polygons[i])):
                lo,hi=sorted(line.project(Point(p)) for p in (piece.coords[0],piece.coords[-1]))
                if hi>lo:
                    events.setdefault(lo,[[],[]])[0].append(i)
                    events.setdefault(hi,[[],[]])[1].append(i)
        cuts=sorted(events)
        active=set()
        for lo,hi in zip(cuts,cuts[1:]):
            add,remove=events[lo]
            active.difference_update(remove)
            active.update(add)
            p,q=line.interpolate(lo),line.interpolate(hi)
            row={"start_m":base+lo,"end_m":base+hi,"length_m":hi-lo}
            if not active:
                row["status"]="gap"
                previous=None
            else:
                h0=[surface.height(i,p.x,p.y) for i in sorted(active)]
                h1=[surface.height(i,q.x,q.y) for i in sorted(active)]
                spread=max(max(h0)-min(h0),max(h1)-min(h1))
                if spread>HEIGHT_TOL:
                    row.update(status="ambiguous_height",height_spread_m=spread)
                    previous=None
                else:
                    y0,y1=statistics.mean(h0),statistics.mean(h1)
                    row.update(status="supported",start_y_m=y0,end_y_m=y1,
                               grade=(y1-y0)/(hi-lo))
                    if previous is not None:
                        jump=abs(y0-previous)
                        if jump>HEIGHT_TOL:
                            jumps.append({"chainage_m":base+lo,"height_jump_m":jump})
                    previous=y1
            rows.append(row)
        base+=length
    totals={key:math.fsum(r["length_m"] for r in rows if r["status"]==key)
            for key in ("gap","ambiguous_height","supported")}
    if not math.isclose(math.fsum(totals.values()),route.length,rel_tol=1e-10,abs_tol=1e-8):
        raise ValueError("route interval accounting failed")
    return {"route_length_m":route.length,"interval_totals_m":totals,
            "height_jumps":jumps,"max_abs_grade":max((abs(r["grade"]) for r in rows if "grade" in r),default=None),
            "intervals":rows,"triangle_pairs":pairs,
            "centerline_supported_without_detected_discontinuity":not any(r["status"]!="supported" for r in rows) and not jumps,
            "height_comparison_tolerance_m":HEIGHT_TOL,
            "continuous_ride_verified":False}


def audit_width(mesh, points):
    """Measure centered planar strips, not lanes or physical bike envelopes."""
    route=LineString(points)
    surface=union_all(Surface(mesh).polygons)
    if surface.is_empty or not surface.is_valid:
        raise ValueError("invalid road union")
    rows=[]
    for half_width in (.35,.75,1.5):
        strip=route.buffer(half_width,quad_segs=8,cap_style="flat",join_style="round")
        if strip.is_empty or not strip.is_valid or strip.area<=0:
            raise ValueError("invalid route strip")
        missing=strip.difference(surface)
        area=missing.area
        if not math.isfinite(area) or not 0<=area<=strip.area+1e-8:
            raise ValueError("strip area accounting")
        rows.append({"half_width_m":half_width,"total_strip_area_m2":strip.area,
                     "uncovered_area_m2":area,"covered_fraction":max(0.,1-area/strip.area),
                     "fully_covered":bool(surface.covers(strip))})
    # Local corridor failures locate narrower stretches without inferring lanes.
    failures=[]
    for i,(a,b) in enumerate(zip(points,points[1:])):
        seg=LineString([a,b])
        strip=seg.buffer(.35,cap_style="flat")
        if not surface.covers(strip):
            failures.append({"segment_index":i,"uncovered_area_m2":strip.difference(surface).area})
    return {"bands":rows,"narrow_strip_failed_segments":failures,
            "model":"flat caps, polygonal round joins, centered on diagnostic path",
            "arc_segments_per_quadrant":8,"lane_width_verified":False,
            "physical_clearance_verified":False,"collision_support_verified":False}


def terrain_cell(values, valid, u, v):
    """Same NE-SW diagonal and four-valid-sample rule as terrain_mesh."""
    if not 0<=u<=1 or not 0<=v<=1:
        raise ValueError("outside source cell")
    if not all(valid) or not all(math.isfinite(x) for x in values):
        return None
    nw,ne,sw,se=values
    if u+v<=1:
        return nw+(ne-nw)*u+(sw-nw)*v
    return se+(sw-se)*(1-u)+(ne-se)*(1-v)


def terrain_comparison(mesh,points,mosaic,receipt):
    from geo.terrain_mesh import open_mosaic,GRID,SHAPE,MOSAIC_SHA
    from geo.world_collection import read_bounded
    ds=open_mosaic(mosaic,json.loads(read_bounded(receipt,2*1024*1024)))
    band=ds.GetRasterBand(1)
    mask=band.GetMaskBand()
    e,n,h=mesh.origin
    surface=Surface(mesh)
    line=LineString(points)
    count=math.ceil(line.length)+1
    if count>MAX_SAMPLES:
        raise ValueError("terrain sample budget")
    samples=[]
    for i in range(count):
        chainage=line.length*i/(count-1)
        p=line.interpolate(chainage)
        road=surface.heights(p)
        row={"chainage_m":chainage,"x_m":p.x,"z_m":p.y}
        if not road or max(road)-min(road)>HEIGHT_TOL:
            row["status"]="road_missing_or_ambiguous"
        else:
            c=e+p.x-GRID[0]-.5
            r=GRID[3]-(n-p.y)-.5
            col,rr=math.floor(c),math.floor(r)
            if not (0<=col<SHAPE[0]-1 and 0<=rr<SHAPE[1]-1):
                row["status"]="outside_mosaic"
            else:
                data=band.ReadAsArray(col,rr,2,2)
                validity=mask.ReadAsArray(col,rr,2,2)
                if data is None or validity is None or data.shape!=(2,2) or validity.shape!=(2,2):
                    raise ValueError("incomplete terrain cell read")
                elevation=terrain_cell(data.ravel(),validity.ravel(),c-col,r-rr)
                if elevation is None:
                    row["status"]="terrain_nodata"
                else:
                    road_y=h+statistics.mean(road)
                    row.update(status="compared",road_source_y=road_y,terrain_source_y=float(elevation),
                               road_minus_terrain=float(road_y-elevation))
        samples.append(row)
    residuals=[r["road_minus_terrain"] for r in samples if r["status"]=="compared"]
    return {"mosaic_sha256":MOSAIC_SHA,"horizontal_hypothesis":"numeric_identity_only",
            "vertical_datum_verified":False,"offset_fitted":False,"samples":samples,
            "compared_count":len(residuals),"median_road_minus_terrain":statistics.median(residuals) if residuals else None,
            "max_abs_road_minus_terrain":max(map(abs,residuals),default=None)}


def build(road,mosaic=None,receipt=None):
    from geo.br01_pedestrian_overlay import road_identity
    m,mesh=road_identity(road)
    guide=m.get("route_guide")
    if isinstance(guide,dict) and guide.get("projection_only") is True:
        points=guide["points_xz_m"]
        scope="named_route"
        start=guide["start_chainage_m"]
        expected_length=guide["length_m"]
    elif m.get("selection_method")=="regional_source_seam_component" and m.get("municipal_route_used") is False:
        x,z,dx,dz=m["spawn"]
        if not all(math.isfinite(v) for v in (x,z,dx,dz)) or not math.isclose(math.hypot(dx,dz),1.,abs_tol=1e-6):
            raise ValueError("invalid regional spawn direction")
        points=[(x-2*dx,z-2*dz),(x+8*dx,z+8*dz)]
        scope="regional_spawn_corridor_only"
        start=None
        expected_length=10.
    else:
        raise ValueError("named route guide or explicit regional spawn required")
    report=audit_route(mesh,points)
    if not math.isclose(report["route_length_m"],expected_length,abs_tol=1e-5,rel_tol=1e-9):
        raise ValueError("diagnostic path length mismatch")
    report["width_support"]=audit_width(mesh,points)
    report.update(schema_version=1,kind="br01_route_surface_diagnostic",path_scope=scope,
                  road_payload_sha256=m["payload_sha256"],origin_east_north_height=list(mesh.origin),
                  route_start_chainage_m=start,production_admitted=False,
                  terrain_collision_enabled=False,geographic_accuracy_verified=False,gameplay_verified=False)
    if (mosaic is None)!=(receipt is None):
        raise ValueError("mosaic and receipt required together")
    if mosaic is not None:
        report["terrain"]=terrain_comparison(mesh,points,mosaic,receipt)
    return report


def self_test():
    def mesh(spans):
        verts=[];tris=[]
        for x0,x1,y0,y1 in spans:
            i=len(verts)
            verts.extend([(x0,y0,0,i),(x0,y0,1,i+1),(x1,y1,0,i+2),(x1,y1,1,i+3)])
            tris.extend([(i,i+1,i+2,0,0),(i+2,i+1,i+3,0,0)])
        return Mesh((0.,0.,0.),tuple(verts),tuple(tris))
    points=[(0.,.5),(3.,.5)]
    a=audit_route(mesh([(0,1,0,0),(2,3,0,0)]),points)
    assert math.isclose(a["interval_totals_m"]["gap"],1.) and not a["centerline_supported_without_detected_discontinuity"]
    b=audit_route(mesh([(0,1,0,1),(1,3,2,4)]),points)
    assert len(b["height_jumps"])==1 and math.isclose(b["height_jumps"][0]["height_jump_m"],1.)
    c=audit_route(mesh([(0,1,0,1),(1,3,1,3)]),points)
    assert c["centerline_supported_without_detected_discontinuity"] and math.isclose(c["max_abs_grade"],1.)
    d=audit_route(mesh([(0,3,0,0),(0,3,1,1)]),points)
    assert math.isclose(d["interval_totals_m"]["ambiguous_height"],3.)
    width=audit_width(mesh([(0,3,0,0)]),points)
    assert width["bands"][0]["fully_covered"]
    assert not width["bands"][1]["fully_covered"]
    assert math.isclose(width["bands"][1]["covered_fraction"],2/3)
    gap=audit_width(mesh([(0,1,0,0),(2,3,0,0)]),points)
    assert not gap["bands"][0]["fully_covered"] and len(gap["narrow_strip_failed_segments"])==1
    assert terrain_cell([0,2,4,10],[1]*4,.25,.25)==1.5
    assert terrain_cell([0,2,4,10],[1]*4,.75,.75)==6.5
    assert terrain_cell([0,2,4,10],[1,1,0,1],.25,.25) is None
    print("BR01_ROUTE_SURFACE SELF-TEST PASS (synthetic only)")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("road",type=Path,nargs="?")
    p.add_argument("--mosaic",type=Path)
    p.add_argument("--mosaic-receipt",type=Path)
    p.add_argument("--output",type=Path)
    p.add_argument("--self-test",action="store_true")
    a=p.parse_args()
    if a.self_test:
        self_test()
        return
    if a.road is None or a.output is None:
        p.error("road and --output required")
    report=build(a.road,a.mosaic,a.mosaic_receipt)
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,allow_nan=False)
        f.write("\n")
    print(json.dumps({k:report[k] for k in ("kind","route_length_m","interval_totals_m","centerline_supported_without_detected_discontinuity")},allow_nan=False))


if __name__=="__main__":
    main()

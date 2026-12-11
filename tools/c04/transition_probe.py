# SPDX-License-Identifier: GPL-3.0-only
"""C04 full-ground diagnostic: common topology and screened height fitting.

The DTM has an unverified datum. This is a feasibility study, not a
geographical correction, ride surface, or automatic production admission.
Keep the paved TIN constraints; compare screening lengths, never choose
one from smoothness alone. All unpaved cells are unclassified, not verified
rideable terrain. No building or retaining-wall semantics inferred.
"""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import polygonize
from shapely.strtree import STRtree
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import spsolve
from geo.world_mesh import Mesh, decode, encode, publish, sha256, MAX_PAYLOAD, MAX_VERTICES, MAX_TRIANGLES
from geo.world_collection import read_bounded, DBGT
from geo.terrain_mesh import MOSAIC_SHA, GRID as DTM_GRID
from tools.c04.paved_tin import plane, stats

SIDE=220
STEP=2
GRID=.00005
SCREEN=(2.,5.,10.)
MAX_NPZ=2*1024*1024
MAX_META=4*1024*1024

def load(paved,controls):
    m=json.loads(read_bounded(paved/"manifest.json",MAX_META))
    raw=read_bounded(paved/"mesh.brmesh",MAX_PAYLOAD)
    c=json.loads(read_bounded(controls/"controls.json",MAX_META))
    data=read_bounded(controls/"dtm-window.npz",MAX_NPZ)
    if (m.get("kind")!="c04_paved_ground_candidate" or m.get("source_member_sha256")!=DBGT
            or m.get("payload_sha256")!=sha256(raw) or m.get("production_admitted") is not False
            or m.get("terrain_fusion") is not False or m.get("bounds_epsg7791")!=[551120.,5061520.,551340.,5061740.]
            or c.get("scope")!="c04_terrain_boundary_controls" or c.get("paved_payload_sha256")!=sha256(raw)
            or c.get("dtm_window_sha256")!=sha256(data) or c.get("source_mosaic_sha256")!=MOSAIC_SHA
            or c.get("alignment_hypothesis")!="numeric_identity_only" or c.get("vertical_datum_verified") is not False
            or c.get("source_heights_modified") is not False):
        raise ValueError("unqualified input identity")
    q=decode(raw)
    if q.version!=2 or list(q.origin)!=m["origin_east_north_height"] or len(q.vertices)!=m["vertex_count"] or len(q.triangles)!=m["triangle_count"]:
        raise ValueError("paved payload metadata mismatch")
    import io,zipfile
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if {v.filename for v in archive.infolist()}!={"elevation.npy","source_col.npy","source_row.npy","geotransform.npy"} or sum(v.file_size for v in archive.infolist())>8*1024*1024:
            raise ValueError("unexpected DTM array archive")
    with np.load(io.BytesIO(data),allow_pickle=False) as d:
        a=d["elevation"];col=int(d["source_col"]);row=int(d["source_row"]);gt=tuple(d["geotransform"])
    if (gt!=DTM_GRID or a.ndim!=2 or a.dtype!=np.float64 or a.size>1000000
            or not np.isfinite(a).all() or [col,row,a.shape[1],a.shape[0]]!=c["source_window_col_row_width_height"]):
        raise ValueError("DTM window metadata or coverage mismatch")
    return q,m,c,(a,col,row,gt)

def common_topology(q):
    vertices=np.array([v[:3] for v in q.vertices],dtype=np.float64)
    old=np.array([t[:3] for t in q.triangles],dtype=np.int64)
    xy=vertices[:,[0,2]]
    polys=[Polygon(xy[t]) for t in old]
    tree=STRtree(polys)
    core=box(0,0,SIDE,SIDE)
    lines=[core.boundary]+[LineString([(x,0),(x,SIDE)]) for x in range(STEP,SIDE,STEP)]+[LineString([(0,y),(SIDE,y)]) for y in range(STEP,SIDE,STEP)]
    lines.extend(p.boundary for p in polys)
    noded=shapely.union_all(lines,grid_size=GRID)
    if shapely.get_num_coordinates(noded)>500000:raise ValueError("linework budget")
    coords=[];ids={};faces=[];labels=[];fixed=defaultdict(list)
    for cell in polygonize(noded):
        p=cell.representative_point()
        if not core.covers(cell) or not cell.is_valid or cell.area<=0:raise ValueError("invalid cell")
        hits=tree.query(p,predicate="covered_by")
        if len(hits)>1:raise ValueError("ambiguous paved triangle")
        k=int(hits[0]) if len(hits) else -1
        xyz=[(x,z,y) for x,y,z in vertices[old[k]]] if k>=0 else None
        for t in shapely.constrained_delaunay_triangles(cell).geoms:
            if not cell.covers(t):raise ValueError("triangle outside cell")
            a,b,c=list(t.exterior.coords)[:3]
            # Clockwise in local X/Z gives +Y.
            if (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])>0:b,c=c,b
            face=[]
            for v in (a,b,c):
                if v not in ids:ids[v]=len(coords);coords.append(v)
                i=ids[v];face.append(i)
                if xyz is not None:fixed[i].append(plane(v,xyz))
            faces.append(face);labels.append(k)
            if len(faces)>MAX_TRIANGLES or len(coords)>MAX_VERTICES:raise ValueError("mesh budget")
    if not fixed:raise ValueError("no hard constraints")
    span=max(max(v)-min(v) for v in fixed.values())
    if span>.001:raise ValueError("incompatible paved constraints")
    xy=np.asarray(coords,dtype=np.float64)
    tri=np.asarray(faces,dtype=np.int64);labels=np.asarray(labels,dtype=np.int64)
    fi=np.array(sorted(fixed),dtype=np.int64)
    fy=np.array([math.fsum(fixed[i])/len(fixed[i]) for i in fi])
    # Validate the actual quantized geometry used by the native payload.
    xq=xy.astype(np.float32).astype(np.float64)
    if len(set(map(tuple,xq)))!=len(xq):raise ValueError("quantized XY collision")
    projected=[Polygon(xq[t]) for t in tri]
    a=xq[tri[:,1]]-xq[tri[:,0]];b=xq[tri[:,2]]-xq[tri[:,0]]
    cross=a[:,0]*b[:,1]-a[:,1]*b[:,0]
    if np.any(cross>=0):raise ValueError("quantized degeneracy or winding")
    area=-cross/2
    union=shapely.union_all(projected)
    overlap=max(0.,float(area.sum())-union.area)
    missing=core.difference(union).area;outside=union.difference(core).area
    paved_union=shapely.union_all(polys)
    new_paved=shapely.union_all([p for p,k in zip(projected,labels) if k>=0])
    paved_error=paved_union.symmetric_difference(new_paved).area
    if max(missing,outside,overlap)>1e-6 or paved_error>.03:raise ValueError(f"coverage budget: missing={missing}, outside={outside}, overlap={overlap}, paved_difference={paved_error}")
    edges=Counter();directions=Counter()
    for a,b,c in tri:
        for i,j in ((a,b),(b,c),(c,a)):
            key=tuple(sorted((int(i),int(j))))
            edges[key]+=1;directions[key]+=1 if i<j else -1
    outer=0
    for (a,b),count in edges.items():
        if count==1:
            if not core.boundary.covers(LineString([xq[a],xq[b]])):raise ValueError("unpaired interior edge")
            outer+=1
        elif count!=2 or directions[a,b]!=0:raise ValueError("nonmanifold or inconsistent edges")
    return xy,xq,tri,labels,fi,fy,np.array(list(edges)),area,{
        "vertex_count":len(xy),"triangle_count":len(tri),"hard_constraint_vertices":len(fi),
        "max_paved_constraint_span_m":span,"missing_area_m2":missing,"outside_area_m2":outside,
        "overlap_area_m2":overlap,"paved_projection_difference_m2":paved_error,
        "min_projected_triangle_area_m2":float(area.min()),"outer_edges":outer,"unpaired_interior_edges":0}

def dtm_values(xy,origin,window):
    a,col,row,gt=window;e,n,h=origin
    c=(e+xy[:,0]-gt[0])/gt[1]-.5-col
    r=(n-xy[:,1]-gt[3])/gt[5]-.5-row
    i=np.floor(c).astype(np.int64);j=np.floor(r).astype(np.int64);u=c-i;v=r-j
    if np.any(i<0) or np.any(j<0) or np.any(i+1>=a.shape[1]) or np.any(j+1>=a.shape[0]):
        raise ValueError("DTM coverage")
    nw,ne,sw,se=a[j,i],a[j,i+1],a[j+1,i],a[j+1,i+1]
    return np.where(u+v<=1,nw+(ne-nw)*u+(sw-nw)*v,
                    se+(sw-se)*(1-u)+(ne-se)*(1-v))-h

def solve(q,topo,window,root):
    xy,xq,tri,labels,fixed,y,edges,area,summary=topo
    dtm=dtm_values(xy,q.origin,window)
    n=len(xy);a,b=edges.T
    length=np.linalg.norm(xy[a]-xy[b],axis=1)
    if np.any(length<=0):raise ValueError("zero-length edge")
    w=1/length
    W=coo_matrix((np.r_[w,w],(np.r_[a,b],np.r_[b,a])),shape=(n,n)).tocsr()
    mass=np.bincount(np.r_[a,b],weights=np.r_[w*length**2,w*length**2],minlength=n)
    L=diags(np.asarray(W.sum(axis=1)).ravel())-W
    free=np.setdiff1d(np.arange(n),fixed)
    d0=y-dtm[fixed];reports=[]
    for radius in SCREEN:
        # Positive-weight screened graph energy. Hard constraints on all
        # paved vertices. Screening length is NOT a hard support radius;
        # no claim of preserving a verified wall or grade discontinuity.
        A=L+diags(mass/radius**2)
        correction=np.zeros(n);correction[fixed]=d0
        correction[free]=spsolve(A[free][:,free].tocsc(),-A[free][:,fixed]@d0)
        if not np.isfinite(correction).all():raise ValueError("nonfinite solution")
        residual=float(np.max(np.abs(A[free]@correction)))
        if residual>1e-6 or np.max(correction)>max(0.,float(d0.max()))+1e-6 or np.min(correction)<min(0.,float(d0.min()))-1e-6:
            raise ValueError("solver residual or maximum principle")
        z=dtm+correction
        mesh=Mesh(q.origin,tuple((float(x),float(alt),float(south),i) for i,((x,south),alt) in enumerate(zip(xy,z))),
                  tuple((int(a),int(b),int(c),0,int(k) if k>=0 else 0xffffffff) for (a,b,c),k in zip(tri,labels)),2)
        raw=encode(mesh);actual=decode(raw)
        xyz=np.asarray([v[:3] for v in actual.vertices],dtype=np.float64)
        if not np.array_equal(xyz[:,[0,2]],xq):raise ValueError("serialized XY mismatch")
        fixed_error=float(np.max(np.abs(xyz[fixed,1]-y)))
        if fixed_error>.001:raise ValueError("hard paved constraint moved")
        # Independent check at all original paved vertices, nearest
        # quantized point only; additionally retain original face labels.
        old=np.asarray([v[:3] for v in q.vertices],dtype=np.float64)
        index=STRtree([Point(*p) for p in xq])
        nearest=np.array([int(index.nearest(Point(x,z))) for x,_,z in old])
        old_xy=float(np.max(np.linalg.norm(xyz[nearest][:,[0,2]]-old[:,[0,2]],axis=1)))
        old_y=float(np.max(np.abs(xyz[nearest,1]-old[:,1])))
        if old_xy>.00015 or old_y>.001:raise ValueError("original paved vertex fidelity")
        normals=np.cross(xyz[tri[:,1]]-xyz[tri[:,0]],xyz[tri[:,2]]-xyz[tri[:,0]])
        if np.any(normals[:,1]<=0):raise ValueError("serialized face winding")
        slope=np.linalg.norm(normals[:,[0,2]],axis=1)/normals[:,1];terrain=labels<0
        report={"kind":"c04_full_ground_transition_diagnostic",**summary,
            "screening_length_parameter_m":radius,"grid_spacing_m":STEP,"noding_grid_m":GRID,
            "free_vertices":len(free),"source_dtm_mosaic_sha256":MOSAIC_SHA,
            "paved_payload_sha256":sha256(encode(q)),"solver_residual_max":residual,
            "original_paved_vertex_xy_error_max_m":old_xy,"original_paved_vertex_y_error_max_m":old_y,
            "hard_constraint_serialized_error_max_m":fixed_error,
            "free_vertex_absolute_correction_m":stats(list(map(float,np.abs(correction[free])))),
            "free_vertices_changed_over_1_m":int(np.sum(np.abs(correction[free])>1)),
            "unpaved_slope_over_100_percent_area_m2":float(area[terrain&(slope>1)].sum()),
            "unpaved_slope_over_200_percent_area_m2":float(area[terrain&(slope>2)].sum()),
            "max_unpaved_slope":float(slope[terrain].max()),
            "paved_slope_over_100_percent_area_m2":float(area[~terrain&(slope>1)].sum()),
            "paved_faces_source_key":"original paved triangle index; 0xffffffff unclassified",
            "payload_sha256":sha256(raw),"payload_bytes":len(raw),"origin_east_north_height":list(q.origin),
            "vertical_datum_verified":False,"retaining_walls_verified":False,
            "continuous_accessible_ground_verified":False,"native_collision_verified":False,
            "geographic_accuracy_verified":False,"production_admitted":False}
        publish(root/("screen-"+str(int(radius))),raw,report)
        reports.append(report)
        print(json.dumps(report,sort_keys=True,allow_nan=False))
    return reports

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("paved",type=Path);p.add_argument("controls",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args()
    q,m,c,window=load(a.paved,a.controls)
    a.output.mkdir(parents=True,exist_ok=False)
    reports=solve(q,common_topology(q),window,a.output)
    with (a.output/"comparison.json").open("x") as f:
        json.dump({"scope":"c04_transition_diagnostic_comparison","candidates":reports,
                   "selected_candidate":None,"production_admitted":False},f,indent=2,sort_keys=True,allow_nan=False)

if __name__=="__main__":main()

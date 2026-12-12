# SPDX-License-Identifier: GPL-3.0-only
"""Compare road-only elevation hypotheses on the exact owner-reviewed layout.

Fit to interior terrain raster controls, not to the 26 reserved spot heights.
Preserve XY and original triangle provenance; do not infer vertical walls,
flatten real roads, use off-road extrapolation, or admit a new ride mesh.
"""
import argparse
import csv
import io
import json
from pathlib import Path
import numpy as np
from scipy import sparse
from scipy.ndimage import maximum_filter, minimum_filter
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree
import shapely
from shapely.geometry import LineString, Point, shape
from shapely.affinity import affine_transform
from shapely.strtree import STRtree
from geo.world_mesh import Mesh, decode, encode
from tools.c04 import street_preview as s

SURVEY="d6b9a0f5d208c0d8642bc2c641f4ae31e67820472e0f019fed166cbd211b6c48"
DTM="60f7db1d570759ca523abb82bafdaf1552fe7ece8597514fd62ca4d00263644a"
ROADS={"Largo Colle Aperto","Largo di Porta Sant'Alessandro","Viale delle Mura",
       "Via Costantino Beltrami","Via Tre Armi","Via Borgo Canale","Via San Vigilio",
       "Via Felice Cavagnis","Via Sudorno"}
REGS=(.1,1.,5.,20.,100.)
STEP=2.
N=111

def terrain(raw):
    with np.load(io.BytesIO(raw),allow_pickle=False) as ds:
        a=ds["elevation"];gt=ds["geotransform"];col=int(ds["source_col"]);row=int(ds["source_row"])
    if a.shape!=(226,226) or a.dtype!=np.float64 or not np.isfinite(a).all() or (col,row)!=(2930,2702) or not np.array_equal(gt,[548187.5,1,0,5064444.5,0,-1]):
        raise ValueError("unexpected terrain window")
    def sample(xy):
        c=(xy[:,0]+s.ORIGIN[0]-gt[0])/gt[1]-.5-col
        r=(s.ORIGIN[1]-xy[:,1]-gt[3])/gt[5]-.5-row
        i,j=np.floor(c).astype(int),np.floor(r).astype(int)
        if np.any(i<0) or np.any(j<0) or np.any(i+1>=a.shape[1]) or np.any(j+1>=a.shape[0]):
            raise ValueError("terrain sampling outside window")
        u,w=c-i,r-j;nw,ne,sw,se=a[j,i],a[j,i+1],a[j+1,i],a[j+1,i+1]
        return np.where(u+w<=1,nw+(ne-nw)*u+(sw-nw)*w,se+(sw-se)*(1-u)+(ne-se)*(1-w))-s.ORIGIN[2]
    return sample

def basis(p, *, shape=(N, N), offset=(0., 0.)):
    p = (np.asarray(p, dtype=float) - offset) / STEP
    rows, cols = shape
    if np.any(p < 0) or np.any(p > [cols - 1, rows - 1]):
        raise ValueError("basis domain")
    ij = np.minimum(np.floor(p).astype(int), [cols - 2, rows - 2])
    i, j = ij.T
    u, w = (p - ij).T
    inds = np.column_stack([j*cols+i, j*cols+i+1, (j+1)*cols+i, (j+1)*cols+i+1])
    weights = np.column_stack([(1-u)*(1-w), u*(1-w), (1-u)*w, u*w])
    return sparse.csr_matrix((weights.ravel(), (np.repeat(np.arange(len(p)), 4), inds.ravel())),
                             shape=(len(p), rows * cols))

def grid(step):
    axis=np.arange(0,221,step,dtype=float)
    return np.stack(np.meshgrid(axis,axis),axis=-1).reshape(-1,2)

def interpolator(xy,faces,coords):
    t=xy[faces];tree=STRtree(shapely.polygons(t))
    i,j=tree.query(shapely.points(coords),predicate="covered_by")
    a=t[j];u=np.linalg.solve(np.stack([a[:,1]-a[:,0],a[:,2]-a[:,0]],axis=-1),(coords[i]-a[:,0])[...,None])[...,0]
    w=np.column_stack([1-u.sum(axis=1),u])
    def at(y):
        values=(y[faces[j]]*w).sum(axis=1)
        lo=np.full(len(coords),np.inf);hi=np.full(len(coords),-np.inf)
        np.minimum.at(lo,i,values);np.maximum.at(hi,i,values)
        if not np.isfinite(lo).all() or np.max(hi-lo)>.001:raise ValueError("missing or ambiguous height sample")
        return lo
    return at

def errors(pred,actual):
    e=abs(pred-actual)
    return {"count":len(e),"median_abs_m":float(np.median(e)),"max_abs_m":float(e.max()),"rmse_m":float(np.sqrt(np.mean(e**2)))}

def grades(xy,tri,areas,y):
    v=np.column_stack([xy[:,0],y,xy[:,1]])[tri]
    n=np.cross(v[:,1]-v[:,0],v[:,2]-v[:,0])
    if np.any(n[:,1]<=0):raise ValueError("road winding")
    g=np.linalg.norm(n[:,[0,2]],axis=1)/n[:,1]
    order=np.argsort(g);p95=g[order][np.searchsorted(np.cumsum(areas[order]),areas.sum()*.95)]
    return {"max":float(g.max()),"area_weighted_p95":float(p95),
            **{f"area_above_{int(k*100)}pct_m2":float(areas[g>k].sum()) for k in (.2,.5,1.)}},g

def profiles(osm,road,xy,tri):
    import fiona

    out=[]
    with fiona.open(osm,layer="osm_roads") as ds:
        if ds.crs.to_epsg()!=7791:raise ValueError("OSM CRS")
        for r in ds:
            tags=json.loads(r["properties"]["tags_json"])
            name=tags.get("name")
            if name not in ROADS or tags.get("highway") not in ("tertiary","unclassified","residential"):continue
            local=affine_transform(shape(r.geometry),[1,0,0,-1,-s.ORIGIN[0],s.ORIGIN[1]])
            q=local.intersection(road.buffer(-.1))
            for line in [q] if q.geom_type=="LineString" else getattr(q,"geoms",[]):
                if line.geom_type!="LineString" or line.length<3:continue
                d=np.linspace(0,line.length,int(np.ceil(line.length))+1)
                coords=shapely.get_coordinates(shapely.line_interpolate_point(line,d))
                out.append((name,r["properties"]["osm_id"],d,coords))
    if not out:raise ValueError("no named profiles")
    return out

def road_fits(sample, road, xy, regularizations):
    """Evaluate the road lattice, leaving its off-road use to the caller."""
    px=grid(1);zz=sample(px);rr=zz.reshape(221,221)
    interior=shapely.contains(road.buffer(-.8),shapely.points(px))
    rg=(maximum_filter(rr,size=3)-minimum_filter(rr,size=3)).ravel()
    keep=interior&(rg<.7);xx=px[keep];yy=zz[keep]
    if len(xx)!=6396 or interior.sum()-keep.sum()!=294:raise ValueError("raster controls changed")
    g=grid(STEP);A=basis(xx);B=basis(xy);D=sparse.diags([1.,-2.,1.],[0,1,2],shape=(N-2,N))
    L=sparse.vstack([sparse.kron(sparse.eye(N),D),sparse.kron(D,sparse.eye(N))]).tocsr()
    dist=shapely.distance(shapely.points(g),road)
    w0=np.where(dist>10,.1,.0001);prior=sample(g);M=A.T@A+sparse.diags(w0);H=L.T@L;rhs=A.T@yy+w0*prior
    for reg in regularizations:
        sol=spsolve(M+reg*H,rhs)
        if not np.isfinite(sol).all():raise ValueError("nonfinite fit")
        yield B@sol, float(np.sqrt(np.mean((A@sol-yy)**2))), xx

def main():
    import trimesh

    p=argparse.ArgumentParser(description=__doc__)
    for k in ("input","reference","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();root=a.input
    raw=s.pinned(root/"c04-transition-probe/screen-5/mesh.brmesh",s.GROUND,4*1024*1024)
    q=decode(raw)
    if len(q.vertices)!=23803 or len(q.triangles)!=47090 or tuple(q.origin)!=s.ORIGIN:raise ValueError("ground identity")
    v=np.asarray([r[:3] for r in q.vertices],dtype=float);f=np.asarray(q.triangles,dtype=np.uint32);tri=f[:,:3]
    xy=v[:,[0,2]];old=v[:,1]
    _,pf=s.mesh(root/"c04-paved/mesh.brmesh",s.PAVED,1795,2241)
    pm=json.loads(s.pinned(root/"c04-paved/manifest.json",s.PAVED_META,4*1024*1024))
    pc=np.array([pm["cells"][int(i)]["classification"] for i in pf[:,4]])
    labels=np.full(len(f),"unclassified",dtype="<U16");ix=f[:,4]!=0xffffffff
    labels[ix]=pc[f[ix,4]]
    roadix=labels=="road";rt=tri[roadix];rp=shapely.polygons(xy[rt]);areas=shapely.area(rp);road=shapely.union_all(rp)
    if len(rt)!=13359 or not road.is_valid:raise ValueError("road partition")
    sample=terrain(s.pinned(root/"c04-terrain-controls/dtm-window.npz",DTM,1024*1024))
    survey=json.loads(s.pinned(root/"c04-survey-evidence/survey-evidence.json",SURVEY,1024*1024))
    rows=[r for r in survey["source_features"]["PT_QUO"] if r["attributes"]["PT_QUO_SED"]=="0101"]
    if len(rows)!=26 or any(r["attribute_minus_geometry_z"]!=0 for r in rows):raise ValueError("road spot identity")
    ss=np.asarray([r["xyz"] for r in rows]);sxy=np.column_stack([ss[:,0]-s.ORIGIN[0],s.ORIGIN[1]-ss[:,1]]);sz=ss[:,2]-s.ORIGIN[2]
    spot=interpolator(xy,tri,sxy)
    # Road observations alone are evaluation, never fitted constraints.
    # Exclude raster samples within .8m of road boundary and samples whose
    # local 3x3 elevation range exceeds .7m; these are possible walls/levels.
    # The full-domain taper is for reproducing spot evaluations at the
    # handful of observations outside the strict road label; NOT exported
    # as a full-world mesh because adjoining levels are unresolved.
    d=shapely.distance(shapely.points(xy),road);taper=np.clip(1-d/10,0,1)**2*(1+2*np.clip(d/10,0,1))
    candidates={"original":old,"direct_dtm":sample(xy)};fits={}
    for reg,(fit,rmse,xx) in zip(REGS,road_fits(sample,road,xy,REGS)):
        key="fit_"+str(reg)
        candidates[key]=old+(fit-old)*taper
        fits[key]={"interior_raster_rmse_m":rmse}
    osm=a.reference/"osm-reference.gpkg";s.pinned(osm,s.OSM,4*1024*1024)
    lines=profiles(osm,road,xy,tri)
    coordinates=np.concatenate([x[3] for x in lines]);at=interpolator(xy,tri,coordinates)
    prof={k:at(y) for k,y in candidates.items()};results={}
    for k,y in candidates.items():
        gr,_=grades(xy,rt,areas,y)
        ev=errors(spot(y),sz)
        road_stats={};offset=0
        for name,way,chain,coords in lines:
            z=prof[k][offset:offset+len(chain)];offset+=len(chain)
            r=road_stats.setdefault(name,{"length_m":0.,"max_longitudinal_grade":0.})
            r["length_m"]+=float(chain[-1])
            r["max_longitudinal_grade"]=max(r["max_longitudinal_grade"],float(np.max(abs(np.diff(z)/np.diff(chain)))))
        results[k]={"spot_errors":ev,"road_grades":gr,"named_profiles":road_stats,**fits.get(k,{})}
    # Pick a diagnostic comparison by explicit engineering criteria:
    # eliminate >100% faces, reserve point RMSE <.1m, least regularization.
    # This is not a real-road speed/grade standard or independent survey proof.
    eligible=[k for k in fits if results[k]["road_grades"]["area_above_100pct_m2"]==0 and results[k]["spot_errors"]["rmse_m"]<.1]
    if not eligible or eligible[0]!="fit_5.0":raise ValueError("candidate selection changed")
    selected=eligible[0];y=candidates[selected];used,inv=np.unique(rt,return_inverse=True)
    newv=tuple((q.vertices[i][0],float(y[i]),q.vertices[i][2],q.vertices[i][3]) for i in used)
    faces=tuple(tuple(map(int,(*ids,*orig[3:]))) for ids,orig in zip(inv.reshape(-1,3),f[roadix]))
    before=encode(Mesh(q.origin,tuple(q.vertices[i] for i in used),faces,2))
    after=encode(Mesh(q.origin,newv,faces,2))
    ob,nb=decode(before),decode(after)
    if ob.triangles!=nb.triangles or any((x[0],x[2],x[3])!=(z[0],z[2],z[3]) for x,z in zip(ob.vertices,nb.vertices)):raise ValueError("road horizontal geometry changed")
    a.output.mkdir(parents=True,exist_ok=False)
    for name,payload,m in (("before",before,ob),("candidate",after,nb)):
        (a.output/(name+".brmesh")).write_bytes(payload)
        # Separate road-only GLBs, same origin and topology. No collision.
        mesh=trimesh.Trimesh(vertices=[r[:3] for r in m.vertices],faces=[r[:3] for r in m.triangles],process=False)
        blob=trimesh.exchange.gltf.export_glb(trimesh.Scene(mesh),include_normals=True)
        loaded=trimesh.load(io.BytesIO(blob),file_type="glb",force="mesh",process=False)
        if not np.array_equal(mesh.vertices,loaded.vertices) or not np.array_equal(mesh.faces,loaded.faces):raise ValueError("road GLB roundtrip")
        (a.output/(name+".glb")).write_bytes(blob)
    with (a.output/"profiles.csv").open("w",newline="") as file:
        w=csv.writer(file);w.writerow(["road","osm_way","segment","chainage_m","east_m","north_m",*candidates])
        offset=0
        for seg,(name,way,chain,coords) in enumerate(lines):
            for i,(l,pos) in enumerate(zip(chain,coords)):
                w.writerow([name,way,seg,float(l),float(pos[0]+s.ORIGIN[0]),float(s.ORIGIN[1]-pos[1]),*[float(prof[k][offset+i]+s.ORIGIN[2]) for k in candidates]])
            offset+=len(chain)
    with (a.output/"spot-residuals.csv").open("w",newline="") as file:
        w=csv.writer(file);w.writerow(["source_fid","east_m","north_m","survey_z_m","old_z_m","candidate_z_m","raster_z_m","inside_road"])
        for r,coord,e,o1,n1,d1 in zip(rows,sxy,ss,spot(old),spot(y),sample(sxy)):
            w.writerow([r["fid"],*e.tolist(),float(o1+s.ORIGIN[2]),float(n1+s.ORIGIN[2]),float(d1+s.ORIGIN[2]),bool(road.covers(Point(coord)))])
    _,grade=grades(xy,rt,areas,y);bad=np.flatnonzero(grade>.2)
    # Source-bound geometry for QGIS review, not asserted road defects:
    # steep faces may be roadside structures or level ambiguity.
    features=[]
    for j in bad:
        poly=affine_transform(rp[j],[1,0,0,-1,s.ORIGIN[0],s.ORIGIN[1]])
        features.append({"type":"Feature","geometry":shapely.geometry.mapping(poly),"properties":{"source_triangle":int(np.flatnonzero(roadix)[j]),"candidate_grade":float(grade[j]),"status":"requires_level_or_road_edge_review"}})
    (a.output/"steep-road-evidence.geojson").write_text(json.dumps({"type":"FeatureCollection","crs":{"type":"name","properties":{"name":"EPSG:7791"}},"features":features}))
    report={"scope":"c04_road_height_diagnostic","selected":selected,"source_ground_sha256":s.GROUND,"source_dtm_sha256":DTM,"source_survey_sha256":SURVEY,
            "road_raster_controls":len(xx),"rejected_interior_controls":294,"reserved_road_spot_count":26,
            "spot_controls_not_fit":True,"survey_independence_verified":False,"direct_raster_spot_errors":errors(sample(sxy),sz),
            "candidate_road_vertex_count":len(used),"road_triangle_count":len(faces),"max_road_height_change_m":float(abs(y[used]-old[used]).max()),
            "max_road_distance_to_retained_raster_control_m":float(cKDTree(xx).query(xy[used])[0].max()),"candidate_payload_sha256":s.sha(after),
            "results":results,"horizontal_layout_preserved":True,"road_only":True,"adjoining_ground_reconciled":False,
            "vertical_datum_verified":False,"geographic_accuracy_verified":False,"production_admitted":False,
            "attribution":["Regione Lombardia DBGT and DTM; preserve original source metadata","© OpenStreetMap contributors (ODbL 1.0), named-profile evaluation only"]}
    (a.output/"report.json").write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n")
    print(json.dumps(report,sort_keys=True,allow_nan=False))
if __name__=="__main__":main()

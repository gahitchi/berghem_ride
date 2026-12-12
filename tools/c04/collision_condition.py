# SPDX-License-Identifier: GPL-3.0-only
"""Condition the diagnostic C04 mesh for Jolt's pinned 21-bit triangle codec.

Collapse short edges using the manifold link condition; no face filtering.
Keep original vertices at their exact positions, preserve the square outer
boundary, and independently compare the continuous old/new height fields.
The codec emulation is conservative, not a substitute for native tests.
"""
from collections import Counter
import numpy as np
import shapely
from shapely.geometry import box, LineString
from shapely.strtree import STRtree
from geo.world_mesh import Mesh, decode, encode, sha256

SOURCE="f82edc60873827a572640c65d0a113ed5f8d51d4854f84bb9ac35ff61eca0905"
NATIVE="d5afb0cf8957f100b658db573577fbd1662bf4f827d6b2725fb4a79f53830b53"
SIDE=220.
MAX_COLLAPSE=.015
MIN_CROSS=4e-6
MAX_HEIGHT_ERROR=.001
CODEC_MASK=2**21-1

def quantized(v):
    # Jolt TriangleCodecIndexed8BitPackSOA4Flags::ValidationContext at
    # pinned revision 0373ec0: round positive normalized float32 coordinates.
    mn=v.min(0).astype("f4")
    span=(v.max(0)-v.min(0)).astype("f4")
    if np.any(span<=0):raise ValueError("invalid C04 bounding box")
    scale=np.float32(CODEC_MASK)/span
    q=((v.astype("f4")-mn)*scale+np.float32(.5)).astype(np.int32)
    return (q.astype("f4")*(span/np.float32(CODEC_MASK))+mn).astype(float)

def crosses(t):
    return np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])

def quality(v,qv,t):
    a=crosses(v[t]);b=crosses(qv[t])
    return ((a[:,1]>0)&(b[:,1]>0)&(np.linalg.norm(a,axis=1)>MIN_CROSS)
            &(np.linalg.norm(b,axis=1)>MIN_CROSS))

def height(t,xy):
    c=crosses(t)
    return t[:,0,1]-(c[:,0]*(xy[:,0]-t[:,0,0])+c[:,2]*(xy[:,1]-t[:,0,2]))/c[:,1]

def coverage(v,f):
    polys=shapely.polygons(v[f[:,:3]][:,:,[0,2]])
    union=shapely.union_all(polys);domain=box(0,0,SIDE,SIDE)
    missing=domain.difference(union).area;outside=union.difference(domain).area
    overlap=max(0.,float(shapely.area(polys).sum())-union.area)
    if max(missing,outside,overlap)>1e-6:raise ValueError("collision coverage budget")
    edges=Counter();directions=Counter()
    for a,b,c in f[:,:3]:
        for i,j in ((a,b),(b,c),(c,a)):
            k=tuple(sorted((int(i),int(j))));edges[k]+=1;directions[k]+=1 if i<j else -1
    for (a,b),count in edges.items():
        if count==1:
            if not domain.boundary.covers(LineString(v[[a,b]][:,[0,2]])):raise ValueError("unpaired interior edge")
        elif count!=2 or directions[a,b]!=0:raise ValueError("nonmanifold edge")
    return polys,{"missing_m2":missing,"outside_m2":outside,"overlap_m2":overlap,"unpaired_interior_edges":0}

def compare_heights(oldv,oldf,v,f,active,used):
    ot=oldv[oldf[:,:3]];nt=v[f[:,:3]]
    op=shapely.polygons(ot[:,:,[0,2]]);np_=shapely.polygons(nt[:,:,[0,2]])
    oldids=np.flatnonzero(active)
    changed=np.any(used[f[:,:3]]!=oldf[oldids,:3],axis=1)
    oldchanged=np.ones(len(oldf),bool);oldchanged[oldids[~changed]]=False
    oi=np.flatnonzero(oldchanged);tree=STRtree(np_)
    ii,jj=tree.query(op[oi],predicate="intersects");ii=oi[ii]
    inter=shapely.intersection(op[ii],np_[jj]);good=shapely.area(inter)>0
    ii,jj,inter=ii[good],jj[good],inter[good]
    xy,idx=shapely.get_coordinates(inter,return_index=True)
    # Both height fields are affine inside each overlap cell. The maximum
    # absolute difference occurs on a vertex, not merely sampled centroids.
    err=np.abs(height(ot[ii[idx]],xy)-height(nt[jj[idx]],xy))
    maximum=float(err.max()) if len(err) else 0.
    if maximum>MAX_HEIGHT_ERROR:raise ValueError("continuous height deviation exceeds 1 mm")
    return {"changed_surviving_faces":int(changed.sum()),"overlay_pairs":len(ii),
            "overlay_vertices":len(err),"continuous_height_error_max_m":maximum}

def probe_check(v,f,probes):
    t=v[f[:,:3]];polys=shapely.polygons(t[:,:,[0,2]])
    pi,ti=STRtree(polys).query(shapely.points(probes[:,[0,2]]),predicate="covered_by")
    err=np.full(len(probes),np.inf)
    np.minimum.at(err,pi,np.abs(height(t[ti],probes[pi][:,[0,2]])-probes[pi,1]))
    if not np.isfinite(err).all() or err.max()>.005:
        worst = int(np.argmax(err))
        raise ValueError(f"simulated codec probe coverage/height: {np.sum(err > .005)} failures; "
                         f"worst {err[worst]:.6g} m at probe {worst} {probes[worst].tolist()}")
    return {"samples":len(probes),"misses":0,"max_height_error_m":float(err.max())}

def condition(raw, *, revised=False):
    source_sha=sha256(raw)
    if not revised and source_sha!=SOURCE:raise ValueError("unexpected source ground payload")
    q=decode(raw)
    if q.version!=2 or len(q.vertices)!=23803 or len(q.triangles)!=47090:raise ValueError("source counts")
    v=np.asarray([r[:3] for r in q.vertices],dtype=np.float64)
    f=np.asarray(q.triangles,dtype=np.uint32).copy();old=f.copy()
    qv=quantized(v)
    active=np.ones(len(f),bool);adj=[set() for _ in v];clusters={i:[i] for i in range(len(v))}
    for i,t in enumerate(f[:,:3]):
        for x in t:adj[x].add(i)
    def boundary(i):return (v[i,0] in (0.,SIDE),v[i,2] in (0.,SIDE))
    initial_bad=int((~quality(v,qv,f[:,:3])).sum())
    changes=[]
    for iteration in range(2500):
        inds=np.flatnonzero(active);bad=inds[~quality(v,qv,f[inds,:3])]
        if not len(bad):break
        edges=sorted({tuple(sorted((int(a),int(b)))) for i in bad for a,b in zip(f[i,:3],np.roll(f[i,:3],1))},
                     key=lambda p:(np.linalg.norm(v[p[0]]-v[p[1]]),p))
        found=False
        for a,b in edges:
            if np.linalg.norm(v[a]-v[b])>MAX_COLLAPSE:break
            for keep,drop in ((a,b),(b,a)):
                if any(x and not y for x,y in zip(boundary(drop),boundary(keep))):continue
                axes=[i for i in (0,2) if v[drop,i] in (0.,SIDE)]
                if axes and not np.all(v[drop,axes]==v[keep,axes]):continue
                if np.linalg.norm(v[clusters[drop]]-v[keep],axis=1).max()>MAX_COLLAPSE:continue
                common=adj[keep]&adj[drop]
                if len(common) not in (1,2):continue
                n1={int(x) for i in adj[keep] for x in f[i,:3]}-{keep,drop}
                n2={int(x) for i in adj[drop] for x in f[i,:3]}-{keep,drop}
                opp={int(x) for i in common for x in f[i,:3]}-{keep,drop}
                if n1&n2!=opp:continue
                if len(common)==1 and not (any(boundary(keep)) and any(boundary(drop))):continue
                rem=sorted(adj[drop]-common);temp=f[rem,:3].copy();temp[temp==drop]=keep
                if np.any(crosses(v[temp])[:,1]<=0):continue
                for i in common:
                    active[i]=False
                    for x in f[i,:3]:adj[x].remove(i)
                for i in rem:
                    f[i,:3][f[i,:3]==drop]=keep;adj[drop].remove(i);adj[keep].add(i)
                clusters[keep]+=clusters.pop(drop);changes.append((keep,drop));found=True;break
            if found:break
        if not found:raise ValueError("no admissible local edge collapse")
    if not np.all(quality(v,qv,f[active,:3])):raise ValueError("conditioning incomplete")
    fi=f[active];used,inv=np.unique(fi[:,:3],return_inverse=True)
    nv=v[used];nf=fi.copy();nf[:,:3]=inv.reshape(-1,3)
    if not np.array_equal(nv.min(0),v.min(0)) or not np.array_equal(nv.max(0),v.max(0)):
        raise ValueError("codec bounding box changed")
    _,report=coverage(nv,nf)
    qnv=quantized(nv)
    coverage(qnv,nf)
    if not np.all(quality(nv,qnv,nf[:,:3])):raise ValueError("final codec margin")
    report.update(compare_heights(v,old,nv,nf,active,used))
    original_probes=v[old[:,:3]].mean(1).astype("<f4").astype(float)
    native_probes=nv[nf[:,:3]].mean(1).astype("<f4").astype(float)
    probes=np.concatenate([original_probes,native_probes])
    report["simulated_codec_probes"]=probe_check(qnv,nf,probes)
    repaired=encode(Mesh(q.origin,tuple(q.vertices[int(i)] for i in used),
                       tuple(tuple(int(x) for x in t) for t in nf),1))
    if not revised and sha256(repaired)!=NATIVE:raise ValueError("conditioned payload identity changed")
    nq=decode(repaired)
    if not revised and (len(nq.vertices)!=23651 or len(nq.triangles)!=46786):raise ValueError("conditioned counts")
    report.update({"source_sha256":source_sha,"native_sha256":sha256(repaired),
                   "original_vertices":len(v),"original_triangles":len(old),
                   "native_vertices":len(nv),"native_triangles":len(nf),
                   "initial_conservative_bad_faces":initial_bad,"collapsed_edges":len(changes),
                   "collapse_pairs":changes,"max_vertex_collapse_m":float(max(np.linalg.norm(v[cl]-v[i],axis=1).max() for i,cl in clusters.items())),
                   "native_triangle_to_original_triangle":np.flatnonzero(active).tolist(),
                   "native_codec_simulated":True,"native_verified":False,"production_admitted":False})
    return repaired,probes.astype("<f4").tobytes(),report

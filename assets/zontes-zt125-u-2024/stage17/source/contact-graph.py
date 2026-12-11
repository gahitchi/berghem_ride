"""Physical contact graph of a ZT125-U .blend (Blender headless). Geometry only: Blender parenting is ignored.

For every pair of render-visible mesh objects whose world AABBs come within NEAR metres, records
  overlap  - number of intersecting triangle pairs (BVHTree.overlap)
  dist     - minimum (vertex or face-centre)-to-surface distance (both directions, vertices inside the other's expanded AABB)
plus per-object world AABB, vertex count, parent chain and material names.
usage: blender -b FILE.blend --python contact-graph.py -- OUT.json [NEAR_m=0.004]"""
import bpy, sys, json, time
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index('--') + 1:]; out = argv[0]; NEAR = float(argv[1]) if len(argv) > 1 else 0.004
t0 = time.time(); dg = bpy.context.evaluated_depsgraph_get()
objs = [o for o in bpy.context.scene.objects if o.type == 'MESH' and not o.hide_render]
D = {}
for o in objs:
    e = o.evaluated_get(dg); me = e.to_mesh(); M = o.matrix_world
    n = len(me.vertices)
    if n == 0: e.to_mesh_clear(); continue
    co = np.empty(n * 3, 'f'); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    Mn = np.array(M); W = co @ Mn[:3, :3].T + Mn[:3, 3]
    fc = np.empty(len(me.polygons) * 3, 'f'); me.polygons.foreach_get('center', fc)   # face centres refine the distance on coarse meshes
    S = np.vstack([W, fc.reshape(-1, 3) @ Mn[:3, :3].T + Mn[:3, 3]])
    polys = [tuple(p.vertices) for p in me.polygons]
    bvh = BVHTree.FromPolygons([Vector(v) for v in W], polys, epsilon=0.0) if polys else None
    chain = []; p = o.parent
    while p: chain.append(p.name); p = p.parent
    D[o.name] = dict(W=W, S=S, bvh=bvh, lo=W.min(0), hi=W.max(0), chain=chain, mats=[s.material.name for s in o.material_slots if s.material])
    e.to_mesh_clear()
names = sorted(D); lo = np.array([D[n]['lo'] for n in names]); hi = np.array([D[n]['hi'] for n in names])
print('objects', len(names), 'prep', round(time.time() - t0, 1), 's', flush=True)
pairs = []
for i, a in enumerate(names):
    cand = np.nonzero(np.all(lo[i + 1:] <= hi[i] + NEAR, 1) & np.all(hi[i + 1:] >= lo[i] - NEAR, 1))[0] + i + 1
    A = D[a]
    for j in cand:
        b = names[j]; B = D[b]
        if A['bvh'] is None or B['bvh'] is None: continue
        ov = len(A['bvh'].overlap(B['bvh']))
        dmin = 0.0 if ov else NEAR
        if not ov:
            for X, Y in ((A, B), (B, A)):
                P = X['S']; sel = np.all((P >= Y['lo'] - NEAR) & (P <= Y['hi'] + NEAR), 1); P = P[sel]
                if len(P) > 4000: P = P[np.random.default_rng(0).choice(len(P), 4000, replace=False)]
                for v in P:
                    r = Y['bvh'].find_nearest(Vector(v), dmin)
                    if r[0] is not None and r[3] < dmin: dmin = r[3]
        if ov or dmin < NEAR: pairs.append([a, b, ov, round(float(dmin), 6)])
print('pairs', len(pairs), 'time', round(time.time() - t0, 1), 's', flush=True)
json.dump(dict(near=NEAR, objects={n: dict(lo=D[n]['lo'].round(5).tolist(), hi=D[n]['hi'].round(5).tolist(), nv=len(D[n]['W']),
                                            chain=D[n]['chain'], mats=D[n]['mats']) for n in names},
               pairs=pairs), open(out, 'w'))

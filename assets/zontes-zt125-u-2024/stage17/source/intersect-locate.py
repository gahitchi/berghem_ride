"""Where do two objects intersect? (Blender headless) Prints bbox + centroid of the overlapping triangles of A, for pairs.
blender -b FILE --python intersect-locate.py -- PAIRS.json OUT.json ; PAIRS: [[A, B], ...] exact names"""
import bpy, sys, json
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
argv = sys.argv[sys.argv.index('--') + 1:]; pairs = json.load(open(argv[0])); dg = bpy.context.evaluated_depsgraph_get()
def geo(n):
    o = bpy.data.objects[n]; me = o.evaluated_get(dg).to_mesh(); M = np.array(o.matrix_world)
    co = np.array([v.co for v in me.vertices]); W = co @ M[:3, :3].T + M[:3, 3]; P = [tuple(p.vertices) for p in me.polygons]
    o.evaluated_get(dg).to_mesh_clear(); return W, P, BVHTree.FromPolygons([Vector(v) for v in W], P, epsilon=0.0)
res = []
for a, b in pairs:
    Wa, Pa, Ba = geo(a); Wb, Pb, Bb = geo(b); ov = Ba.overlap(Bb)
    if not ov: res.append(dict(a=a, b=b, n=0)); continue
    C = np.array([Wa[list(Pa[i])].mean(0) for i, j in ov])
    r = dict(a=a, b=b, n=len(ov), lo=C.min(0).round(4).tolist(), hi=C.max(0).round(4).tolist(), centroid=C.mean(0).round(4).tolist())
    res.append(r); print('LOC', json.dumps(r))
json.dump(res, open(argv[1], 'w'), indent=1)

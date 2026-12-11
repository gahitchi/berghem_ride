"""Surface gap between object groups (Blender headless): samples vertices + face centres of A, BVH nearest on B.
blender -b FILE --python gap-query.py -- QUERIES.json OUT.json ; QUERIES: [["label", [A prefixes], [B prefixes]], ...]"""
import bpy, sys, json
from mathutils import Vector
from mathutils.bvhtree import BVHTree
argv = sys.argv[sys.argv.index('--') + 1:]; Q = json.load(open(argv[0])); dg = bpy.context.evaluated_depsgraph_get()
def geo(prefixes):
    V, P, S = [], [], []
    for o in bpy.context.scene.objects:
        if o.type != 'MESH' or not o.name.startswith(tuple(prefixes)): continue
        me = o.evaluated_get(dg).to_mesh(); M = o.matrix_world; off = len(V)
        V += [M @ v.co for v in me.vertices]; P += [tuple(off + i for i in p.vertices) for p in me.polygons]
        S += [M @ p.center for p in me.polygons]; o.evaluated_get(dg).to_mesh_clear()
    return V, P, S
res = []
for label, A, B in Q:
    VA, PA, SA = geo(A); VB, PB, _ = geo(B); bvh = BVHTree.FromPolygons(VB, PB); best = None
    for p in VA + SA:
        h = bvh.find_nearest(p)
        if h[0] is not None and (best is None or h[3] < best[0]): best = (h[3], p, h[0])
    res.append(dict(label=label, gap_mm=round(best[0] * 1000, 2), a=[round(c, 4) for c in best[1]], b=[round(c, 4) for c in best[2]]))
    print(res[-1])
json.dump(res, open(argv[1], 'w'), indent=1)

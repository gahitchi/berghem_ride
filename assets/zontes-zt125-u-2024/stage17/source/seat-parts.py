"""Seat small floating parts (fasteners, inset trims, lamp internals) onto the surface they belong to.

blender -b IN.blend --python seat-parts.py -- VALIDATION.json RULES.json OUT.blend LOG.json
RULES: {"rules": [{"regex": "...", "max_mm": 10}], "never": ["regex", ...]}
Only objects reported floating in VALIDATION.json are moved. Parts sharing a base name (X head / X washer) move
as one rigid group by the smallest gap vector found between any of their vertices and the anchored surfaces
(BVH of every non-floating mesh). Moves larger than the rule's max_mm are refused and logged as unresolved.
No geometry is joined or deformed; every move is logged with its vector."""
import bpy, sys, json, re
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index('--') + 1:]
R = json.load(open(argv[0])); RU = json.load(open(argv[1])); out, logf = argv[2], argv[3]
floating = {f['object'] for f in R['floating'] if f['severity'] != 'exempt'}
dg = bpy.context.evaluated_depsgraph_get(); obs = bpy.data.objects
verts, polys = [], []
for o in bpy.context.scene.objects:
    if o.type != 'MESH' or o.hide_render or o.name in floating: continue
    me = o.evaluated_get(dg).to_mesh(); M = o.matrix_world; off = len(verts)
    verts += [M @ v.co for v in me.vertices]; polys += [tuple(off + i for i in p.vertices) for p in me.polygons]
    o.evaluated_get(dg).to_mesh_clear()
bvh = BVHTree.FromPolygons(verts, polys)
def rule(n):
    if any(re.search(p, n) for p in RU.get('never', [])): return None
    for r in RU['rules']:
        if re.search(r['regex'], n): return r
    return None
groups = {}
for n in floating:
    r = rule(n)
    if r is None or n not in obs: continue
    key = re.sub(r' (head|washer|nut)(?=(\.\d+)?$)', '', n); groups.setdefault(key, []).append(n)
log = {'moved': [], 'refused': []}
for key, members in sorted(groups.items()):
    best = None
    for n in members:
        o = obs[n]; M = o.matrix_world
        for v in o.data.vertices:
            w = M @ v.co; hit = bvh.find_nearest(w)
            if hit[0] is not None and (best is None or hit[3] < best[0]): best = (hit[3], hit[0] - w)
    mx = min(rule(n)['max_mm'] for n in members) / 1000
    if best is None or best[0] > mx:
        log['refused'].append(dict(group=key, members=members, gap_mm=None if best is None else round(best[0] * 1000, 2), max_mm=mx * 1000)); continue
    d, vec = best; mv = vec * ((d + 0.0002) / d) if d > 0 else vec
    for n in members:
        o = obs[n]; o.matrix_world.translation += mv
    log['moved'].append(dict(group=key, members=members, gap_mm=round(d * 1000, 2), vector_mm=[round(c * 1000, 2) for c in mv]))
bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
json.dump(log, open(logf, 'w'), indent=1)
print('SEAT', json.dumps({'moved': len(log['moved']), 'refused': len(log['refused'])}))

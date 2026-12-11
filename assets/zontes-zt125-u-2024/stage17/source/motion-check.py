"""Kinematic sweep checks (Blender headless): steering lock, fork travel, swingarm travel, shock stroke, chain line.

blender -b FILE.blend --python motion-check.py -- SPEC.json OUT.json
SPEC tests: {"name", "move_roots": [...], "kind": "rotate"|"translate", "frame": object whose matrix gives pivot + axis,
             "axis": "x"|"y"|"z", "values": [...] (deg or m), "exclude": [regex on either object],
             "ignore_pairs": [[regexA, regexB], ...]}
For every pose the moving subtree's triangles are tested against every other render-visible mesh (BVH overlap).
Collisions already present at the rest pose are subtracted (they are reported by assembly-validate as intersections),
so a pose fails only on NEW contact created by the motion. Flexible members (cables, hoses, chain) are excluded by regex
and reported as such. Extra measures: shock eye-to-eye length over the swingarm sweep, chain line offsets."""
import bpy, sys, json, re, math
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index('--') + 1:]; SPEC = json.load(open(argv[0])); out = argv[1]
dg = bpy.context.evaluated_depsgraph_get()
objs = [o for o in bpy.context.scene.objects if o.type == 'MESH' and not o.hide_render]
G = {}
for o in objs:
    me = o.evaluated_get(dg).to_mesh(); n = len(me.vertices)
    if n and len(me.polygons):
        co = np.empty(n * 3, 'f'); me.vertices.foreach_get('co', co); M = np.array(o.matrix_world)
        G[o.name] = (co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3], [tuple(p.vertices) for p in me.polygons])
    o.evaluated_get(dg).to_mesh_clear()
def chain(o):
    c = []
    while o: c.append(o.name); o = o.parent
    return c
CH = {n: chain(bpy.data.objects[n]) for n in G}
BV = {n: BVHTree.FromPolygons([Vector(v) for v in W], P, epsilon=0.0) for n, (W, P) in G.items()}
LOHI = {n: (W.min(0), W.max(0)) for n, (W, P) in G.items()}

def run(T):
    fr = bpy.data.objects[T['frame']].matrix_world; piv = np.array(fr.translation)
    ax = np.array(fr.col['xyz'.index(T['axis'])][:3]); ax /= np.linalg.norm(ax)
    ex = [re.compile(r) for r in T.get('exclude', [])]
    ign = [(re.compile(a), re.compile(b)) for a, b in T.get('ignore_pairs', [])]
    mov = [n for n in G if any(r in CH[n] for r in T['move_roots']) and not any(e.search(n) for e in ex)]
    sta = [n for n in G if n not in mov and not any(r in CH[n] for r in T['move_roots']) and not any(e.search(n) for e in ex)]
    def ignored(a, b): return any((x.search(a) and y.search(b)) or (x.search(b) and y.search(a)) for x, y in ign)
    def pose(v):
        if T['kind'] == 'rotate':
            R = np.array(Matrix.Rotation(math.radians(v), 3, Vector(ax)))
            return lambda W: (W - piv) @ R.T + piv
        return lambda W: W + ax * v
    def hits(v):
        f = pose(v); H = {}
        for m in mov:
            W = f(G[m][0]); lo, hi = W.min(0) - 1e-4, W.max(0) + 1e-4
            bm = None
            for s in sta:
                slo, shi = LOHI[s]
                if np.any(slo > hi) or np.any(shi < lo) or ignored(m, s): continue
                if bm is None: bm = BVHTree.FromPolygons([Vector(p) for p in W], G[m][1], epsilon=0.0)
                k = len(bm.overlap(BV[s]))
                if k: H[(m, s)] = k
        return H
    base = hits(0.0); res = []
    for v in T['values']:
        H = hits(v); new = {k: c for k, c in H.items() if c > base.get(k, 0) + T.get('noise_tris', 2)}
        res.append(dict(value=v, new_collisions=len(new), worst=sorted(([a, b, c] for (a, b), c in new.items()), key=lambda r: -r[2])[:6]))
        print(T['name'], v, len(new), res[-1]['worst'][:2], flush=True)
        if new and T.get('locate'):                    # where the first new contacts are (centroid of overlapping tris)
            f = pose(v); locs = []
            for (a_, b_), c in sorted(new.items(), key=lambda kv: -kv[1])[:4]:
                W = f(G[a_][0]); bm = BVHTree.FromPolygons([Vector(p) for p in W], G[a_][1], epsilon=0.0)
                ids = [i for i, j in bm.overlap(BV[b_])]; cen = np.mean([W[list(G[a_][1][i])].mean(0) for i in ids], 0)
                locs.append([a_, b_, [round(float(q), 4) for q in cen]])
            res[-1]['locations'] = locs
    free = {}
    for sgn in (1, -1):
        ok = 0.0
        for r in sorted([r for r in res if r['value'] * sgn > 0], key=lambda r: abs(r['value'])):
            if r['new_collisions']: break
            ok = r['value']
        free['+' if sgn > 0 else '-'] = ok
    return dict(name=T['name'], moving=len(mov), static=len(sta), rest_collisions=len(base), free_range=free, poses=res,
                excluded_regex=T.get('exclude', []), requirement=T.get('requirement'))

R = dict(tests=[run(T) for T in SPEC['tests']])
# shock stroke over the swingarm sweep
S = SPEC.get('shock')
if S:
    sw = bpy.data.objects[S['swingarm_frame']].matrix_world; piv = np.array(sw.translation); ax = np.array(sw.col['xyz'.index(S.get('axis', 'x'))][:3])
    top = np.array(S['top_eye']); bot = np.array(S['bottom_eye']); L0 = np.linalg.norm(top - bot); rows = []
    for a in S['angles']:
        Rm = np.array(Matrix.Rotation(math.radians(a), 3, Vector(ax))); b = (bot - piv) @ Rm.T + piv
        axle = (np.array(S['axle']) - piv) @ Rm.T + piv
        rows.append(dict(deg=a, axle_dz_mm=round((axle[2] - S['axle'][2]) * 1000, 1), eye_to_eye_mm=round(np.linalg.norm(top - b) * 1000, 1),
                         stroke_mm=round((L0 - np.linalg.norm(top - b)) * 1000, 1)))
    R['shock'] = dict(rest_eye_to_eye_mm=round(L0 * 1000, 1), sweep=rows)
# chain line: mid-plane x of named sprocket objects and chain
C = SPEC.get('chain_line')
if C:
    mid = {n: float((LOHI[n][0][0] + LOHI[n][1][0]) / 2) for n in C['objects'] if n in LOHI}
    xs = list(mid.values()); R['chain_line'] = dict(mid_x_m=mid, spread_mm=round((max(xs) - min(xs)) * 1000, 2), tol_mm=C['tol_mm'],
                                                    ok=(max(xs) - min(xs)) * 1000 <= C['tol_mm'])
json.dump(R, open(out, 'w'), indent=1)
print('MOTION', json.dumps({t['name']: t['free_range'] for t in R['tests']}), json.dumps(R.get('chain_line', {}).get('spread_mm')))

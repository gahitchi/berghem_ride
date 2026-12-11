"""Cut motion-clearance envelopes out of hidden geometry (Blender headless, exact boolean).

blender -b IN.blend --python clearance-cut.py -- SPEC.json OUT.blend LOG.json
SPEC: {"cuts": [{"label", "targets": [exact names], "evidence", "cutters": [CUTTER...]}]}
CUTTER  sweep:  {"type": "sweep", "frame": steering object, "axis": "z", "point": [x,y,z] (a point on the swept member's axis),
                 "r": member radius + clearance, "lock_deg": a, "h": [h0, h1] along the frame axis}
                 -> annular sector swept by a cylinder parallel to the frame axis rotating +-lock about it
        disc:   {"type": "disc", "frame", "axis", "radius", "h": [h0, h1]}       (full turn, e.g. a clamp)
        cyl:    {"type": "cyl", "p0": [..], "dir": [..], "len", "r"}             (e.g. fork outer tube travel)
Closed (manifold) targets get an exact boolean; open shells (most Stage 16 panels) get face removal: every face with a
vertex inside the analytic envelope is deleted (a boolean on an open shell is undefined and was seen to corrupt panels).
Only for geometry whose position is not photo evidence (inner returns, hidden flanges): the log records the removed
volume (vertex/face counts before/after) per target; an empty or failed result is refused and reported."""
import bpy, bmesh, sys, json, math
from mathutils import Vector, Matrix
argv = sys.argv[sys.argv.index('--') + 1:]; S = json.load(open(argv[0])); out, logf = argv[1], argv[2]
obs = bpy.data.objects; log = []

def frame(name, ax):
    M = obs[name].matrix_world; a = Vector(M.col['xyz'.index(ax)][:3]).normalized(); return M.translation.copy(), a

def solid_from_rings(rings):
    """rings: list of equal-length point loops along a path; closed ends. Returns bmesh."""
    bm = bmesh.new(); V = [[bm.verts.new(p) for p in r] for r in rings]; n = len(rings[0])
    for a, b in zip(V[:-1], V[1:]):
        for i in range(n): bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    bm.faces.new(V[0][::-1]); bm.faces.new(V[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); return bm

def cutter(C):
    if C['type'] in ('sweep', 'disc'):
        O, a = frame(C['frame'], C.get('axis', 'z')); h0, h1 = C['h']
        if C['type'] == 'disc':
            e1 = Vector((1, 0, 0)); e1 = (e1 - a * e1.dot(a)).normalized(); e2 = a.cross(e1); R = C['radius']
            outline = [R * (math.cos(t) * e1 + math.sin(t) * e2) for t in [2 * math.pi * i / 48 for i in range(48)]]
        else:
            P = Vector(C['point']); d = P - O; dp = d - a * d.dot(a); rho = dp.length; e1 = dp.normalized(); e2 = a.cross(e1)
            r = C['r']; dphi = math.radians(C['lock_deg']) + r / rho
            ang = [-dphi + 2 * dphi * i / 40 for i in range(41)]
            outer = [(rho + r) * (math.cos(t) * e1 + math.sin(t) * e2) for t in ang]
            inner = [max(rho - r, 0.001) * (math.cos(t) * e1 + math.sin(t) * e2) for t in ang[::-1]]
            outline = outer + inner
        rings = [[O + a * h + p for p in outline] for h in (h0, h1)]
        return solid_from_rings(rings)
    if C['type'] == 'cyl':
        p0 = Vector(C['p0']); d = Vector(C['dir']).normalized(); e1 = d.orthogonal().normalized(); e2 = d.cross(e1)
        ring = [C['r'] * (math.cos(t) * e1 + math.sin(t) * e2) for t in [2 * math.pi * i / 32 for i in range(32)]]
        return solid_from_rings([[p0 + p for p in ring], [p0 + d * C['len'] + p for p in ring]])
    raise ValueError(C['type'])

def inside(C, w):
    """analytic point-in-envelope test (world point w)"""
    if C['type'] in ('sweep', 'disc'):
        O, a = frame(C['frame'], C.get('axis', 'z')); d = w - O; h = d.dot(a)
        if not (C['h'][0] <= h <= C['h'][1]): return False
        dp = d - a * h
        if C['type'] == 'disc': return dp.length <= C['radius']
        P = Vector(C['point']); q = P - O; qp = q - a * q.dot(a); rho = qp.length; e1 = qp.normalized(); e2 = a.cross(e1)
        phi = math.atan2(dp.dot(e2), dp.dot(e1)); L = math.radians(C['lock_deg']); phic = max(-L, min(L, phi))
        arc = rho * (math.cos(phic) * e1 + math.sin(phic) * e2); return (dp - arc).length <= C['r']
    p0 = Vector(C['p0']); dd = Vector(C['dir']).normalized(); t = (w - p0).dot(dd)
    return 0 <= t <= C['len'] and ((w - p0) - dd * t).length <= C['r']

def manifold(o):
    bm = bmesh.new(); bm.from_mesh(o.data); ok = all(e.is_manifold for e in bm.edges); bm.free(); return ok

for K in S['cuts']:
    for t in [t for t in K['targets'] if t not in obs]:
        log.append(dict(cut=K['label'], target=t, applied=False, note='target not in file (deleted upstream)')); print('CUT', json.dumps(log[-1]))
    K['targets'] = [t for t in K['targets'] if t in obs]
    if True:
        for t in K['targets']:
            o = obs[t]
            if manifold(o): continue
            bm = bmesh.new(); bm.from_mesh(o.data); M = o.matrix_world; before = (len(bm.verts), len(bm.faces))
            kill = [f for f in bm.faces if any(inside(C, M @ v.co) for C in K['cutters'] for v in f.verts)]
            bmesh.ops.delete(bm, geom=kill, context='FACES'); after = (len(bm.verts), len(bm.faces))
            ok = after[1] > 0.3 * before[1]
            if ok: bm.to_mesh(o.data); o.data.update()
            bm.free()
            log.append(dict(cut=K['label'], target=t, method='face removal (open shell)', before=before, after=after, applied=ok, evidence=K.get('evidence')))
            print('CUT', json.dumps(log[-1]))
        K['targets'] = [t for t in K['targets'] if manifold(obs[t])]
        if not K['targets']: continue
    bms = [cutter(C) for C in K['cutters']]
    cob = []
    for i, bm in enumerate(bms):
        me = bpy.data.meshes.new(f"_cut_{i}"); bm.to_mesh(me); bm.free()
        o = obs.new(me.name, me); bpy.context.scene.collection.objects.link(o); o.hide_render = True; cob.append(o)
    for t in K['targets']:
        o = obs[t]; before = (len(o.data.vertices), len(o.data.polygons)); data_before = o.data.copy()
        for c in cob:
            md = o.modifiers.new('clear', 'BOOLEAN'); md.operation = 'DIFFERENCE'; md.solver = 'EXACT'; md.object = c
            bpy.context.view_layer.objects.active = o
            for s_ in bpy.context.selected_objects: s_.select_set(False)
            o.select_set(True); bpy.ops.object.modifier_apply(modifier=md.name)
        after = (len(o.data.vertices), len(o.data.polygons))
        ok = after[1] > 0.3 * before[1]
        if not ok: o.data = data_before                         # refuse destructive / failed results
        log.append(dict(cut=K['label'], target=t, method='exact boolean', before=before, after=after, applied=ok, evidence=K.get('evidence')))
        print('CUT', json.dumps(log[-1]))
    for c in cob: obs.remove(c, do_unlink=True)
bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
json.dump(log, open(logf, 'w'), indent=1)

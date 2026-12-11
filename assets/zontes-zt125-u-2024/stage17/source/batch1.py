"""Stage 17 batch 1: steering-assembly placement, seat crowns, number-plate carrier attitude.

blender -b IN.blend --python batch1.py -- PARAMS.json OUT.blend
All edits are rigid object transforms (articulation, pivots and UVs preserved) or smooth vertex lifts on
single meshes. Parameters and their evidence live in fit/batch1-params.json."""
import bpy, sys, json, math
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index('--') + 1:]
P = json.load(open(argv[0])); out = argv[1]
obs = bpy.data.objects


def subtree(root):
    res = [root]
    for c in root.children: res += subtree(c)
    return res


def set_world(targets):
    """targets: {obj: world matrix}. Apply parent-first so children compensate correctly."""
    def depth(o):
        d = 0
        while o.parent: o = o.parent; d += 1
        return d
    for o in sorted(targets, key=depth):
        o.matrix_world = targets[o]
        bpy.context.view_layer.update()


def rot_x_about(angle_deg, pivot, axis='X'):
    p = Vector(pivot)
    return Matrix.Translation(p) @ Matrix.Rotation(math.radians(angle_deg), 4, axis) @ Matrix.Translation(-p)


log = {}

# A. Steering assembly: fork/clamps/stem/bars/cockpit move; wheel-side parts and headlight keep world pose.
s = P['steering']
T = Matrix.Translation(Vector((0, s['dy'], s.get('dz', 0)))) @ rot_x_about(s['rake_delta_deg'] * -1, s['pivot'])
keep = set()
for name in s['keep_roots']:
    if name in obs: keep |= set(subtree(obs[name]))
for o in subtree(obs['BR_STEERING']):
    if any(o.name.startswith(p) for p in s['keep_prefixes']): keep |= set(subtree(o))
before = {o: o.matrix_world.copy() for o in subtree(obs['BR_STEERING'])}
targets = {o: (m if o in keep else T @ m) for o, m in before.items()}
set_world(targets)
log['steering'] = dict(moved=sum(o not in keep for o in before), kept=len(keep))


# B. Smooth vertical lifts of seat crowns: dz(y) * smoothstep((z - z0)/(z1 - z0)) in world space.
def lift(obj_name, ys, dzs, z0, z1):
    o = obs[obj_name]; mw = o.matrix_world; inv = mw.inverted(); n = 0
    for v in o.data.vertices:
        w = mw @ v.co
        t = min(1, max(0, (w.z - z0) / (z1 - z0))); t = t * t * (3 - 2 * t)
        if t <= 0: continue
        # piecewise-linear dz(y)
        y = w.y
        if y <= ys[0]: dz = dzs[0]
        elif y >= ys[-1]: dz = dzs[-1]
        else:
            for k in range(len(ys) - 1):
                if ys[k] <= y <= ys[k + 1]:
                    a = (y - ys[k]) / (ys[k + 1] - ys[k]); dz = dzs[k] * (1 - a) + dzs[k + 1] * a; break
        v.co = inv @ (w + Vector((0, 0, dz * t))); n += 1
    o.data.update(); return n


for L in P.get('lifts', []):
    log['lift:' + L['object']] = lift(L['object'], L['y'], L['dz'], L['z0'], L['z1'])

# B2. Lateral shape fields: x += sign(x) * dx(z) * w, w = smoothstep over the outermost `band` metres of the group
def interp(xs, ys, v):
    if v <= xs[0]: return ys[0]
    if v >= xs[-1]: return ys[-1]
    for k in range(len(xs) - 1):
        if xs[k] <= v <= xs[k + 1]:
            a = (v - xs[k]) / (xs[k + 1] - xs[k]); return ys[k] * (1 - a) + ys[k + 1] * a


for L in P.get('lateral', []):
    objs = [o for o in obs if o.type == 'MESH' and any(o.name.startswith(n) for n in L['objects'])]
    pts = [(o, v, o.matrix_world @ v.co) for o in objs for v in o.data.vertices]
    zb = {}
    for o, v, w in pts:                                   # outermost |x| per 1 cm height bin
        k = int(w.z * 100); zb[k] = max(zb.get(k, 0), abs(w.x))
    band = L.get('band', 0.06); n = 0
    for o, v, w in pts:
        k = int(w.z * 100); xm = max(zb.get(k + d, 0) for d in (-1, 0, 1))
        t = (abs(w.x) - (xm - band)) / band; t = min(1, max(0, t)); t = t * t * (3 - 2 * t)
        if t <= 0 or abs(w.x) < 0.02: continue
        dx = interp(L['z'], L['dx'], w.z) * t
        if dx == 0: continue
        nw = w + Vector(((1 if w.x > 0 else -1) * dx, 0, 0)); v.co = o.matrix_world.inverted() @ nw; n += 1
    for o in objs: o.data.update()
    log['lateral:' + L['label']] = n

# C. Rigid rotations of groups (e.g. number-plate carrier), applied in order.
for G in P.get('rotations', []):
    members = set()
    for n in G['objects']:
        for o in obs:
            if o.name.startswith(n): members |= set(subtree(o))
    for o in [o for o in members]:
        for ex in G.get('exclude', []):
            if o.name.startswith(ex): members.discard(o)
    if 'pivot_object' in G:
        piv = obs[G['pivot_object']].matrix_world.translation
        pivot = [piv.x, piv.y, piv.z]
    else: pivot = G.get('pivot', [0, 0, 0])
    R = rot_x_about(G.get('angle_deg', 0), pivot, G.get('axis', 'X'))
    if 'translate' in G: R = Matrix.Translation(Vector(G['translate'])) @ R
    set_world({o: R @ o.matrix_world.copy() for o in members})
    log['rot:' + G['label']] = len(members)

bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
print('BATCH1', json.dumps(log))

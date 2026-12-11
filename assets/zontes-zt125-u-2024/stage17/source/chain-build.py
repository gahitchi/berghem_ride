"""Parametric roller chain around two sprockets (Blender headless). Replaces the chain meshes.
blender -b IN.blend --python chain-build.py -- SPEC.json OUT.blend
SPEC: {"front": [y, z], "rear": [y, z], "front_pd": m, "rear_pd": m, "x": plane, "pitch": .0127, "roller_d", "inner_w",
       "plate_t", "plate_h", "pin_d", "parent", "material_from": {"barrels": obj, "plates": obj, "pins": obj}, "delete": [...]}
Taut straight runs (real lower run sags; see deferred register). Link count is the nearest even integer; the pitch is
stretched by < 0.5 % to close the loop exactly (the real bike closes it with the axle adjusters)."""
import bpy, bmesh, sys, json, math
import numpy as np
from mathutils import Matrix, Vector
argv = sys.argv[sys.argv.index('--') + 1:]; S = json.load(open(argv[0])); out = argv[1]
F = np.array(S['front'], float); R = np.array(S['rear'], float); rf, rr = S['front_pd'] / 2, S['rear_pd'] / 2
d = R - F; L = np.linalg.norm(d); u = d / L; n = np.array([-u[1], u[0]]); a = math.asin((rr - rf) / L)
def normal(s): return math.cos(a) * s * n - math.sin(a) * u            # outward normal of the tangent line on side s
# path: upper tangent (front->rear), rear arc, lower tangent (rear->front), front arc
nu, nl = normal(1), normal(-1)
if nu[1] < nl[1]: nu, nl = nl, nu
segs = [('line', F + rf * nu, R + rr * nu), ('arc', R, rr, math.atan2(nu[1], nu[0]), math.atan2(nl[1], nl[0]), -1),
        ('line', R + rr * nl, F + rf * nl), ('arc', F, rf, math.atan2(nl[1], nl[0]), math.atan2(nu[1], nu[0]), -1)]
def arclen(sg):
    if sg[0] == 'line': return np.linalg.norm(sg[2] - sg[1])
    _, c, r, t0, t1, dirn = sg; dt = (t1 - t0) * dirn % (2 * math.pi); return r * dt
lens = [arclen(s) for s in segs]; Ltot = sum(lens); N = int(round(Ltot / S['pitch'] / 2)) * 2; p = Ltot / N
# decide arc direction: rear arc goes clockwise when seen from +X with +Y rear: test both and keep the one passing the far side
def point(sg, s):
    if sg[0] == 'line': return sg[1] + (sg[2] - sg[1]) * (s / arclen(sg))
    _, c, r, t0, t1, dirn = sg; t = t0 + dirn * s / r; return c + r * np.array([math.cos(t), math.sin(t)])
mid = point(segs[1], lens[1] / 2)
if mid[0] < R[0]:                                       # rear arc must bulge rearward (+Y)
    segs[1] = segs[1][:5] + (1,); segs[3] = segs[3][:5] + (1,); lens = [arclen(s) for s in segs]; Ltot = sum(lens); N = int(round(Ltot / S['pitch'] / 2)) * 2; p = Ltot / N
pins = []
for k in range(N):
    s = k * p
    for sg, l in zip(segs, lens):
        if s <= l + 1e-12: pins.append(point(sg, s)); break
        s -= l
pins = np.array(pins); X = S['x']
def cyl(bm, c, axis, r, h, seg=8):
    ax = Vector(axis).normalized(); M = Matrix.Translation(Vector(c)) @ ax.to_track_quat('Z', 'Y').to_matrix().to_4x4()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=h, matrix=M)
def stadium(bm, p0, p1, xc, t, h, seg=6):
    d = p1 - p0; ang = math.atan2(d[1], d[0]); ring = []
    for c, a0 in ((p1, ang - math.pi / 2), (p0, ang + math.pi / 2)):
        for i in range(seg + 1):
            th = a0 + math.pi * i / seg; ring.append((c[0] + h / 2 * math.cos(th), c[1] + h / 2 * math.sin(th)))
    vs0 = [bm.verts.new((xc - t / 2, y, z)) for y, z in ring]; vs1 = [bm.verts.new((xc + t / 2, y, z)) for y, z in ring]
    bm.faces.new(vs0[::-1]); bm.faces.new(vs1)
    m = len(ring)
    for i in range(m): bm.faces.new((vs0[i], vs0[(i + 1) % m], vs1[(i + 1) % m], vs1[i]))
W = S['inner_w']; t = S['plate_t']; h = S['plate_h']
bars, pls, pns = bmesh.new(), bmesh.new(), bmesh.new()
for k in range(N):
    c = pins[k]; cyl(bars, (X, c[0], c[1]), (1, 0, 0), S['roller_d'] / 2, W)
    off = W / 2 + 2 * t + 0.0015; cyl(pns, (X + off, c[0], c[1]), (1, 0, 0), S['pin_d'] / 2, 0.003, 6); cyl(pns, (X - off, c[0], c[1]), (1, 0, 0), S['pin_d'] / 2, 0.003, 6)
    q = pins[(k + 1) % N]; o = W / 2 + t / 2 if k % 2 == 0 else W / 2 + 1.5 * t
    hh = h if k % 2 == 0 else h * 0.92
    stadium(pls, c, q, X + o, t, hh); stadium(pls, c, q, X - o, t, hh)
obs = bpy.data.objects; par = obs[S['parent']]
mats = {k: [s.material for s in obs[v].material_slots if s.material] for k, v in S['material_from'].items()}
for nme in S.get('delete', []):
    if nme in obs: obs.remove(obs[nme], do_unlink=True)
made = {}
for key, bm, name in (('barrels', bars, 'Roller chain barrels'), ('plates', pls, 'Chain side plates'), ('pins', pns, 'Roller chain pin ends')):
    me = bpy.data.meshes.new(name); bm.normal_update(); bm.to_mesh(me); bm.free()
    for mt in mats[key][:1]: me.materials.append(mt)
    for pg in me.polygons: pg.use_smooth = True
    ob = obs.new(name, me); par.users_collection[0].objects.link(ob); ob.parent = par; ob.matrix_parent_inverse = par.matrix_world.inverted()
    made[name] = len(me.vertices)
bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
print('CHAIN', json.dumps(dict(links=N, pitch_mm=round(p * 1000, 3), loop_m=round(Ltot, 4), centre_distance_mm=round(L * 1000, 1), made=made)))

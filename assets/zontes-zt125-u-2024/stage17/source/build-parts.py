"""Parametric mechanical parts from a spec (Blender headless): tubes, bosses, plates, boxes, bolts.

blender -b IN.blend --python build-parts.py -- SPEC.json OUT.blend
SPEC: {"delete": [exact names], "groups": [{"empty": name, "parent": obj, "material_from": obj, "parts": [PART...]}]}
PART: {"name", "type": "tube"|"cyl"|"plate"|"box", "mirror": bool (adds an R copy mirrored in X; names get L/R),
       tube:  "pts": [[x,y,z]...], "od", "smooth": true, "radii": [factor per point] (optional taper)
       cyl:   "p": [x,y,z], "axis": [..], "len", "od", "id"(optional: hollow ring, e.g. clamp around a bar)
       plate: "poly": [[y,z]...] in plane x = "x" (or "poly3": [[x,y,z]...] planar), "t"
       box:   "centre", "size"}
Every part is a separate mesh object named by its spec, parented (world kept) under the group's empty.
Spec points come from fit/assembly/hardpoints.json (see that file for evidence and confidence)."""
import bpy, bmesh, sys, json, math
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index('--') + 1:]
S = json.load(open(argv[0])); out = argv[1]
obs = bpy.data.objects; log = {'deleted': [], 'created': []}
# resolve every material_from BEFORE deleting (a replaced part may donate its material)
MATS = {}
for G in S['groups']:
    for src in [G.get('material_from')] + [P.get('material_from') for P in G['parts']]:
        if src and src not in MATS: MATS[src] = obs[src].material_slots[0].material
for n in S.get('delete', []):
    if n in obs:
        o = obs[n]
        for c in list(o.children):
            mw = c.matrix_world.copy(); c.parent = o.parent; c.matrix_world = mw
        bpy.data.objects.remove(o, do_unlink=True); log['deleted'].append(n)

def link(ob, grp_empty, mat):
    grp_empty.users_collection[0].objects.link(ob)
    if mat: ob.data.materials.append(mat)
    mw = ob.matrix_world.copy(); ob.parent = grp_empty; ob.matrix_parent_inverse = grp_empty.matrix_world.inverted(); ob.matrix_world = mw
    log['created'].append(ob.name)

def finish(ob):
    me = ob.data; bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6); bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    # simple box-projection UVs (unwrap for tiling paint/plastic textures)
    uv = me.uv_layers.new(name='UVMap')
    for p in me.polygons:
        nrm = p.normal; ax = max(range(3), key=lambda i: abs(nrm[i])); a, b = [i for i in range(3) if i != ax]
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co; uv.data[li].uv = (co[a] * 4, co[b] * 4)
    me.update()

def mesh_from(name, verts, faces):
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.validate(); me.update()
    return bpy.data.objects.new(name, me)

def tube(name, pts, od, smooth=True, seg=16, radii=None):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = od / 2; cu.bevel_resolution = 4
    cu.use_fill_caps = True; cu.resolution_u = 8
    if smooth:
        sp = cu.splines.new('BEZIER'); sp.bezier_points.add(len(pts) - 1)
        for i, (bp, p) in enumerate(zip(sp.bezier_points, pts)):
            bp.co = p; bp.handle_left_type = bp.handle_right_type = 'AUTO'
            if radii: bp.radius = radii[i]
    else:
        sp = cu.splines.new('POLY'); sp.points.add(len(pts) - 1)
        for bp, p in zip(sp.points, pts): bp.co = (*p, 1)
    ob = bpy.data.objects.new(name + '_c', cu); bpy.context.scene.collection.objects.link(ob)
    dg = bpy.context.evaluated_depsgraph_get(); me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg)); me.name = name
    bpy.data.objects.remove(ob, do_unlink=True); bpy.data.curves.remove(cu)
    return bpy.data.objects.new(name, me)

def cyl(name, p, axis, length, od, idia=None, seg=24):
    ax = Vector(axis).normalized(); q = ax.to_track_quat('Z', 'Y'); R = q.to_matrix()
    v = []; f = []; rads = [od / 2] + ([idia / 2] if idia else [])
    for r in rads:                                   # rings: [outer z0, outer z1, (inner z0, inner z1)]
        for z in (-length / 2, length / 2):
            for i in range(seg):
                a = 2 * math.pi * i / seg; v.append(Vector(p) + R @ Vector((r * math.cos(a), r * math.sin(a), z)))
    ring = lambda k, i: k * seg + i % seg
    for i in range(seg): f.append((ring(0, i), ring(0, i + 1), ring(1, i + 1), ring(1, i)))
    if idia:
        for i in range(seg):
            f.append((ring(2, i + 1), ring(2, i), ring(3, i), ring(3, i + 1)))          # bore (inward normals)
            f.append((ring(0, i + 1), ring(0, i), ring(2, i), ring(2, i + 1)))          # end face z0
            f.append((ring(1, i), ring(1, i + 1), ring(3, i + 1), ring(3, i)))          # end face z1
    else:
        f.append(tuple(range(seg))[::-1]); f.append(tuple(range(seg, 2 * seg)))
    return mesh_from(name, [tuple(x) for x in v], f)

def prism(name, poly3, t):
    P = [Vector(p) for p in poly3]; nrm = (P[1] - P[0]).cross(P[2] - P[0]).normalized(); h = nrm * t / 2
    v = [tuple(p - h) for p in P] + [tuple(p + h) for p in P]; n = len(P)
    f = [tuple(range(n))[::-1], tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    return mesh_from(name, v, f)

def box(name, c, s):
    c = Vector(c); s = Vector(s) / 2
    v = [tuple(c + Vector((sx * s.x, sy * s.y, sz * s.z))) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return mesh_from(name, v, f)

def make(P, mirror_sign):
    m = lambda p: [p[0] * mirror_sign, p[1], p[2]]
    t = P['type']
    if t == 'tube': return tube(P['_name'], [m(p) for p in P['pts']], P['od'], P.get('smooth', True), radii=P.get('radii'))
    if t == 'cyl': return cyl(P['_name'], m(P['p']), [P['axis'][0] * mirror_sign, P['axis'][1], P['axis'][2]], P['len'], P['od'], P.get('id'))
    if t == 'plate':
        poly3 = P.get('poly3') or [[P['x'], y, z] for y, z in P['poly']]
        ob = prism(P['_name'], [m(p) for p in poly3], P['t'])
        if mirror_sign < 0:          # keep outward normals after mirroring
            pass
        return ob
    if t == 'box': return box(P['_name'], m(P['centre']), P['size'])
    raise ValueError(t)

for G in S['groups']:
    par = obs[G['parent']]; mat = MATS.get(G.get('material_from'))
    emp = bpy.data.objects.new(G['empty'], None); par.users_collection[0].objects.link(emp)
    emp.parent = par; emp.matrix_parent_inverse = par.matrix_world.inverted()
    for P in G['parts']:
        sides = [('', 1)] if not P.get('mirror') else [(' L', 1), (' R', -1)]
        for suf, sg in sides:
            P['_name'] = P['name'] + suf; ob = make(P, sg)
            pm = MATS[P['material_from']] if P.get('material_from') else mat
            link(ob, emp, pm); finish(ob)

bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
print('PARTS', json.dumps({'deleted': log['deleted'], 'created': len(log['created'])}))

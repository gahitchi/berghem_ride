"""Stage 17 batch 2: replace parts with measured meshes (world-space npz from hull-part/holder-loft).

blender -b IN.blend --python batch2.py -- PARAMS.json OUT.blend
PARAMS: {"replace": [{"name": new object name, "npz": path, "parent": object, "material_from": object,
          "delete": [exact object names], "decimate_ratio": r, "uv_island_margin": m}], "rotations": [... as batch1, plus optional "pin": [prefixes kept at their world pose]]}
The new object keeps world placement under its parent (matrix_parent_inverse), so articulation is unchanged."""
import bpy, bmesh, sys, json, math, numpy as np
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index('--') + 1:]
P = json.load(open(argv[0])); out = argv[1]
obs = bpy.data.objects; log = {}

for R in P.get('replace', []):
    src = obs[R['material_from']]; mats = [s.material for s in src.material_slots]
    par = obs[R['parent']] if R.get('parent') else None
    for n in R.get('delete', []):
        o = obs[n]
        for c in list(o.children): c.parent = None                  # (none expected; never orphan silently)
        bpy.data.objects.remove(o, do_unlink=True)
    D = np.load(R['npz']); V = D['V'].astype(float); F = D['F']
    me = bpy.data.meshes.new(R['name']); me.from_pydata(V.tolist(), [], F.tolist()); me.validate(); me.update()
    ob = bpy.data.objects.new(R['name'], me)
    coll = par.users_collection[0] if par else bpy.context.scene.collection; coll.objects.link(ob)
    for m in mats: me.materials.append(m)
    # origin at the mesh centroid-bottom so the object has a meaningful pivot
    c = V.mean(0); me.transform(Matrix.Translation(Vector(-c))); ob.matrix_world = Matrix.Translation(Vector(c))
    if par:
        ob.parent = par; ob.matrix_parent_inverse = par.matrix_world.inverted()
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.selected_objects: o.select_set(False)
    ob.select_set(True)
    if R.get('decimate_ratio'):
        md = ob.modifiers.new('dec', 'DECIMATE'); md.ratio = R['decimate_ratio']
        bpy.ops.object.modifier_apply(modifier=md.name)
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); bm.to_mesh(me); bm.free()
    me.shade_smooth()
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=R.get('uv_island_margin', 0.01))
    bpy.ops.object.mode_set(mode='OBJECT')
    log['replace:' + R['name']] = dict(verts=len(me.vertices), faces=len(me.polygons), deleted=R.get('delete', []))

# Rigid group transforms (same semantics as batch1 section C).
def subtree(root):
    res = [root]
    for c in root.children: res += subtree(c)
    return res
def about(angle_deg, pivot, axis='X'):
    p = Vector(pivot); return Matrix.Translation(p) @ Matrix.Rotation(math.radians(angle_deg), 4, axis) @ Matrix.Translation(-p)
def depth(o):
    d = 0
    while o.parent: o = o.parent; d += 1
    return d
for G in P.get('rotations', []):
    members = set()
    for n in G['objects']:
        for o in obs:
            if o.name.startswith(n): members |= set(subtree(o))
    members = {o for o in members if not any(o.name.startswith(e) for e in G.get('exclude', []))}
    T = about(G.get('angle_deg', 0), G.get('pivot', [0, 0, 0]), G.get('axis', 'X'))
    if 'translate' in G: T = Matrix.Translation(Vector(G['translate'])) @ T
    pinned = set()                                   # "pin": prefixes whose subtree keeps its world pose (e.g. wheel on a re-posed arm)
    for n in G.get('pin', []):
        for o in obs:
            if o.name.startswith(n): pinned |= set(subtree(o))
    keep = {o: o.matrix_world.copy() for o in pinned}
    tg = {o: T @ o.matrix_world.copy() for o in members if o not in pinned}
    for o in sorted(tg, key=depth): o.matrix_world = tg[o]; bpy.context.view_layer.update()
    for o in sorted(keep, key=depth): o.matrix_world = keep[o]; bpy.context.view_layer.update()
    log['rot:' + G['label']] = len(members)

# Optional baked stretch of single meshes along an axis (spring extension); baked into vertices so object
# matrices stay rigid (TRS-exportable). {"objects": [exact names], "axis": [..], "origin": [..], "factor": f, "label": ..}
for S in P.get('stretch', []):
    a = Vector(S['axis']).normalized(); o0 = Vector(S['origin']); f = S['factor']
    for n in S['objects']:
        o = obs[n]; Mw = o.matrix_world; Mi = Mw.inverted()
        for v in o.data.vertices:
            w = Mw @ v.co; d = (w - o0).dot(a); v.co = Mi @ (w + a * (d * (f - 1)))
        o.data.update()
    log['stretch:' + S['label']] = len(S['objects'])

bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
print('BATCH2', json.dumps(log))

"""Dump world-space mesh geometry and articulation frames of a ZT125-U .blend to an .npz (Blender headless).
usage: blender -b FILE.blend --python dump-model.py -- OUT.npz"""
import bpy, sys, numpy as np, json
out = sys.argv[sys.argv.index('--') + 1]
dg = bpy.context.evaluated_depsgraph_get()
V = []; F = []; owner = []; names = []; parents = {}; mats = {}
off = 0
for ob in bpy.context.scene.objects:
    mats[ob.name] = [list(r) for r in ob.matrix_world]
    parents[ob.name] = ob.parent.name if ob.parent else None
    if ob.type != 'MESH' or ob.hide_render:
        continue
    e = ob.evaluated_get(dg); me = e.to_mesh(); me.calc_loop_triangles()
    n = len(me.vertices)
    if n == 0:
        e.to_mesh_clear(); continue
    co = np.empty(n * 3, 'f'); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    M = np.array(ob.matrix_world); co = co @ M[:3, :3].T + M[:3, 3]
    t = np.empty(len(me.loop_triangles) * 3, 'i'); me.loop_triangles.foreach_get('vertices', t)
    V.append(co); F.append(t.reshape(-1, 3) + off); owner += [len(names)] * (len(t) // 3); names.append(ob.name); off += n
    e.to_mesh_clear()
np.savez_compressed(out, V=np.vstack(V), F=np.vstack(F), owner=np.array(owner, 'i'), names=np.array(names))
open(out.replace('.npz', '.json'), 'w').write(json.dumps({'parents': parents, 'matrix_world': mats}, indent=0))
print('dumped', len(names), 'meshes', off, 'vertices')

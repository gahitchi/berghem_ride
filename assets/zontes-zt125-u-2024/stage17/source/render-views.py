"""Inspection renders (Workbench, headless): ortho/iso/underside/bodywork-removed/exploded views.

blender -b FILE.blend --python render-views.py -- SPEC.json OUTDIR
SPEC: {"res": [w, h],
       "sets": {"name": {"include": [subtree/name prefixes] | null (all), "exclude": [prefixes],
                         "explode": {"prefix": [dx, dy, dz], ...}, "highlight": {"prefix": [r,g,b]}}},
       "views": {"name": {"dir": [x, y, z] (camera direction FROM target), "ortho": true, "up": [0,0,1]}},
       "jobs": [["set", "view"], ...]}
World frame: +X left, -Y forward, +Z up. Colours: object random by default; highlighted parts in given colour."""
import bpy, sys, json, math
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index('--') + 1:]
S = json.load(open(argv[0])); out = argv[1]
sc = bpy.context.scene; sc.render.engine = 'BLENDER_WORKBENCH'
sc.render.resolution_x, sc.render.resolution_y = S.get('res', [1200, 900]); sc.render.film_transparent = False
sh = sc.display.shading; sh.light = 'STUDIO'; sh.color_type = 'OBJECT'; sh.show_cavity = True; sh.cavity_type = 'BOTH'
sh.show_object_outline = True; sh.background_type = 'VIEWPORT'; sh.background_color = (1, 1, 1)
sc.view_settings.view_transform = 'Standard'
meshes = [o for o in sc.objects if o.type == 'MESH']
orig_vis = {o: o.hide_render for o in meshes}
orig_mw = {o: o.matrix_world.copy() for o in meshes}

def chain(o):
    c = [o.name]; p = o.parent
    while p: c.append(p.name); p = p.parent
    return c

def match(o, prefixes):
    return any(n.startswith(tuple(prefixes)) for n in chain(o))

import random
for o in meshes:
    r = random.Random(o.name); o.color = (0.35 + 0.5 * r.random(), 0.35 + 0.5 * r.random(), 0.35 + 0.5 * r.random(), 1)

cam_data = bpy.data.cameras.new('inspect'); cam = bpy.data.objects.new('inspect', cam_data); sc.collection.objects.link(cam); sc.camera = cam

for setname, viewname in S['jobs']:
    st = S['sets'][setname]; vw = S['views'][viewname]
    vis = []
    for o in meshes:
        o.matrix_world = orig_mw[o]
        show = (not orig_vis[o]) and (st.get('include') is None or match(o, st['include'])) and not match(o, st.get('exclude', []))
        o.hide_render = not show
        if show: vis.append(o)
        col = None
        for pfx, c in st.get('highlight', {}).items():
            if match(o, [pfx]): col = c
        if col: o.color = (*col, 1)
        else:
            r = random.Random(o.name); o.color = (0.35 + 0.5 * r.random(), 0.35 + 0.5 * r.random(), 0.35 + 0.5 * r.random(), 1)
    for pfx, d in st.get('explode', {}).items():
        for o in vis:
            if match(o, [pfx]): o.matrix_world = Matrix.Translation(Vector(d)) @ orig_mw[o]
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in vis for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    ctr = (lo + hi) / 2; rad = (hi - lo).length / 2
    d = Vector(vw['dir']).normalized(); cam.location = ctr + d * rad * 6
    up = Vector(vw.get('up', [0, 0, 1]))
    z = d; x = up.cross(z); x = x.normalized() if x.length > 1e-6 else Vector((1, 0, 0)); y = z.cross(x)
    cam.matrix_world = Matrix((x, y, z)).transposed().to_4x4(); cam.location = ctr + d * rad * 6
    if vw.get('ortho', True):
        cam_data.type = 'ORTHO'; cam_data.ortho_scale = rad * 2.05
    else:
        cam_data.type = 'PERSP'; cam_data.lens = 50 * 6 * 0.95 / 2
    cam_data.clip_end = rad * 20
    sc.render.filepath = f'{out}/{setname}--{viewname}.png'
    bpy.ops.render.render(write_still=True)
    print('rendered', sc.render.filepath, len(vis), 'objects')
for o in meshes: o.hide_render = orig_vis[o]; o.matrix_world = orig_mw[o]

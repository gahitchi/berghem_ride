"""Upper-body sections by exact plane slicing (bmesh bisect of evaluated meshes) of every object whose name matches the
upper-body prefixes. Transverse stations y = const and the longitudinal centre plane x = 0.
usage: blender -b MODEL.blend --python sections.py -- OUT.json"""
import bpy,bmesh,sys,json
from mathutils import Vector as V
out=sys.argv[sys.argv.index('--')+1]
PRE=('Painted knee and tank cover','Tank','Dorsal keyless','Five scallop','Six notch','Black shoulder trim','Upper orange tank insert','Rider saddle','Raised passenger cushion','Rider pad','Pillion')
dg=bpy.context.evaluated_depsgraph_get()
def segs(o,co,no):
    e=o.evaluated_get(dg);me=e.to_mesh();bm=bmesh.new();bm.from_mesh(me);e.to_mesh_clear();bm.transform(o.matrix_world)
    g=bm.verts[:]+bm.edges[:]+bm.faces[:];r=bmesh.ops.bisect_plane(bm,geom=g,plane_co=co,plane_no=no,dist=1e-6)
    cut=[x for x in r['geom_cut'] if isinstance(x,bmesh.types.BMEdge)];s=[[list(ed.verts[0].co),list(ed.verts[1].co)] for ed in cut];bm.free();return s
objs=[o for o in bpy.data.objects if o.type=='MESH' and o.name.startswith(PRE)]
res=dict(transverse={},longitudinal={})
for y in (-.92,-.88,-.84,-.80,-.767,-.74,-.70,-.66,-.62,-.55,-.45,-.35):
    res['transverse'][str(y)]={o.name:s for o in objs if (s:=segs(o,V((0,y,0)),V((0,1,0))))}
res['longitudinal']['0']={o.name:s for o in objs if (s:=segs(o,V((0,0,0)),V((1,0,0))))}
open(out,'w').write(json.dumps(res))
print('objects',len(objs))

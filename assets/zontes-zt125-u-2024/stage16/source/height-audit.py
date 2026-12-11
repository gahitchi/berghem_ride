"""Height investigation (regulatory convention): highest fixed parts excluding the rear-view mirror assemblies, plus
stance inputs (tyre outer radii, axle heights). usage: blender -b MODEL.blend --python height-audit.py -- OUT.json"""
import bpy,sys,json
from mathutils import Vector as V
out=sys.argv[sys.argv.index('--')+1]
MIRROR=('Angular mirror housing','Reflective mirror face','Mirror stem','Mirror head ball socket','Mirror adjuster','Mirror')
dg=bpy.context.evaluated_depsgraph_get();rows=[]
def in_mirrors(o):
    p=o
    while p:
        if p.name.startswith(MIRROR) or p.name=='BR_MIRRORS':return True
        p=p.parent
    return False
for o in bpy.data.objects:
    if o.type!='MESH':continue
    e=o.evaluated_get(dg);me=e.to_mesh();M=o.matrix_world
    if len(me.vertices):
        zs=[(M@v.co) for v in me.vertices];top=max(zs,key=lambda p:p.z);bot=min(zs,key=lambda p:p.z)
        rows.append(dict(name=o.name,mirror=in_mirrors(o),top_z=top.z,top_at=list(top),bottom_z=bot.z))
    e.to_mesh_clear()
rows.sort(key=lambda r:-r['top_z'])
nm=[r for r in rows if not r['mirror']]
ground=min(r['bottom_z'] for r in rows)
res=dict(ground_z=ground,physical_height_m=rows[0]['top_z']-ground,regulatory_height_m=nm[0]['top_z']-ground,
  highest_non_mirror=[dict(name=r['name'],height_m=round(r['top_z']-ground,4),at=[round(c,4) for c in r['top_at']]) for r in nm[:15]],
  highest_overall=[dict(name=r['name'],height_m=round(r['top_z']-ground,4)) for r in rows[:5]],
  axles=dict(front=list(bpy.data.objects['BR_FRONT_WHEEL'].matrix_world.translation),rear=list(bpy.data.objects['BR_REAR_WHEEL'].matrix_world.translation)))
open(out,'w').write(json.dumps(res,indent=1));print(json.dumps(res,indent=1)[:3000])

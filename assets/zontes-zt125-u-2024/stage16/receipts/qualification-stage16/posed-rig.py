"""Reopen the published studio, inspect optical/material setup and exercise local axes."""
from pathlib import Path
import bpy,sys,json,math,hashlib
from mathutils import Matrix,Vector
base=Path('/home/blob/BergamoRide/assets/zontes-zt125-u-2024/stage16')
output=Path('/home/blob/BergamoRide/assets/zontes-zt125-u-2024/stage16/receipts/qualification-stage16/studio')
output.mkdir(exist_ok=False)
scene=bpy.context.scene
objects=bpy.data.objects
update=bpy.context.view_layer.update
test={}
def check(label,result):test[label]=bool(result)
def point(name,v=(0,0,0)):return objects[name].matrix_world@Vector(v)
def between(a,b):return (a-b).length
def exercise(group,delta,move,fixed,min_delta):
    o=objects[group]; old=o.matrix_basis.copy()
    # Test off-axis points on the mesh and objects that should stay still.
    p,q=point(move,(.015,.008,.01)),point(fixed,(.015,.008,.01))
    o.matrix_basis=old@delta;update()
    check(group+' moves '+move,between(point(move,(.015,.008,.01)),p)>min_delta)
    check(group+' leaves '+fixed+' fixed',between(point(fixed,(.015,.008,.01)),q)<1e-6)
    o.matrix_basis=old;update()
for label in ['Front','Rear']:
    group='BR_'+label.upper()+'_WHEEL'
    exercise(group,Matrix.Rotation(.6,4,'Z'),label+' five-spoke cast web',label+' caliper bridge',.005)
exercise('BR_STEERING',Matrix.Rotation(.25,4,'Z'),'BR_FRONT_AXLE','BR_REAR_AXLE',.001)
exercise('BR_FORK_LOWER',Matrix.Translation((0,0,.03)),'Front caliper bridge','BR_STEER_TOP',.025)
exercise('BR_SWINGARM',Matrix.Rotation(.1,4,'Z'),'BR_REAR_AXLE','BR_FRONT_AXLE',.02)
exercise('Clutch lever L',Matrix.Rotation(.25,4,'Z'),'Forged hand lever L','BR_LEFT_GRIP',.001)
cams=[o.name for o in scene.objects if o.type=='CAMERA']
ls=[o.name for o in scene.objects if o.type=='LIGHT']
check('four requested camera directions',all(k in cams for k in ['Front','Rear','Side left','Three-quarter front']))
check('four studio area lights',len(ls)==4 and all(objects[n].data.type=='AREA' for n in ls))
check('studio current camera',scene.camera.name=='Three-quarter front')
check('motorcycle collection groups',len(bpy.data.collections['Motorcycle assembly'].children)>=16)
check('materials assigned throughout',all(o.material_slots and all(slot.material for slot in o.material_slots) for o in objects['BR_MOTORCYCLE'].children_recursive if o.type=='MESH'))
check('all 14 named livery and normal maps packed',{'L-tank', 'R-tank', 'saddle original microrelief', 'L-belly', 'L-fender', 'L-duct', 'R-belly', 'R-duct', 'L-badge', 'R-fender', 'rubber original microrelief', 'L-tail', 'R-tail', 'R-badge'} <= {i.name.rsplit('.',1)[0] if i.name.endswith('.png') else i.name for i in bpy.data.images if i.packed_file})
for dst,src in [('progress.blend','inspection.blend'),('progress.png','three-quarter.png')]:
    check(dst+' matches archived milestone',(base.parent/dst).read_bytes()==(base/'studio'/'stage16'/src).read_bytes())
receipt={'status':'pass' if all(test.values()) else 'failed','tests':test,'cameras':cams,'lights':ls,
         'collections':[c.name for c in bpy.data.collections['Motorcycle assembly'].children]}
(output/'inspection.json').write_text(json.dumps(receipt,indent=2)+'\n')
if not all(test.values()):raise RuntimeError([k for k,v in test.items() if not v])
# Views use the same studio and materials as progress.png. Leave saved files untouched.
scene.render.resolution_percentage=72
for name in ['Front','Side right','Rear','Three-quarter rear','Cockpit']:
    scene.camera=objects[name];scene.render.filepath=str(output/(name+'.png'))
    bpy.ops.render.render(write_still=True)
print('Verified inspection studio and pivots',receipt['status'])

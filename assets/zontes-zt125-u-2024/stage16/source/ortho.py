"""True orthographic review renders (top, front, rear, right side) of an inspection scene.
usage: blender -b INSPECTION.blend --python ortho.py -- OUT_DIR [samples]
World axes: +X left, -Y forward, +Z up. Every view uses the same metric scale (ortho_scale 2.3 m on the long edge)
so top views of different stages can be overlaid pixel for pixel."""
import bpy,sys
from pathlib import Path
from mathutils import Vector as V
argv=sys.argv[sys.argv.index('--')+1:];out=Path(argv[0]);out.mkdir(parents=True,exist_ok=True)
samples=int(argv[1]) if len(argv)>1 else 32
scene=bpy.context.scene;scene.render.engine='CYCLES';scene.cycles.samples=samples;scene.cycles.use_denoising=True
scene.render.resolution_x=1600;scene.render.resolution_y=1600;scene.render.film_transparent=False
for o in scene.objects:
    if o.name=='Studio floor':o.hide_render=True
C=V((0,-.6775,.6))  # mid-wheelbase reference
views={'top':(V((0,-.6775,4)),V((0,0,-1)),V((0,-1,0))),
       'front':(V((0,-5,.6)),V((0,1,0)),V((0,0,1))),
       'rear':(V((0,4,.6)),V((0,-1,0)),V((0,0,1))),
       'right':(V((-4,-.6775,.6)),V((1,0,0)),V((0,0,1))),
       'top-front-quarter':(V((0,-.6775,.6))+V((-1.2,-1.6,2.2)),None,V((0,0,1)))}
for name,(loc,d,up) in views.items():
    cam=bpy.data.objects.new('Ortho '+name,bpy.data.cameras.new('Ortho '+name));scene.collection.objects.link(cam)
    cam.location=loc
    d=d if d is not None else (C-loc).normalized()
    cam.rotation_euler=d.to_track_quat('-Z','Y' if name!='top' else 'Y').to_euler()
    if name=='top':
        # look straight down with the bike's nose at the top of the frame
        from mathutils import Matrix
        cam.matrix_world=Matrix(((-1,0,0,loc.x),(0,-1,0,loc.y),(0,0,1,loc.z),(0,0,0,1)))  # looks down; image up = -Y (nose)
    cam.data.type='ORTHO';cam.data.ortho_scale=2.3;cam.data.clip_end=20
    scene.camera=cam;scene.render.filepath=str(out/f'{name}.png');bpy.ops.render.render(write_still=True)

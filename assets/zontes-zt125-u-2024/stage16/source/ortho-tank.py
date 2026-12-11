"""Zoomed orthographic top and front views of the tank region. usage: blender -b SCENE --python ortho-tank.py -- OUT_DIR"""
import bpy,sys
from pathlib import Path
from mathutils import Matrix
argv=sys.argv[sys.argv.index('--')+1:];out=Path(argv[0]);out.mkdir(parents=True,exist_ok=True)
scene=bpy.context.scene;scene.render.engine='CYCLES';scene.cycles.samples=24;scene.cycles.use_denoising=True
scene.render.resolution_x=1200;scene.render.resolution_y=1200
for o in scene.objects:
    if o.name=='Studio floor':o.hide_render=True
for name,M,scale in [('tank-top',Matrix(((-1,0,0,0),(0,-1,0,-.80),(0,0,1,3),(0,0,0,1))),.80),
                     ('tank-front',Matrix(((-1,0,0,0),(0,0,1,-4),(0,1,0,.80),(0,0,0,1))),.80),
                     ('tank-rear',Matrix(((1,0,0,0),(0,0,-1,3),(0,1,0,.85),(0,0,0,1))),.80)]:
    cam=bpy.data.objects.new(name,bpy.data.cameras.new(name));scene.collection.objects.link(cam);cam.matrix_world=M
    cam.data.type='ORTHO';cam.data.ortho_scale=scale;cam.data.clip_end=20;scene.camera=cam
    scene.render.filepath=str(out/f'{name}.png');bpy.ops.render.render(write_still=True)

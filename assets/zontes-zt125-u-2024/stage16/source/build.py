"""Stage 16 sub-stage build (copied from Stage 15): resume the immutable Stage 14 source helpers, apply one sub-stage, package."""
from pathlib import Path
import sys,bpy,math,json,os,bmesh
import numpy as np
from mathutils import Vector as V,Matrix
from math import sin,cos,tau,pi
D=Path(__file__).resolve().parents[1];Q=D.parent/'studio-refinement';P=D.parent/'phase-ii';S=P/'source';BASE=next(D.parent.glob('*-assembly'))
stage=sys.argv[-1];OUT=D/'export'/stage;OUT.mkdir(exist_ok=False)
script=(S/'reconstruct.py').read_text()
exec(script[script.index('scene=bpy.context.scene'):script.index("if stage=='stage1'")])
script=(Q/'source/build.py').read_text()
exec(script[script.index('rotation=json.loads'):script.index('exec(compile')])
if stage=='saddle':
    fit=json.loads((D/'fit/pad-sections.json').read_text())
    def pad_point(p):
        s=-p.y;w,ds,h,edge=[np.interp(s,fit['stations'],a) for a in np.array(fit['width_foreaft_crown_edge']).T]
        return V((p.x*(1+w),p.y-ds,p.z+h+edge*min(1,abs(p.x)/.12)**2))
    for ob in scene.objects:
        if ob.name.startswith(('Raised passenger cushion','Passenger strap','Passenger seat pan','Pillion pan side bracket')):
            # Transfer the fitted rim to its pan; attenuate the displacement down to the mounting bracket.
            change_mesh(ob,lambda p:p.lerp(pad_point(p),1. if ob.parent==pillion else np.clip((p.z-.83)/.052,0,1)))
else:exec(compile((D/'source/detail.py').read_text(),'detail.py','exec'))
scene['visual_reconstruction']='Stage 16 '+stage
bpy.context.view_layer.update()
if stage=='saddle':bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'ZT125-U.blend'),compress=True)
else:
    for g in groups:frames[g]=g.matrix_world.copy()
    def dump(name,data):(OUT/name).write_text(json.dumps(data,indent=2))
    script=(BASE/'source/package.py').read_text();exec(script[script.index('def glb('):])


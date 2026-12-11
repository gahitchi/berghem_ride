"""Measure the dark-top / matte-blue shoulder boundary of the tank in near-lateral calibrated fit views.
For each image column over the tank, start at the photo silhouette top and walk down until the pixel turns matte blue
(B - R > BLUE and B > 60) for 3 consecutive pixels. The boundary pixel is back-projected onto the Stage 15 painted
cover surface (ray cast from the camera), giving a 3D point (x, y, z) on the camera-near side. Only columns where the
silhouette top is the tank (model part under the top pixel is a tank part) are used.
usage: blender -b MODEL.blend --python tank-shoulder.py -- OUT.json views..."""
import bpy,sys,json
from pathlib import Path
import numpy as np
from mathutils import Vector as V
from mathutils.bvhtree import BVHTree
argv=sys.argv[sys.argv.index('--')+1:];out=Path(argv[0]);views=[int(v) for v in argv[1:]]
D=Path('/home/blob/BergamoRide/assets/zontes-zt125-u-2024');Q=D/'studio-refinement'
CAM=json.loads((Q/'fit/cameras.json').read_text())
from PIL import Image
def readcam(i):
    c=CAM['views'][str(i)];return np.asarray(c['rotation_rows']),np.asarray(c['location']),CAM['focal_px'],np.asarray(c['principal_px'])
def ray(c,u,v):
    R,C,f,pp=c;d=np.array([(u-pp[0])/f,-(v-pp[1])/f,-1.]);d=R.T@d;return C,d/np.linalg.norm(d)
dg=bpy.context.evaluated_depsgraph_get()
def tree(names):
    vs=[];fs=[];off=0
    for n in names:
        o=bpy.data.objects[n].evaluated_get(dg);me=o.to_mesh();M=o.matrix_world
        vs+=[M@v.co for v in me.vertices];fs+=[tuple(off+k for k in p.vertices) for p in me.polygons];off+=len(me.vertices);o.to_mesh_clear()
    return BVHTree.FromPolygons(vs,fs)
tank=tree(['Painted knee and tank cover left','Painted knee and tank cover right','Dorsal keyless filler surround','Five scallop filler lid'])
covers={s:tree(['Painted knee and tank cover '+s]) for s in ('left','right')}
res={}
for i in views:
    c=readcam(i);im=np.asarray(Image.open(Q/'local/rotation'/f'{i:02}.webp').convert('RGB')).astype(int)
    mk=np.asarray(Image.open(Q/'fit'/f'mask-{i:02}.png')).astype(bool)
    side='left' if c[1][0]>0 else 'right';pts=[]
    for u in range(0,1200,2):
        col=mk[:,u];
        if not col[100:700].any():continue
        top=100+int(np.argmax(col[100:700]))
        C,d=ray(c,u,top+2);hit=tank.ray_cast(V(C),V(d),20)
        if hit[0] is None:continue
        y=hit[0].y
        if not (-1.0<y<-0.60):continue
        r,g,b=im[top:top+60,u].T;blue=(b-r>22)&(b>60)
        run=np.convolve(blue.astype(int),np.ones(3,int),'valid')>=3
        if not run.any():continue
        k=int(np.argmax(run));vb=top+k
        C,d=ray(c,u,vb);h=covers[side].ray_cast(V(C),V(d),20)
        if h[0] is None:continue
        pts.append(dict(u=u,top=top,boundary=vb,band_px=k,point=list(h[0])))
    res[i]=dict(side=side,points=pts);print(i,side,len(pts),'median band px',np.median([p['band_px'] for p in pts]) if pts else None)
out.write_text(json.dumps(res,indent=1))

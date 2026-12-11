"""Trace the photographed outer-tube centreline in near-lateral calibrated views and triangulate it.
Per row, inside a window around the Stage 15 tube, find the dark run (luminance < THR) that contains the most dark pixels
and lies within plausible width; its midpoint is the tube centre for that row. Each centre is back-projected onto the
camera-near leg plane x = +/-XLEG; robust line fits give y(z) per view, then pooled.
usage: fork-centreline.py OUT.json [views]"""
import sys,json
from pathlib import Path
D=Path(__file__).resolve().parents[1];Q=D.parent/'studio-refinement';sys.path.insert(0,str(Q/'source'))
from measure import *
out=Path(sys.argv[1]);views=[int(v) for v in sys.argv[2:]] or [1,2,19,20,21,38]
r=json.loads((D/'fit/fork-front-edge-stage15.json').read_text());u=np.array(r['axes']['L']['direction']);a0=np.array(r['axes']['L']['centre'])
XLEG=.091;THR=70
def ray_plane(c,px,x0):
    R,C=c[0],c[1]
    # pixel -> camera ray using the calibrated projection: solve numerically with two depths
    d=None
    # generic: find world point on plane x=x0 that projects to px via 2D Newton on (y,z)
    y,z=-1.2,.65
    for _ in range(30):
        p=project(np.array([[x0,y,z]]),c)[0];e=p-px
        J=np.array([(project(np.array([[x0,y+1e-4,z]]),c)[0]-p)/1e-4,(project(np.array([[x0,y,z+1e-4]]),c)[0]-p)/1e-4]).T
        step=np.linalg.solve(J,e);y-=step[0];z-=step[1]
        if np.abs(step).max()<1e-7:break
    return y,z
res={}
for i in views:
    c=readcam(i);lum=np.array(source(i).convert('L')).astype(float)
    near=1 if c[1][0]>0 else -1;x0=near*XLEG;pts=[]
    for z in np.arange(.52,.90,.005):
        P=a0.copy();P[0]=x0;P=P+u*(z-P[2])/u[2]
        p=project(np.array([P]),c)[0];v=int(round(p[1]));uc=int(round(p[0]))
        row=lum[v,uc-70:uc+50] if near<0 else lum[v,uc-50:uc+70]
        off=uc-70 if near<0 else uc-50
        dark=row<THR;best=None;k=0
        while k<len(dark):
            if dark[k]:
                j=k
                while j<len(dark) and dark[j]:j+=1
                if 18<=j-k<=40 and (best is None or j-k>best[1]-best[0]):best=(k,j)
                k=j
            else:k+=1
        if best is None:continue
        mid=off+(best[0]+best[1]-1)/2;y,zz=ray_plane(c,np.array([mid,v]),x0)
        pts.append([zz,y,best[1]-best[0]])
    pts=np.array(pts)
    if len(pts)<8:print(i,'too few');continue
    # robust line y = a + b z
    A=np.c_[np.ones(len(pts)),pts[:,0]];w=np.ones(len(pts))
    for _ in range(5):
        coef=np.linalg.lstsq(A*w[:,None],pts[:,1]*w,rcond=None)[0];res_=pts[:,1]-A@coef;s=np.median(abs(res_))*1.48+1e-4;w=1/np.maximum(1,abs(res_)/(2*s))
    model_y=lambda z:a0[1]+u[1]*(z-a0[2])/u[2]
    rake=np.degrees(np.arctan(coef[1]))
    res[i]=dict(near_x=x0,rows=pts.tolist(),y0=float(coef[0]),dydz=float(coef[1]),rake_deg=float(rake),
                dy_at={str(z):float(coef[0]+coef[1]*z-model_y(z)) for z in (.30,.55,.65,.75,.85,.94)})
    print(i,'n=%d rake %.1f deg (Stage 15 %.1f)'%(len(pts),rake,np.degrees(np.arctan(u[1]/u[2]))),' '.join('z%.2f:%+.3f'%(float(z),d) for z,d in res[i]['dy_at'].items()),'median width px %.0f'%np.median(pts[:,2]))
out.write_text(json.dumps(res,indent=1))

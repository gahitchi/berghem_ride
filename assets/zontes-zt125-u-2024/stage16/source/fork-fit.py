"""Joint fit of outer-tube placement: lateral half-spacing change dx and fore-aft shift dy (world Y, +rearward), with the
Stage 15 rake kept. Band-contrast score (black outer tube vs flanks) on the lower exposed tube section z .58-.70, where
the studio background or bodywork lies on both sides. Each view's score curve is normalised (z-score) before summing,
so no single high-contrast view dominates. Training views fit; withheld views are only reported.
usage: fork-fit.py OUT.json"""
import sys,json
from pathlib import Path
D=Path(__file__).resolve().parents[1];Q=D.parent/'studio-refinement';sys.path.insert(0,str(Q/'source'))
from measure import *
out=Path(sys.argv[1])
r=json.loads((D/'fit/fork-front-edge-stage15.json').read_text())
u=np.array(r['axes']['L']['direction']);a0=np.array(r['axes']['L']['centre'])  # x=+.091
fit=[i for i in range(1,39) if CAM['views'][str(i)]['role']=='fit'];held=[i for i in range(1,39) if CAM['views'][str(i)]['role']=='withheld']
DX=np.round(np.arange(-.01,.0701,.0025),4);DY=np.round(np.arange(-.01,.0701,.0025),4)
def contrast(i,dx,dy,dia,lum,c):
    vals=[];flank=[]
    for sx in (1,-1):
        cam_side=np.sign(c[1][0])
        if c[1][0]*sx<0 and abs(c[1][0])>1.5:continue  # far leg in strongly lateral views is hidden behind the near leg/wheel
        a=a0.copy();a[0]=sx*(abs(a0[0])+dx);a[1]+=dy
        for z in np.linspace(.58,.70,13):
            P=a+u*(z-a[2])/u[2];p0,p1=project(np.array([P,P+u*.05]),c);t=(p1-p0)/np.linalg.norm(p1-p0);n=np.array([-t[1],t[0]])
            # true silhouette half-width: project the two tangent generators seen from the camera
            view=P-c[1];view/=np.linalg.norm(view);side=np.cross(u,view);side/=np.linalg.norm(side)
            q=project(np.array([P+side*dia/2,P-side*dia/2]),c);hw=abs(np.dot(q[0]-q[1],n))/2
            for k in np.linspace(-.75,.75,7):
                x,y=p0+n*hw*k;vals.append(lum[int(round(y)),int(round(x))])
            for k in (-1.8,-1.5,1.5,1.8):
                x,y=p0+n*hw*k;flank.append(lum[int(round(y)),int(round(x))])
    return float(np.median(flank)-np.mean(vals))
def surface(i,dia):
    c=readcam(i);lum=np.array(source(i).convert('L')).astype(float)
    return np.array([[contrast(i,dx,dy,dia,lum,c) for dy in DY] for dx in DX])
res={'dx':DX.tolist(),'dy':DY.tolist(),'views':{}}
S=0
for i in fit:
    s=surface(i,.050);res['views'][i]=s.tolist();S=S+(s-s.mean())/(s.std()+1e-9)
k=np.unravel_index(np.argmax(S),S.shape);best=(float(DX[k[0]]),float(DY[k[1]]))
res['best']=dict(dx=best[0],dy=best[1]);print('fit best dx %+.4f dy %+.4f'%best)
# withheld report: contrast at Stage 15 placement vs fitted placement
rep={}
for i in held:
    c=readcam(i);lum=np.array(source(i).convert('L')).astype(float)
    rep[i]=dict(stage15=contrast(i,0,0,.05,lum,c),fitted=contrast(i,best[0],best[1],.05,lum,c));print('withheld',i,'%.1f -> %.1f'%(rep[i]['stage15'],rep[i]['fitted']))
res['withheld']=rep
# diameter sensitivity at the fitted placement (training views)
dd={}
for dia in (.040,.044,.047,.050,.054,.058):
    vs=[]
    for i in fit:
        c=readcam(i);lum=np.array(source(i).convert('L')).astype(float);vs.append(contrast(i,best[0],best[1],dia,lum,c))
    dd[dia]=float(np.mean(vs));print('diameter %.3f mean contrast %.1f'%(dia,dd[dia]))
res['diameter_contrast']=dd
out.write_text(json.dumps(res,indent=1))

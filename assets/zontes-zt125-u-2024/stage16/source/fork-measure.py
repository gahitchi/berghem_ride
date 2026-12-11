"""Stage 16 fork placement probe. For each calibrated view, compare the photographed front (leading) edge of the
outer fork tubes with the model's, row by row, and express the offset as a fore-aft (world Y) displacement at the
fork-axis height of that row. Only rows where the photo shows background immediately ahead of the tube are used.
usage: python3 -I fork-measure.py MODEL_FOLDER OUT.json [views...]"""
import sys,json
from pathlib import Path
D=Path(__file__).resolve().parents[1];Q=D.parent/'studio-refinement';sys.path.insert(0,str(Q/'source'))
from measure import *
folder=Path(sys.argv[1]).resolve();out=Path(sys.argv[2])
views=[int(v) for v in sys.argv[3:]] or [1,2,19,20,21,37,38]
m=model(folder);names=m[-1];pts,tris,owners,_=m
tube=[j for j,n in enumerate(names) if n.startswith(('Upper fork barrel','Fork collar','Fork dust lip'))]
# Model outer-tube axis per side from the barrel vertices (principal direction).
axes={}
for side in 'LR':
    j=names.index('Upper fork barrel '+side);sel=np.unique(tris[owners==j]);p=pts[sel];c=p.mean(0)
    u=np.linalg.svd(p-c)[2][0];u=u if u[2]>0 else -u;axes[side]=(c,u)
def axis_point(side,z):
    c,u=axes[side];return c+u*(z-c[2])/u[2]
res={'axes':{s:dict(centre=axes[s][0].tolist(),direction=axes[s][1].tolist()) for s in axes},'views':{}}
for i in views:
    c=readcam(i);o=raster(m,i);mk=np.array(Image.open(F/f'mask-{i:02}.png')).astype(bool)
    lum=np.array(source(i).convert('L')).astype(int)
    fwd=np.sign((project(np.array([[0,-1.355,.29]]),c)-project(np.array([[0,0,.3]]),c))[0,0])  # +1: bike faces +u
    near='L' if (c[1]-np.array([0,-1.2,.6]))[0]>0 else 'R'  # camera on +X side sees the left leg nearest
    sel=np.isin(o,tube);rows=[]
    for v in range(sel.shape[0]):
        us=np.nonzero(sel[v])[0]
        if len(us)<8:continue
        mf=us.max() if fwd>0 else us.min()
        # photo leading edge: forward-most foreground pixel in a window, with >=8 px of background ahead of it
        lo,hi=(mf-45,mf+25) if fwd>0 else (mf-25,mf+45)
        best=None
        for u in (range(hi,lo,-1) if fwd>0 else range(lo,hi)):
            ahead=mk[v,u+1:u+9] if fwd>0 else mk[v,u-8:u]
            if mk[v,u] and len(ahead)==8 and not ahead.any() and lum[v,u]<110:best=u;break
        if best is None:continue
        # model edge must itself be on background in the photo ahead (otherwise occluded by other parts)
        # world fore-aft displacement per pixel at the axis point of this row
        zs=np.linspace(.3,1.0,141);pv=np.array([project(axis_point(near,z)[None],c)[0] for z in zs])
        z=float(np.interp(v,pv[::-1,1],zs[::-1])) if pv[0,1]>pv[-1,1] else float(np.interp(v,pv[:,1],zs))
        P=axis_point(near,z);du=(project((P+[0,.01,0])[None],c)-project(P[None],c))[0,0]/.01  # px per metre of +Y
        rows.append(dict(v=v,z=round(z,4),model_edge=int(mf),photo_edge=int(best),dy_m=round(float((best-mf)/du),4)))
    res['views'][i]=dict(near_leg=near,rows=rows)
    if rows:
        a=np.array([[r['z'],r['dy_m']] for r in rows]);print(i,near,len(rows),'z %.3f-%.3f'%(a[:,0].min(),a[:,0].max()),'median dy %.4f'%np.median(a[:,1]))
out.write_text(json.dumps(res,indent=1))

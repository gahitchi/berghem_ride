"""Fit a fore-aft (world Y) shift of the black outer fork tubes against calibrated photos.
For each candidate shift the projected band of the camera-near outer tube (z .58-.86, diameter D) is sampled; the score is
the flank luminance minus the band luminance (the outer tube is black anodised; the flanks are background or bodywork).
The steering axis and wheel axle are not moved by this probe. usage: fork-shift.py MODEL_FOLDER OUT.json DIAMETER views..."""
import sys,json
from pathlib import Path
D=Path(__file__).resolve().parents[1];Q=D.parent/'studio-refinement';sys.path.insert(0,str(Q/'source'))
from measure import *
folder=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]);dia=float(sys.argv[3]);views=[int(v) for v in sys.argv[4:]]
r=json.loads((D/'fit/fork-front-edge-stage15.json').read_text())
ZLO,ZHI=[float(v) for v in __import__("os").environ.get("FORKZ",".58,.70").split(",")]
shifts=np.round(np.arange(-.03,.1001,.0025),4);res={}
for i in views:
    c=readcam(i);lum=np.array(source(i).convert('L')).astype(float)
    near='L' if (c[1]-np.array([0,-1.2,.6]))[0]>0 else 'R'
    a=np.array(r['axes'][near]['centre']);u=np.array(r['axes'][near]['direction'])
    scores=[]
    for s in shifts:
        vals=[];flank=[]
        for z in np.linspace(ZLO,ZHI,25):
            P=a+u*(z-a[2])/u[2]+[0,s,0]
            # image direction perpendicular to the projected axis, and pixel half-width of the tube
            p0,p1=project(np.array([P,P+u*.05]),c);t=(p1-p0)/np.linalg.norm(p1-p0);n=np.array([-t[1],t[0]])
            side=np.cross(u,[1,0,0]);side/=np.linalg.norm(side)
            q=project(np.array([P+side*dia/2,P-side*dia/2]),c);hw=abs(np.dot(q[0]-q[1],n))/2
            for k in np.linspace(-.8,.8,9):
                x,y=p0+n*hw*k;vals.append(lum[int(round(y)),int(round(x))])
            for k in (-1.9,-1.6,1.6,1.9):
                x,y=p0+n*hw*k;flank.append(lum[int(round(y)),int(round(x))])
        scores.append(float(np.median(flank)-np.mean(vals)))
    best=float(shifts[int(np.argmax(scores))]);res[i]=dict(near=near,best_shift_m=best,scores=scores)
    print(i,near,'best dy %+.4f'%best,'contrast %.1f (at 0: %.1f)'%(max(scores),scores[int(np.argmin(abs(shifts)))]))
out.write_text(json.dumps(dict(diameter=dia,shifts=shifts.tolist(),views=res),indent=1))

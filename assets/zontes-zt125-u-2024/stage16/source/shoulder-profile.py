"""Pool the per-view shoulder boundary points (fit/tank-shoulder.json, fitting views only) into one symmetric
profile x_b(y), z_b(y): median per 20 mm station, stations with fewer than 6 points dropped, 3-tap smoothing."""
import json,numpy as np
from pathlib import Path
D=Path(__file__).resolve().parents[1]
r=json.loads((D/'fit/tank-shoulder.json').read_text())
p=np.array([q['point'] for v in r.values() for q in v['points']]);p[:,0]=abs(p[:,0])
ys=np.arange(-.93,-.60,.02);rows=[]
for y in ys:
    s=p[(p[:,1]>=y-.01)&(p[:,1]<y+.01)]
    if len(s)>=6:rows.append([float(y),float(np.median(s[:,0])),float(np.median(s[:,2])),len(s),float(np.percentile(s[:,0],75)-np.percentile(s[:,0],25))])
a=np.array(rows);sm=a.copy()
for k in (1,2):sm[1:-1,k]=(a[:-2,k]+2*a[1:-1,k]+a[2:,k])/4
out=dict(source='fit/tank-shoulder.json (views '+','.join(r)+')',status='measured: boundary height and fore-aft position from calibrated lateral fitting views; lateral position from the Stage 15 cover surface at that height (surface-dependent)',
 stations=[dict(y=round(y,3),x=round(x,4),z=round(z,4),points=int(n),x_iqr=round(q,4)) for y,x,z,n,q in sm])
(D/'fit/shoulder-profile.json').write_text(json.dumps(out,indent=1));print(json.dumps(out['stations']))

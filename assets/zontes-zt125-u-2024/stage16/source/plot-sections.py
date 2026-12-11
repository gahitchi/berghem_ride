"""Plot Stage 15 vs Stage 16 upper-body sections with the measured shoulder boundary points (fitting views)."""
import json,sys,numpy as np
from pathlib import Path
import matplotlib;matplotlib.use('Agg');import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
D=Path(__file__).resolve().parents[1];new=sys.argv[1] if len(sys.argv)>1 else 'uppertank'
A=json.loads((D/'fit/sections-stage15.json').read_text());B=json.loads((D/f'fit/sections-{new}.json').read_text())
sh=json.loads((D/'fit/tank-shoulder.json').read_text());pts=np.array([q['point'] for v in sh.values() for q in v['points']])
out=D/'comparison/sections';out.mkdir(parents=True,exist_ok=True)
def draw(ax,sec,ix,iy,col,lw,lab):
    segs=[[(a[ix],a[iy]),(b[ix],b[iy])] for s in sec.values() for a,b in s]
    if segs:ax.add_collection(LineCollection(segs,colors=col,linewidths=lw,label=lab))
st=list(A['transverse']);fig,axs=plt.subplots(3,4,figsize=(16,11))
for ax,y in zip(axs.flat,st):
    draw(ax,A['transverse'][y],0,2,'#9a9a9a',1.6,'Stage 15');draw(ax,B['transverse'][y],0,2,'#1f5fa8',.9,'Stage 16 '+new)
    m=pts[abs(pts[:,1]-float(y))<.01]
    if len(m):ax.plot(np.r_[m[:,0]],m[:,2],'.',color='#d1372b',ms=3,label='measured dark/blue boundary')
    ax.set_title(f'y = {float(y):+.3f} m');ax.set_xlim(-.2,.2);ax.set_ylim(.70,1.0);ax.set_aspect('equal');ax.grid(alpha=.3)
axs.flat[0].legend(fontsize=7,loc='lower center')
fig.suptitle('Transverse upper-body sections (x left +, z up; metres). Boundary points: calibrated fitting views, lateral position on Stage 15 surface');fig.tight_layout();fig.savefig(out/f'transverse-{new}.png',dpi=90)
fig,ax=plt.subplots(figsize=(16,5))
draw(ax,A['longitudinal']['0'],1,2,'#9a9a9a',1.6,'Stage 15');draw(ax,B['longitudinal']['0'],1,2,'#1f5fa8',.9,'Stage 16 '+new)
ax.set_xlim(-1.05,.15);ax.set_ylim(.7,1.05);ax.set_aspect('equal');ax.grid(alpha=.3);ax.legend();ax.set_title('Longitudinal centre-plane section x = 0 (y forward to the left, metres)')
ax.invert_xaxis();fig.tight_layout();fig.savefig(out/f'longitudinal-{new}.png',dpi=90);print('ok')

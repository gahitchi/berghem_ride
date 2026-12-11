"""Stage 15 milestone summary: whole-bike IoU by role and withheld component outlines for Stage 14, the Codex
checkpoint and each Stage 15 sub-stage; private withheld plate (photo | Stage 14 | Stage 15 | Stage 15 differences)."""
import json,sys
from pathlib import Path
from PIL import Image,ImageDraw
D=Path(__file__).resolve().parents[1];Q=D.parent/'studio-refinement'
labels=['control-stage14','checkpoint','castings','lighting','pillion','exhaust','stage15']
rows={}
for l in labels:
    s=json.loads((D/'comparison'/l/'scores.json').read_text());c=json.loads((D/'comparison'/l/'components.json').read_text())
    rows[l]=dict(summary={k:round(v['mean_iou'],4) for k,v in s['summary'].items()},components={f:{p:round(v,3) for p,v in d.items()} for f,d in c.items()},
                 frames={k:round(v['iou'],4) for k,v in s['frames'].items()})
a,b=rows['control-stage14']['frames'],rows['stage15']['frames']
rows['stage15_vs_stage14']=dict(improved=sum(b[k]>a[k] for k in a),worse=[k for k in a if b[k]<a[k]])
(D/'comparison/summary.json').write_text(json.dumps(rows,indent=1))
HOLD=[3,8,14,18,23,27,32,36]
def onwhite(p):
    im=Image.open(p).convert('RGBA');w=Image.new('RGB',im.size,'white');w.paste(im,mask=im.getchannel('A'));return w
w,h=316,210;sheet=Image.new('RGB',(4*w+20,40+len(HOLD)*(h+26)),(246,247,247));d=ImageDraw.Draw(sheet)
for k,t in enumerate(['Studio photograph (withheld)','Stage 14','Stage 15','Stage 15 silhouette differences']):d.text((10+k*w,14),t,fill='#182d36')
for j,i in enumerate(HOLD):
    ims=[Image.open(Q/'local/rotation'/f'{i:02}.webp').convert('RGB'),onwhite(Q/'comparison/final-38/renders'/f'{i:02}.png'),onwhite(D/'comparison/stage15/renders'/f'{i:02}.png')]
    import numpy as np
    sys.path.insert(0,str(Q/'source'))
    y=36+j*(h+26)
    for k,im in enumerate(ims):sheet.paste(im.resize((w-3,h),Image.Resampling.LANCZOS),(10+w*k,y))
    ov=D/'comparison/stage15'/f'{i:02}.jpg'
    if ov.exists():sheet.paste(Image.open(ov).resize((w-3,h),Image.Resampling.LANCZOS),(10+3*w,y))
    d.text((10,y+h+3),f'Frame {i:02} withheld   whole-bike IoU  Stage 14 {a[str(i)]:.3f} -> Stage 15 {b[str(i)]:.3f}   cyan missing, pink excess',fill='#203742')
sheet.save(D/'comparison/withheld.jpg',quality=90)
print(json.dumps({l:rows[l]['summary'] for l in labels},indent=1));print(rows['stage15_vs_stage14'])
print(json.dumps({l:rows[l]['components'] for l in ('control-stage14','checkpoint','stage15')},indent=1))

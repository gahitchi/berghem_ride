"""Silhouette error overlay crops for a model folder. usage: overlay.py OUT MODEL_FOLDER FRAME:l,t,r,b [FRAME:box ...]
cyan = photo foreground missing in model, pink = model excess, yellow outline = named part prefix (optional --part PREFIX)."""
import sys
from pathlib import Path
D=Path(__file__).resolve().parents[1];Q=D.parent/'studio-refinement';sys.path.insert(0,str(Q/'source'))
from measure import *
args=sys.argv[1:];part=None
if '--part' in args:k=args.index('--part');part=tuple(args[k+1].split('|'));args=args[:k]+args[k+2:]
out,folder,specs=args[0],Path(args[1]).resolve(),args[2:]
m=model(folder);tiles=[]
for spec in specs:
    i,box=spec.split(':');i=int(i)
    o=raster(m,i)
    if box=='auto':
        sel=np.array([False]+[n.startswith(part) for n in m[-1][1:]])[o];yy,xx=np.nonzero(sel);g=40
        box=(xx.min()-g,yy.min()-g,xx.max()+g,yy.max()+g)
    else:box=tuple(map(int,box.split(',')))
    r=o>0;mk=np.array(Image.open(F/f'mask-{i:02}.png')).astype(bool)
    a=(np.array(source(i))*.65+255*.35).astype('uint8');a[mk&~r]=[0,170,215];a[r&~mk]=[235,40,90]
    if part:
        sel=np.array([False]+[n.startswith(part) for n in m[-1][1:]])[o];edge=sel&~ndi.binary_erosion(sel);a[edge]=[255,200,0]
    t=Image.fromarray(a).crop(box);s=min(3,500/t.height);tiles.append(t.resize((round(t.width*s),round(t.height*s))))
W=sum(t.width for t in tiles);sheet=Image.new('RGB',(W,max(t.height for t in tiles)),'white');x=0
for t in tiles:sheet.paste(t,(x,0));x+=t.width
sheet.save(out)

"""Draw projected fork-tube outlines (axis +/- radius, both legs) over enlarged photo crops.
usage: python3 -I fork-lines.py OUT.jpg AXES.json FRAME:l,t,r,b [...]
AXES.json: {"legs":[{"x":..,"top":[y,z],"bottom":[y,z],"segments":[[z0,z1,diameter,colour],...]}]}"""
import sys,json
from pathlib import Path
D=Path(__file__).resolve().parents[1];Q=D.parent/'studio-refinement';sys.path.insert(0,str(Q/'source'))
from measure import *
from PIL import ImageDraw
out=sys.argv[1];spec=json.loads(Path(sys.argv[2]).read_text());tiles=[]
for arg in sys.argv[3:]:
    i,box=arg.split(':');i=int(i);box=tuple(map(int,box.split(',')));c=readcam(i)
    s=min(4,900/(box[3]-box[1]));im=source(i).crop(box);im=im.resize((round(im.width*s),round(im.height*s)));d=ImageDraw.Draw(im)
    for leg in spec['legs']:
        x=leg['x'];(y0,z0),(y1,z1)=leg['top'],leg['bottom'];a=np.array([x,y0,z0]);b=np.array([x,y1,z1]);u=(a-b)/np.linalg.norm(a-b)
        n=np.cross(u,[1,0,0]);n/=np.linalg.norm(n)
        for za,zb,dia,col in leg['segments']:
            for sgn in (-1,1):
                P=[b+u*(z-b[2])/u[2]+sgn*n*dia/2 for z in (za,zb)];q=project(np.array(P),c)
                d.line([((q[k,0]-box[0])*s,(q[k,1]-box[1])*s) for k in (0,1)],fill=col,width=2)
    d.text((6,6),f'frame {i}',fill='red');tiles.append(im)
W=sum(t.width for t in tiles)+10*len(tiles);sheet=Image.new('RGB',(W,max(t.height for t in tiles)),'white');x=0
for t in tiles:sheet.paste(t,(x,0));x+=t.width+10
sheet.save(out,quality=90)

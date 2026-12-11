"""Gridded crop for manual landmark reading. usage: grid.py IMAGE OUT l,t,r,b STEP [scale]
Labels are full-resolution source pixel coordinates."""
import sys
from PIL import Image,ImageDraw
im=Image.open(sys.argv[1]).convert('RGB');l,t,r,b=map(int,sys.argv[3].split(','));step=int(sys.argv[4]);s=float(sys.argv[5]) if len(sys.argv)>5 else 1
c=im.crop((l,t,r,b));c=c.resize((round(c.width*s),round(c.height*s)));d=ImageDraw.Draw(c)
for x in range((l//step+1)*step,r,step):
    X=(x-l)*s;d.line([(X,0),(X,c.height)],fill=(255,0,0) if x%(step*5)==0 else (255,160,160),width=1);d.text((X+2,2),str(x),fill='red')
for y in range((t//step+1)*step,b,step):
    Y=(y-t)*s;d.line([(0,Y),(c.width,Y)],fill=(0,0,255) if y%(step*5)==0 else (160,160,255),width=1);d.text((2,Y+2),str(y),fill='blue')
c.save(sys.argv[2],quality=90)

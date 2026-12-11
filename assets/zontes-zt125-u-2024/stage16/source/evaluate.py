"""Stage 15 evaluation: reuse the archived Stage 14 rasterizer, masks, cameras and frozen withheld
outlines without writing into the immutable Stage 14 folder.

usage: python3 -I evaluate.py LABEL GLB_FOLDER [--overlays]
Writes stage15/comparison/LABEL/{scores.json,components.json,overhangs.json[,NN.jpg]}.
Whole-bike IoU: all 38 frames (fit / withheld / alternate exposure roles from the Stage 14 camera file).
Component IoU: the Stage 14 human outlines on withheld frames 23 and 36 (traced after the Stage 14 freeze),
plus Codex Stage 15 outlines on fitting frames where present (reported as fitting, never as withheld).
"""
import sys,json
from pathlib import Path
D=Path(__file__).resolve().parents[1];Q=D.parent/'studio-refinement'
sys.path.insert(0,str(Q/'source'))
from measure import *          # model, raster, readcam, project, source, F, CAM, train, HOLD, frames
from PIL import ImageDraw
OUT_ROOT=D/'comparison'
outlines=json.loads((Q/'comparison/withheld-components/human-outlines.json').read_text())
MATCH={k:tuple(v) for k,v in outlines['mesh_prefixes'].items()}
# Additional Stage 15 component groups (prefix match on serialized node names).
MATCH.update({
 'Mirrors':('Angular mirror housing','Reflective mirror face','Mirror stem','Mirror head ball socket'),
})
def component_masks(i):
    """Withheld human outlines, drawn at 800 px and scaled to the 1200 px raster."""
    s=1200/outlines['drawing_width_px'];res={}
    for part,poly in outlines['traces'].get(str(i),{}).items():
        ref=Image.new('1',(1200,800));ImageDraw.Draw(ref).polygon([(round(s*x),round(s*y)) for x,y in poly],fill=1)
        res[part]=np.asarray(ref,bool)
    return res
def evaluate(label,folder,overlays=False):
    out=OUT_ROOT/label;out.mkdir(parents=True,exist_ok=True)
    m=model(folder);names=m[-1];stats={};comp={}
    counts=np.zeros(len(names),int);den=np.zeros_like(counts)
    for i in frames:
        o=raster(m,i);r=o>0;mk=np.array(Image.open(F/f'mask-{i:02}.png')).astype(bool)
        stats[i]=dict(iou=float((r&mk).sum()/(r|mk).sum()),extra=int((r&~mk).sum()),missing=int((mk&~r).sum()),role=CAM['views'][str(i)]['role'])
        if i in train:
            counts+=np.bincount(o[~mk],minlength=len(counts));den+=np.bincount(o.ravel(),minlength=len(counts))
        for part,ref in component_masks(i).items():
            pred=np.array([False]+[n.startswith(MATCH[part]) for n in names[1:]])[o]
            comp.setdefault(str(i),{})[part]=float((ref&pred).sum()/(ref|pred).sum())
        if overlays:
            photo=np.array(source(i));a=(photo*.73+255*.27).astype('uint8')
            for area,col in [(mk&~r,[0,162,210]),(r&~mk,[231,38,86])]:a[area]=a[area]*.32+np.array(col)*.68
            Image.fromarray(a).save(out/f'{i:02}.jpg',quality=90)
    summary={}
    for role in ['fit','withheld','alternate exposure','all']:
        v=[s['iou'] for s in stats.values() if role=='all' or s['role']==role]
        summary[role]=dict(frames=len(v),mean_iou=float(np.mean(v)))
    (out/'scores.json').write_text(json.dumps(dict(summary=summary,frames=stats),indent=2))
    (out/'components.json').write_text(json.dumps(comp,indent=2))
    (out/'overhangs.json').write_text(json.dumps(sorted([dict(name=n,outside_px=int(c),visible_px=int(t)) for n,c,t in zip(names[1:],counts[1:],den[1:])],key=lambda v:-v['outside_px'])[:80],indent=2))
    return summary,comp
if __name__=='__main__':
    s,c=evaluate(sys.argv[1],Path(sys.argv[2]).resolve(),'--overlays' in sys.argv)
    print(json.dumps(dict(summary=s,components=c),indent=1))

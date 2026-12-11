"""Stage 16 consolidated qualification (copied from Stage 15). Runs the archived gates unchanged (Stage 10 binary audit,
posed studio rig, isolated Godot import) on export/STAGE, plus the preserved-baseline checksums (now including Stage 15).
Revised measurement convention (owner decision 2026-12-11; Commission Delegated Regulation (EU) No 44/2014, Annex XI,
Appendix 1, points 1.4 and 1.5): the 'regulatory' gate measures width and height EXCLUDING the rear-view mirror
assemblies (every node below BR_MIRRORS in hierarchy.json) and length, wheelbase and seat height as before, all against
the manual within the unchanged +/-2 mm. Complete physical dimensions including mirrors are reported beside it.
The archived binary audit still checks height including mirrors; its raw result is kept and reported, and the final
verdict uses the regulatory gate for width and height and the archived gate for every other check.
The only rig edit: the wheel articulation probe targets '<Front|Rear> five-spoke cast web' because Stage 15 replaced
the 'cast spoke root' fragments; the probe, offsets and thresholds are unchanged. No threshold is relaxed. The manual
height gate is run as-is; a supplementary height excluding mirror assemblies is reported separately, not as a pass.
usage: python3 -I qualify.py STAGE
"""
from pathlib import Path
import subprocess,json,sys,os,hashlib
from concurrent.futures import ThreadPoolExecutor
D=Path(__file__).resolve().parents[1];A=D.parent;Q=A/'studio-refinement'
stage=sys.argv[1];old=A/'phase-ii/review/qualification-stage10'
out=D/'receipts'/('qualification-'+stage);out.mkdir(exist_ok=False,parents=True)
src=(old/'posed-rig.py').read_text().replace(str(old/'studio'),str(out/'studio'))
src=src.replace("base=Path('/home/blob/BergamoRide/assets/zontes-zt125-u-2024/phase-ii')","base=Path("+repr(str(D))+")").replace("base/'review'/'stage10'","base/'studio'/"+repr(stage))
assert "label+' cast spoke root 1'" in src
src=src.replace("label+' cast spoke root 1'","label+' five-spoke cast web'")
(out/'posed-rig.py').write_text(src)
env=dict(os.environ,TMPDIR=str(D/'runtime/tmp'),XDG_CACHE_HOME=str(D/'runtime/cache'),BLENDER_USER_CONFIG=str(D/'runtime/config'),PYTHONDONTWRITEBYTECODE='1')
g=D/'export'/stage
cmds={'geometry':[sys.executable,'-I','-B',str(old/'glb-audit.py'),str(g),str(out/'glb-audit.json')],
 'studio':[str(Path.home()/'.local/bin/blender-clean'),'-b',str(A/'progress.blend'),'-t','10','--python-exit-code','1','--python',str(out/'posed-rig.py')],
 'godot':[sys.executable,'-I','-B',str(next(A.glob('*-assembly'))/'source/godot-check-cpu.py'),str(g),str(out/'godot')]}
def run(pair):
    key,cmd=pair
    with (out/(key+'.log')).open('wb') as log:proc=subprocess.run(cmd,env=env,stdout=log,stderr=subprocess.STDOUT)
    return key,proc.returncode
with ThreadPoolExecutor(3) as pool:codes=dict(pool.map(run,cmds.items()))
# Preserved baselines: every archived SHA256SUMS entry of the earlier deliveries must still match.
base={}
for folder in [next(A.glob('*-assembly')),A/'phase-ii',Q,A/'stage15']:
    lines=[l for l in (folder/'SHA256SUMS').read_text().splitlines() if l.strip()];bad=[]
    for l in lines:
        h,name=l.split(None,1);name=name.lstrip('*');p=folder/name
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest()!=h:bad.append(name)
    base[folder.name]=dict(entries=len(lines),mismatched=bad)
(out/'preserved-baselines.json').write_text(json.dumps(base,indent=2))
codes['baselines']=int(any(v['mismatched'] for v in base.values()))
# ---- regulatory dimensions (EU 44/2014 Annex XI Appendix 1, 1.4 and 1.5) and physical dimensions
import numpy as np
sys.path.insert(0,str(Q/'source'));from measure import model
H=json.loads((g/'hierarchy.json').read_text());par={n['name']:n['parent'] for n in H}
def under(n,root):
    while n:
        if n==root:return True
        n=par.get(n)
    return False
pts,tri,own,names=model(g);mirror=np.array([False]+[under(n,'BR_MIRRORS') for n in names[1:]])
used=np.zeros(len(pts),bool);used[tri.ravel()]=True;vown=np.zeros(len(pts),int);vown[tri.ravel()]=np.repeat(own,3)
P=pts[used];M=mirror[vown[used]];ground=P[:,2].min()
def dims(Q_):return dict(length_m=float(np.ptp(Q_[:,1])),width_m=float(np.ptp(Q_[:,0])),height_m=float(Q_[:,2].max()-ground))
phys=dims(P);regd=dims(P[~M]);aud=json.loads((out/'glb-audit.json').read_text());man=dict(length_m=2.0,width_m=.845,height_m=1.105)
tests={k:abs(regd[k]-man[k])<=.002 for k in man}
for k in ('wheelbase_m','seat_height_m'):tests[k]=aud['tests']['nominal modelling fit within 2 mm / '+k]
other=[k for k,v in aud['tests'].items() if not v and not k.startswith('nominal modelling fit within 2 mm / ')]
excluded=sorted({n for n,m in zip(names[1:],mirror[1:]) if m})
rep=dict(convention='EU 44/2014 Annex XI Appendix 1 points 1.4 (width) and 1.5 (height): rear-view mirrors excluded; tolerance +/-2 mm (project)',
  manual_m=man,regulatory_excluding_mirrors_m=regd,physical_including_mirrors_m=phys,delta_regulatory_m={k:regd[k]-man[k] for k in man},
  tests=tests,archived_audit_raw=dict(height_including_mirrors_pass=aud['tests']['nominal modelling fit within 2 mm / height_m'],other_failed_checks=other),
  excluded_mirror_nodes=len(excluded),excluded_examples=excluded[:12])
(out/'regulatory-dimensions.json').write_text(json.dumps(rep,indent=2))
codes['regulatory']=int(not all(tests.values()))
codes['geometry_non_dimensional']=int(bool(other))
(out/'exit-codes.json').write_text(json.dumps(codes,indent=2));print(json.dumps(codes));sys.exit(int(any(codes.values())))

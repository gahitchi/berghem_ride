"""Assembly validation report from a contact graph (contact-graph.py) + model dump + assembly graph spec.

usage: assembly-validate.py CONTACTS.json MODEL.npz GRAPH.json OUT.json
Checks
 1 connectivity   BFS from the anchor assembly over physical contacts (gap <= contact_mm, or intersecting).
                  Parenting is ignored. Unreached objects = floating, unless exempted (reason required).
 2 gaps           floating objects: nearest distance to the anchored set (from the contact graph, else '> near').
 3 intersections  intersecting pairs across assemblies, minus declared joints / allowed classes (fasteners,
                  same-assembly overlaps); reported as unexpected with triangle-overlap counts.
 4 joints         declared joints: axis alignment between model frames and hardpoints (deg, mm).
 5 symmetry       ' L'/' R' (and 'left'/'right') named pairs: mirrored bbox mismatch (mm).
Severity: critical (major system floating / joint off), major, minor (fasteners/trim within 4 mm)."""
import sys, json, re, numpy as np
from collections import defaultdict, deque
C = json.load(open(sys.argv[1])); M = json.load(open(sys.argv[2].replace('.npz', '.json'))); G = json.load(open(sys.argv[3])); out = sys.argv[4]
O = C['objects']; par = M['parents']; mw = {k: np.array(v) for k, v in M['matrix_world'].items()}
cmm = G.get('contact_mm', 1.0) / 1000

def chain(n):
    c = []; x = n
    while x: c.append(x); x = par.get(x)
    return c
def assembly(n):
    ch = chain(n)
    for a in G['assemblies']:                                   # first matching declared assembly root in chain
        if a['root'] in ch: return a['name']
    return 'UNASSIGNED'
asm = {n: assembly(n) for n in O}
FAST = re.compile(G.get('fastener_regex', r'(head|washer|bolt|screw|nut|stud|rivet|fixing)'), re.I)
adj = defaultdict(list); inter = []
for a, b, ov, d in C['pairs']:
    if ov or d <= cmm: adj[a].append(b); adj[b].append(a)
    if ov: inter.append((a, b, ov))
anchor = [n for n in O if asm[n] == G['anchor']]
seen = set(anchor); q = deque(anchor)
while q:
    x = q.popleft()
    for y in adj[x]:
        if y not in seen: seen.add(y); q.append(y)
exempt = G.get('exempt', {})
def exempted(n):
    for pat, why in exempt.items():
        if re.search(pat, n): return why
    return None
# nearest anchored distance for floating objects
near = {}
for a, b, ov, d in C['pairs']:
    for x, y in ((a, b), (b, a)):
        if x not in seen and y in seen: near[x] = min(near.get(x, 9), 0.0 if ov else d)
floating = []
for n in O:
    if n in seen: continue
    why = exempted(n); gap = near.get(n)
    sev = 'exempt' if why else ('minor' if FAST.search(n) and gap is not None and gap <= 0.004 else ('major' if FAST.search(n) else 'critical' if asm[n] in G.get('critical_assemblies', []) else 'major'))
    floating.append(dict(object=n, assembly=asm[n], gap_mm=None if gap is None else round(gap * 1000, 1), severity=sev, exemption=why))
# group floating islands (connected among themselves)
fl = {f['object'] for f in floating if f['severity'] != 'exempt'}; islands = []; done = set()
for n in fl:
    if n in done: continue
    comp = []; q = deque([n]); done.add(n)
    while q:
        x = q.popleft(); comp.append(x)
        for y in adj[x]:
            if y in fl and y not in done: done.add(y); q.append(y)
    gaps = [near[x] for x in comp if x in near]
    islands.append(dict(size=len(comp), assembly=asm[comp[0]], gap_mm=round(min(gaps) * 1000, 1) if gaps else None, members=sorted(comp)[:12]))
islands.sort(key=lambda i: -i['size'])
# unexpected intersections
allowed_pairs = [tuple(p) for p in G.get('allowed_intersections', [])]
def allowed(a, b):
    if asm[a] == asm[b]: return 'same assembly'
    if FAST.search(a) or FAST.search(b): return 'fastener'
    for pa, pb in allowed_pairs:
        if (re.search(pa, a) and re.search(pb, b)) or (re.search(pa, b) and re.search(pb, a)): return 'declared'
    return None
unexp = sorted([dict(a=a, b=b, asm=[asm[a], asm[b]], tri_pairs=ov) for a, b, ov in inter if not allowed(a, b)], key=lambda r: -r['tri_pairs'])
# joints
def frame_axis(name, ax):
    m = mw[name]; return m[:3, 3], m[:3, 'xyz'.index(ax)] / np.linalg.norm(m[:3, 'xyz'.index(ax)])
H = json.load(open(G['hardpoints']))['points']; joints = []
for J in G.get('joints', []):
    p, a = frame_axis(J['frame'], J['frame_axis']); hp = H[J['hardpoint']]
    hp0 = np.array(hp.get('p', hp.get('p0'))); hax = np.array(hp.get('axis', hp.get('dir'))); hax = hax / np.linalg.norm(hax)
    ang = np.degrees(np.arccos(min(1, abs(a @ hax)))); off = np.linalg.norm(np.cross(p - hp0, hax))
    ok = ang <= J.get('tol_deg', 1.0) and off <= J.get('tol_mm', 3) / 1000
    joints.append(dict(joint=J['name'], angle_deg=round(float(ang), 2), offset_mm=round(float(off) * 1000, 1), ok=bool(ok), severity=None if ok else 'critical'))
# symmetry
sym = []
names = set(O)
for n in O:
    m_ = re.match(r'(.*?)( L|left)(\.\d+)?$', n)
    if not m_: continue
    r = n.replace(' L', ' R', 1) if m_.group(2) == ' L' else n.replace('left', 'right', 1)
    if r not in names: continue
    lo, hi = np.array(O[n]['lo']), np.array(O[n]['hi']); lo2, hi2 = np.array(O[r]['lo']), np.array(O[r]['hi'])
    mlo, mhi = np.array([-hi2[0], lo2[1], lo2[2]]), np.array([-lo2[0], hi2[1], hi2[2]])
    dev = max(np.abs(lo - mlo).max(), np.abs(hi - mhi).max())
    if dev > G.get('symmetry_tol_mm', 3) / 1000: sym.append(dict(left=n, right=r, bbox_dev_mm=round(float(dev) * 1000, 1)))
sym.sort(key=lambda s: -s['bbox_dev_mm'])
unassigned = [n for n in O if asm[n] == 'UNASSIGNED']
summary = dict(objects=len(O), anchored=len(seen), floating_critical=sum(f['severity'] == 'critical' for f in floating),
               floating_major=sum(f['severity'] == 'major' for f in floating), floating_minor=sum(f['severity'] == 'minor' for f in floating),
               exempt=sum(f['severity'] == 'exempt' for f in floating), islands=len(islands), unexpected_intersections=len(unexp),
               joints_failed=sum(not j['ok'] for j in joints), symmetry_deviations=len(sym), unassigned=len(unassigned))
summary['structural_pass'] = summary['floating_critical'] == 0 and summary['floating_major'] == 0 and summary['joints_failed'] == 0 and summary['unassigned'] == 0
json.dump(dict(summary=summary, islands=islands, floating=floating, unexpected_intersections=unexp[:200], joints=joints, symmetry=sym[:100],
               unassigned=unassigned, by_assembly={a['name']: sum(asm[n] == a['name'] for n in O) for a in G['assemblies']}), open(out, 'w'), indent=1)
print(json.dumps(summary))
for i in islands[:25]: print(f"  island {i['size']:3d} {i['assembly']:22s} gap {i['gap_mm']}  {i['members'][:4]}")
for j in joints: print('  joint', j)
print('  top unexpected intersections:'); [print('   ', u['tri_pairs'], u['a'], '<->', u['b']) for u in unexp[:15]]

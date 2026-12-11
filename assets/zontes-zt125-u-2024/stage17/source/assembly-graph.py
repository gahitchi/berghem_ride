"""Machine-readable mechanical assembly graph, generated from geometry (not from parenting).
usage: assembly-graph.py CONTACTS.json MODEL.json GRAPH_SPEC.json FRAME_SPEC.json VALIDATION.json MOTION.json OUT.json
Per component: id, assembly, parent assembly, attachments (physical contacts outside its assembly: partner, gap mm,
partner assembly), connection type (declared interface between the two assemblies, else 'rigid within assembly' /
'seated contact'), shared coordinate system (world; assembly frame object), movement axes (assembly motion),
evidence + confidence (parametric part spec > assembly evidence)."""
import sys, json, re
from collections import defaultdict
C, Mm, G, FS, V, MO = (json.load(open(p)) for p in sys.argv[1:7]); out = sys.argv[7]
par = Mm['parents']
def chain(n):
    c = []; x = n
    while x: c.append(x); x = par.get(x)
    return c
asm = {}
for n in C['objects']:
    ch = chain(n); asm[n] = next((a['name'] for a in G['assemblies'] if a['root'] in ch), 'UNASSIGNED')
A = {a['name']: a for a in G['assemblies']}
iface = {}
for I in G['interfaces']: iface[(I['a'], I['b'])] = I; iface[(I['b'], I['a'])] = I
spec = {}
for g in FS['groups']:
    for p in g['parts']:
        for suf in ([' L', ' R'] if p.get('mirror') else ['']):
            spec[p['name'] + suf] = dict(group=g['empty'], evidence=p.get('evidence') or p.get('m2') or p.get('m3') or g['empty'], confidence='parametric (' + ('provisional' if 'provisional' in json.dumps(p).lower() else 'hardpoint-driven') + ')')
adj = defaultdict(list)
for a, b, ov, d in C['pairs']:
    if ov or d <= 0.001: adj[a].append((b, 0.0 if ov else d)); adj[b].append((a, 0.0 if ov else d))
comps = []
for n in sorted(C['objects']):
    a = asm[n]; att = [dict(partner=b, partner_assembly=asm[b], gap_mm=round(d * 1000, 2), connection=(iface.get((a, asm[b])) or {}).get('type', 'seated contact'))
                       for b, d in adj[n] if asm[b] != a]
    s = spec.get(n)
    comps.append(dict(id=n, assembly=a, parent_assembly=A.get(a, {}).get('parent'), frame=A.get(a, {}).get('root'),
                      coordinate_system='world (+X left, -Y forward, +Z up, metres); assembly frame = ' + str(A.get(a, {}).get('root')),
                      movement=A.get(a, {}).get('motion', 'rigid with parent assembly'), attachments=att[:12], n_internal_contacts=sum(asm[b] == a for b, d in adj[n]),
                      evidence=s['evidence'] if s else A.get(a, {}).get('evidence'), confidence=s['confidence'] if s else A.get(a, {}).get('confidence')))
res = dict(summary=dict(components=len(comps), assemblies=len(G['assemblies']), with_external_attachment=sum(bool(c['attachments']) for c in comps),
                        validation=V['summary'], motion={t['name']: dict(free=t['free_range'], requirement=t.get('requirement')) for t in MO['tests']},
                        shock=MO.get('shock', {}).get('rest_eye_to_eye_mm'), chain_line=MO.get('chain_line')),
           assemblies=G['assemblies'], interfaces=G['interfaces'], components=comps)
json.dump(res, open(out, 'w'), indent=1); print(json.dumps(res['summary'])[:800])

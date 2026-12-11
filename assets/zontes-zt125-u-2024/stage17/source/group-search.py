"""Rigid translation search for a bilateral part group: symmetric outward dx (+X side +dx, -X side -dx), dy, dz.
Pixel XOR in the group's ROI over end-on and side fit views (HOLD excluded). Coordinate descent on a grid.
usage: group-search.py MODEL.npz OUT.json PREFIX [PREFIX...] [--range m] [--step m] [--frames 1,2,...]"""
import sys, json, numpy as np, pathlib, itertools
from PIL import Image
here = pathlib.Path(__file__).parent
src = (here / 'valencia-diff.py').read_text().split('m = load_model(sys.argv[1])')[0]
g = {'__file__': str(here / 'valencia-diff.py')}; exec(compile(src, 'vd', 'exec'), g)
from common import load_model
a = sys.argv[1:]; opt = {}
for k in ('--range', '--step', '--frames'):
    if k in a: i = a.index(k); opt[k] = a[i + 1]; del a[i:i + 2]
model, out, prefixes = a[0], a[1], a[2:]
rng = float(opt.get('--range', 0.03)); st = float(opt.get('--step', 0.005))
FR = [int(x) for x in opt.get('--frames', '1,2,19,20,4,17,5,24,9,10,12,28,29,30,31').split(',')]
m = load_model(model); n = m['names']
def subtree(prefs):
    out = set()
    for s in n:
        x = s
        while x:
            if x.startswith(tuple(prefs)): out.add(s); break
            x = m['parents'].get(x)
    return out
grp = subtree(prefixes); k = [i for i, s in enumerate(n) if s in grp]; vs = np.unique(m['F'][np.isin(m['owner'], k)])
lo3, hi3 = m['V'][vs].min(0) - 0.15, m['V'][vs].max(0) + 0.15
keepT = np.all((m['V'][m['F']].max(1) > lo3) & (m['V'][m['F']].min(1) < hi3), 1); m['F'] = m['F'][keepT]; m['owner'] = m['owner'][keepT]
V0 = m['V'].copy(); sgn = np.sign(V0[vs, 0])
print('group', len(grp), 'objects', len(vs), 'verts; bbox', V0[vs].min(0).round(3), V0[vs].max(0).round(3))
masks = {i: np.array(Image.open(g['SR'] / f'fit/mask-{i:02}.png')).astype(bool) for i in FR}
roi = {}
for i in FR:
    R, C, f, c = g['cam'](i); q = (V0[vs] - C) @ R.T; uv = q[:, :2] / -q[:, 2:] * [f, -f] + c
    lo = np.maximum(uv.min(0) - 25, 0).astype(int); hi = np.minimum(uv.max(0) + 25, [1199, 799]).astype(int)
    roi[i] = (slice(lo[1], hi[1]), slice(lo[0], hi[0]))
cache = {}
def score(dx, dy, dz, per=False):
    key = (round(dx, 5), round(dy, 5), round(dz, 5))
    if key not in cache:
        V = V0.copy(); V[vs] += np.c_[sgn * dx, np.full(len(vs), dy), np.full(len(vs), dz)]; m['V'] = V; d = {}
        for i in FR:
            r = g['raster'](m, i) >= 0; s = roi[i]; d[i] = int((r[s] ^ masks[i][s]).sum())
        cache[key] = d
    d = cache[key]; return (sum(d.values()), d) if per else sum(d.values())
grid = np.round(np.arange(-rng, rng + 1e-9, st), 5)
x = [0.0, 0.0, 0.0]; base = score(*x)
for it in range(3):
    for ax in range(3):
        best = min(grid, key=lambda v: score(*[v if j == ax else x[j] for j in range(3)])); x[ax] = float(best)
    print('iter', it, x, score(*x), flush=True)
b, d = score(*x, True); _, d0 = score(0, 0, 0, True)
edge = [abs(v) >= rng - 1e-9 for v in x]
print('best dx dy dz', x, b, 'base', base, f'{100 * (1 - b / base):.1f}% better', 'AT RANGE EDGE' if any(edge) else '')
json.dump(dict(prefixes=prefixes, frames=FR, base=base, best=dict(dx=x[0], dy=x[1], dz=x[2], xor=b), at_edge=edge,
               per_frame={i: [d0[i], d[i]] for i in FR}), open(out, 'w'), indent=1)

"""Cockpit pose search: bar-mounted group (bars, risers excluded, grips, levers, switchgear, mirrors) dz, dy and
symmetric bar droop (each half rolls about the world Y axis through the bar-clamp centre; +ve = ends down).
Pixel XOR in a cockpit ROI over end-on and side fit views (HOLD excluded).
usage: cockpit-search.py MODEL.npz PARAMS.json OUT.json"""
import sys, json, numpy as np, pathlib, itertools
from PIL import Image
here = pathlib.Path(__file__).parent
src = (here / 'valencia-diff.py').read_text().split('m = load_model(sys.argv[1])')[0]
g = {'__file__': str(here / 'valencia-diff.py')}; exec(compile(src, 'vd', 'exec'), g)
from common import load_model
m = load_model(sys.argv[1]); P = json.load(open(sys.argv[2])); n = m['names']
keepT = m['V'][m['F']].min(1)[:, 2] > 0.55; m['F'] = m['F'][keepT]; m['owner'] = m['owner'][keepT]; V0 = m['V'].copy()
def subtree_names(prefixes):
    out = set()
    for s in n:
        x = s
        while x:
            if x.startswith(tuple(prefixes)): out.add(s); break
            x = m['parents'].get(x)
    return out
grp = subtree_names([o for o in P['rotations'][0]['objects'] if o not in ('Handlebar riser', 'BR_INSTRUMENTS')])
k = [i for i, s in enumerate(n) if s in grp]; vs = np.unique(m['F'][np.isin(m['owner'], k)])
clamp = [i for i, s in enumerate(n) if s.startswith('Bar clamp')]
cc = m['V'][np.unique(m['F'][np.isin(m['owner'], clamp)])].mean(0) if clamp else m['V'][vs].mean(0)
print('group verts', len(vs), 'clamp centre', cc.round(3))
FR = [28, 29, 30, 31, 9, 10, 12, 1, 2, 19, 20, 4, 17]
masks = {i: np.array(Image.open(g['SR'] / f'fit/mask-{i:02}.png')).astype(bool) for i in FR}
roi = {}
for i in FR:
    R, C, f, c = g['cam'](i); a = (V0[vs] - C) @ R.T; uv = a[:, :2] / -a[:, 2:] * [f, -f] + c
    lo = np.maximum(uv.min(0) - 15, 0).astype(int); hi = np.minimum(uv.max(0) + 15, [1199, 799]).astype(int)
    roi[i] = (slice(lo[1], hi[1]), slice(lo[0], hi[0]))
def ry(t):
    t = np.radians(t); return np.array([[np.cos(t), 0, np.sin(t)], [0, 1, 0], [-np.sin(t), 0, np.cos(t)]])
L = V0[vs, 0] > 0
def score(dz, dy, droop, per=False):
    V = V0.copy(); X = V0[vs] - cc
    X[L] = X[L] @ ry(droop).T; X[~L] = X[~L] @ ry(-droop).T          # +droop: +X end goes down, -X end goes down
    V[vs] = X + cc + [0, dy, dz]; m['V'] = V; tot = 0; d = {}
    for i in FR:
        r = g['raster'](m, i) >= 0; s = roi[i]; d[i] = int((r[s] ^ masks[i][s]).sum()); tot += d[i]
    return (tot, d) if per else tot
b0, d0 = score(0, 0, 0, True); print('base', b0, d0, flush=True)
# check droop sign: with +droop, +X (left) end must move down
res = [(b0, 0., 0., 0.)]
for dz, droop in itertools.product(np.arange(-.015, .0051, .005), np.arange(-4, 4.1, 2)):
    res.append((score(dz, 0, droop), dz, 0., droop))
b = min(res); print('stage1', b, flush=True)
for dy in np.arange(-.015, .0151, .005): res.append((score(b[1], dy, b[3]), b[1], dy, b[3]))
b = min(res); print('stage2', b, flush=True)
for dz, dy, droop in itertools.product(b[1] + np.array([-.0025, 0, .0025]), b[2] + np.array([-.0025, 0, .0025]), b[3] + np.array([-1, 0, 1])):
    res.append((score(dz, dy, droop), dz, dy, droop))
b = min(res); bb, db = score(b[1], b[2], b[3], True)
print('final', b, f'{100 * (1 - b[0] / b0):.1f}% better'); print('per-frame', {i: (d0[i], db[i]) for i in FR})
json.dump(dict(clamp_centre=cc.tolist(), base=b0, best=dict(xor=b[0], dz=float(b[1]), dy=float(b[2]), droop_deg=float(b[3])),
               per_frame={i: [d0[i], db[i]] for i in FR}, frames=FR), open(sys.argv[3], 'w'), indent=1)

"""Pose search for the number-plate spar and its end group against Valencia masks (pixel XOR in a tail ROI).
Spar pitches about its root by a1; the end group follows the spar end and pitches by a2 about the spar end.
usage: tail-search.py MODEL.npz OUT.json"""
import sys, json, numpy as np, pathlib, itertools
from PIL import Image
here = pathlib.Path(__file__).parent
src = (here / 'valencia-diff.py').read_text().split('m = load_model(sys.argv[1])')[0]
g = {'__file__': str(here / 'valencia-diff.py')}; exec(compile(src, 'vd', 'exec'), g)
from common import load_model
m = load_model(sys.argv[1]); V0 = m['V'].copy(); n = m['names']
def verts(pred):
    k = np.array([i for i, s in enumerate(n) if pred(s)]); return np.unique(m['F'][np.isin(m['owner'], k)])
spar = verts(lambda s: s.startswith('Number plate carrier spar'))
endg = verts(lambda s: m['parents'].get(s) == 'Tail lamps and registration carrier' and s != 'Tail lamps and registration carrier')
P = V0[spar]; root = P[P[:, 1] < P[:, 1].min() + 0.01].mean(0); tip = P[P[:, 1] > P[:, 1].max() - 0.01].mean(0)
print('spar root', root.round(3), 'tip', tip.round(3), 'end-group verts', len(endg))
def rx(a, p):
    c, s = np.cos(np.radians(a)), np.sin(np.radians(a)); R = np.array([[1, 0, 0], [0, c, -s], [0, s, c]]); return lambda X: (X - p) @ R.T + p
FR = [1, 2, 19, 20, 21, 37, 38, 5, 24, 9, 10]
masks = {i: np.array(Image.open(g['SR'] / f'fit/mask-{i:02}.png')).astype(bool) for i in FR}
roi = {}
for i in FR:
    R, C, f, c = g['cam'](i); sel = (V0[:, 1] > 0.12) & (V0[:, 2] > 0.45); a = (V0[sel] - C) @ R.T
    uv = a[:, :2] / -a[:, 2:] * [f, -f] + c; lo = np.maximum(uv.min(0) - 40, 0).astype(int); hi = np.minimum(uv.max(0) + 40, [1199, 799]).astype(int)
    roi[i] = (slice(lo[1], hi[1]), slice(lo[0], hi[0]))
def score(a1, a2, dz):
    V = V0.copy(); T1 = rx(a1, root); V[spar] = T1(V0[spar]); t2 = T1(tip[None])[0]
    V[endg] = rx(a2, t2)(T1(V0[endg])) + [0, 0, dz]; m['V'] = V; tot = 0
    for i in FR:
        r = g['raster'](m, i) >= 0; s = roi[i]; tot += (r[s] ^ masks[i][s]).sum()
    return int(tot)
base = score(0, 0, 0); print('base', base, flush=True)
res = []
for a1, a2 in itertools.product(np.arange(-3, 3.1, 1.0), np.arange(-4, 20.1, 3)):
    res.append((score(a1, a2, 0), a1, a2)); 
best = min(res); print('coarse best', best, flush=True)
for a1, a2, dz in itertools.product(best[1] + np.array([-.5, 0, .5]), best[2] + np.array([-1.5, 0, 1.5]), [-0.01, 0, 0.01]):
    res.append((score(a1, a2, dz), a1, a2, dz))
best = min(res, key=lambda r: r[0]); print('fine best', best, 'vs base', base)
json.dump(dict(root=root.tolist(), tip=tip.tolist(), base=base, best=[float(x) for x in best], frames=FR), open(sys.argv[2], 'w'), indent=1)

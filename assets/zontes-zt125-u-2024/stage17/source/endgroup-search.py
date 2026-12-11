"""Pose search for the rear end group (indicators, bridge, illuminator, plate, reflector, fixings) on a fixed
measured holder, against the Valencia fit masks (pixel XOR in a tail ROI; HOLD frames excluded).
Stage 1: end group dy, dz. Stage 2: plate subset pitch about its top edge. Stage 3: local refine.
usage: endgroup-search.py MODEL.npz OUT.json"""
import sys, json, numpy as np, pathlib, itertools
from PIL import Image
here = pathlib.Path(__file__).parent
src = (here / 'valencia-diff.py').read_text().split('m = load_model(sys.argv[1])')[0]
g = {'__file__': str(here / 'valencia-diff.py')}; exec(compile(src, 'vd', 'exec'), g)
from common import load_model
m = load_model(sys.argv[1]); n = m['names']
# keep only the rear of the bike (silhouette union is what matters; everything else is constant)
keepT = m['V'][m['F']].max(1)[:, 1] > -0.15
m['F'] = m['F'][keepT]; m['owner'] = m['owner'][keepT]; V0 = m['V'].copy()
def verts(pred):
    k = np.array([i for i, s in enumerate(n) if pred(s)]); return np.unique(m['F'][np.isin(m['owner'], k)])
CAR = 'Tail lamps and registration carrier'
endg = verts(lambda s: m['parents'].get(s) == CAR and not s.startswith('Number plate holder'))
plate = verts(lambda s: s.startswith(('Blank plate', 'Registration plate fixing', 'Rear red reflector')))
pl = V0[plate]; hinge = np.array([0, pl[pl[:, 2] > pl[:, 2].max() - .01][:, 1].mean(), pl[:, 2].max()])
print('end-group verts', len(endg), 'plate verts', len(plate), 'plate hinge', hinge.round(3))
def rx(a, p):
    c, s = np.cos(np.radians(a)), np.sin(np.radians(a)); R = np.array([[1, 0, 0], [0, c, -s], [0, s, c]]); return (lambda X: (X - p) @ R.T + p)
FR = [1, 2, 19, 20, 21, 37, 38, 5, 24, 9, 10]
masks = {i: np.array(Image.open(g['SR'] / f'fit/mask-{i:02}.png')).astype(bool) for i in FR}
roi = {}
for i in FR:
    R, C, f, c = g['cam'](i); sel = (V0[:, 1] > 0.15) & (V0[:, 2] > 0.5) & (V0[:, 2] < 0.95); a = (V0[sel] - C) @ R.T
    uv = a[:, :2] / -a[:, 2:] * [f, -f] + c; lo = np.maximum(uv.min(0) - 30, 0).astype(int); hi = np.minimum(uv.max(0) + 30, [1199, 799]).astype(int)
    roi[i] = (slice(lo[1], hi[1]), slice(lo[0], hi[0]))
def score(dy, dz, ap):
    V = V0.copy(); V[plate] = rx(ap, hinge)(V0[plate]); V[endg] = V[endg] + [0, dy, dz]; m['V'] = V; tot = 0
    for i in FR:
        r = g['raster'](m, i) >= 0; s = roi[i]; tot += (r[s] ^ masks[i][s]).sum()
    return int(tot)
base = score(0, 0, 0); print('base', base, flush=True)
res = [(base, 0., 0., 0.)]
for dy, dz in itertools.product(np.arange(-.04, .0101, .005), np.arange(-.01, .0201, .005)):
    res.append((score(dy, dz, 0), dy, dz, 0.))
b = min(res); print('stage1', b, flush=True)
for ap in np.arange(-12, 12.1, 3):
    res.append((score(b[1], b[2], ap), b[1], b[2], ap))
b = min(res); print('stage2', b, flush=True)
for dy, dz, ap in itertools.product(b[1] + np.array([-.0025, 0, .0025]), b[2] + np.array([-.0025, 0, .0025]), b[3] + np.array([-1.5, 0, 1.5])):
    res.append((score(dy, dz, ap), dy, dz, ap))
b = min(res); print('final', b, 'vs base', base, f'({100 * (1 - b[0] / base):.1f}% better)')
json.dump(dict(hinge=hinge.tolist(), base=base, best=dict(xor=b[0], dy=float(b[1]), dz=float(b[2]), plate_pitch_deg=float(b[3])),
               frames=FR, note='plate pitch: +ve = rotation about +X at the top edge (bottom swings rearward)'), open(sys.argv[2], 'w'), indent=1)

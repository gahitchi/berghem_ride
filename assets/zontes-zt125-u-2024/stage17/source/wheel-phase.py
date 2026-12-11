"""Wheel spin phase vs the Valencia turntable views (bike rigid on a turntable: phase is one value per wheel).
Rotates each wheel subtree about the world X axis through its axle; pixel XOR in a wheel ROI over side-ish
fit views (HOLD excluded). Coarse 4 deg over 360, then 0.5 deg refine.
usage: wheel-phase.py MODEL.npz OUT.json"""
import sys, json, numpy as np, pathlib
from PIL import Image
here = pathlib.Path(__file__).parent
src = (here / 'valencia-diff.py').read_text().split('m = load_model(sys.argv[1])')[0]
g = {'__file__': str(here / 'valencia-diff.py')}; exec(compile(src, 'vd', 'exec'), g)
from common import load_model, under
m = load_model(sys.argv[1]); V0 = m['V'].copy()
FR = [1, 2, 4, 5, 17, 19, 20, 21, 37, 38]
masks = {i: np.array(Image.open(g['SR'] / f'fit/mask-{i:02}.png')).astype(bool) for i in FR}
out = {}
for W in ('BR_FRONT_WHEEL', 'BR_REAR_WHEEL'):
    names = set(under(m, W)); k = [i for i, n in enumerate(m['names']) if n in names]
    vs = np.unique(m['F'][np.isin(m['owner'], k)]); c = m['mw'][W][:3, 3]
    roi = {}
    for i in FR:
        R, C, f, cc = g['cam'](i); a = (V0[vs] - C) @ R.T; uv = a[:, :2] / -a[:, 2:] * [f, -f] + cc
        lo = np.maximum(uv.min(0) - 5, 0).astype(int); hi = np.minimum(uv.max(0) + 5, [1199, 799]).astype(int)
        roi[i] = (slice(lo[1], hi[1]), slice(lo[0], hi[0]))
    def score(ang):
        t = np.radians(ang); Rx = np.array([[1, 0, 0], [0, np.cos(t), -np.sin(t)], [0, np.sin(t), np.cos(t)]])
        V = V0.copy(); V[vs] = (V0[vs] - c) @ Rx.T + c; m['V'] = V; tot = 0
        for i in FR:
            r = g['raster'](m, i) >= 0; s = roi[i]; tot += int((r[s] ^ masks[i][s]).sum())
        return tot
    coarse = [(score(a), a) for a in np.arange(0, 360, 4.0)]
    b = min(coarse); fine = [(score(a), a) for a in b[1] + np.arange(-3.5, 3.6, 0.5)]; b = min(fine + coarse)
    base = [s for s, a in coarse if a == 0][0]
    prof = sorted(coarse)[:6]
    out[W] = dict(axle=c.tolist(), base=base, best_deg=float(b[1]), best=b[0], gain_pct=round(100 * (1 - b[0] / base), 1),
                  next_best=[[float(a), s] for s, a in prof])
    print(W, out[W], flush=True)
    m['V'] = V0
json.dump(dict(frames=FR, wheels=out, note='angle: right-hand rotation about world +X (+X = bike left)'), open(sys.argv[2], 'w'), indent=1)

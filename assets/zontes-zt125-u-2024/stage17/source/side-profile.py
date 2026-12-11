"""Side profile of a laterally thin, symmetric part from the near-orthogonal Valencia side views.
A thin part's multi-view visual hull is eroded by small cross-view calibration disagreement (tail region: ~3-6 mm
in z), so its y-z profile is taken on the x=0 plane from the side views only: occupancy = mean over views >= 0.5.
Region and exclusions follow a hull-part spec (boxes projected to y-z, below_line, torus, exclude_parts dilated).
usage: side-profile.py SPEC.json MODEL.npz OUT.npz [frames...]   (default frames 1 2 19 20)"""
import sys, json, numpy as np, pathlib
from PIL import Image
from scipy import ndimage as ndi
here = pathlib.Path(__file__).parent
src = (here / 'valencia-diff.py').read_text().split('m = load_model(sys.argv[1])')[0]
g = {'__file__': str(here / 'valencia-diff.py')}; exec(compile(src, 'vd', 'exec'), g)
from common import load_model
S = json.load(open(sys.argv[1])); m = load_model(sys.argv[2]); out = sys.argv[3]
FR = [int(a) for a in sys.argv[4:]] or [1, 2, 19, 20]
h = 0.001; b = np.array(S['boxes'])
ys = np.arange(b[:, 2].min() - 0.005, b[:, 3].max() + 0.005, h); zs = np.arange(b[:, 4].min() - 0.005, b[:, 5].max() + 0.005, h)
YY, ZZ = np.meshgrid(ys, zs, indexing='ij'); Q = np.c_[np.zeros(YY.size), YY.ravel(), ZZ.ravel()]
# exclusion: pixels covered by the listed model parts (their own silhouettes), dilated by 2 px
k = [i for i, n in enumerate(m['names']) if n.startswith(tuple(S.get('exclude_parts', [])))]
mex = dict(m); keep = np.isin(m['owner'], k); mex['F'] = m['F'][keep]; mex['owner'] = m['owner'][keep]
acc = np.zeros(len(Q)); exc = np.zeros(len(Q), bool); per = {}
for i in FR:
    R, C, f, c = g['cam'](i); a = (Q - C) @ R.T; uv = a[:, :2] / -a[:, 2:] * [f, -f] + c
    u = np.round(uv[:, 0]).astype(int); v = np.round(uv[:, 1]).astype(int); ok = (u >= 0) & (u < 1200) & (v >= 0) & (v < 800)
    mk = np.array(Image.open(g['SR'] / f'fit/mask-{i:02}.png')).astype(bool)
    ex = ndi.binary_dilation(g['raster'](mex, i) >= 0, iterations=2)
    ins = np.zeros(len(Q), bool); ins[ok] = mk[v[ok], u[ok]]; acc += ins
    e = np.zeros(len(Q), bool); e[ok] = ex[v[ok], u[ok]]; exc |= e; per[i] = ins.reshape(YY.shape)
side = (acc / len(FR) >= 0.5) & ~exc
reg = np.zeros(len(Q), bool)
for x0, x1, y0, y1, z0, z1 in S['boxes']: reg |= (Q[:, 1] >= y0) & (Q[:, 1] <= y1) & (Q[:, 2] >= z0) & (Q[:, 2] <= z1)
if 'below_line' in S:
    (ya, za), (yb, zb) = S['below_line']; reg &= Q[:, 2] <= za + (Q[:, 1] - ya) * (zb - za) / (yb - ya)
if 'torus' in S:
    y, z, r = S['torus']; reg &= np.hypot(Q[:, 1] - y, Q[:, 2] - z) > r
side = (side & reg).reshape(YY.shape)
# L/R consistency (uncertainty): height of the band top per side at a few stations
rep = {}
for y in (0.08, 0.12, 0.16):
    j = np.argmin(abs(ys - y)); row = {}
    for i in FR:
        col = per[i][j] & reg.reshape(YY.shape)[j]; zz = zs[col]; row[i] = [round(float(zz.min()), 4), round(float(zz.max()), 4)] if len(zz) else None
    rep[f'y{y}'] = row
print(json.dumps(rep))
np.savez_compressed(out, side=side, ys=ys, zs=zs, h=h, frames=np.array(FR))
open(out.replace('.npz', '.json'), 'w').write(json.dumps(dict(frames=FR, stations=rep), indent=1))
print('side profile', side.sum(), 'px at 1 mm')

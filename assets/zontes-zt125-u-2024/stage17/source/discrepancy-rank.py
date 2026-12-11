"""Rank silhouette discrepancies by part across Valencia views.
Blue (photo-only) blobs are attributed to the nearest model part, red (model-only) pixels to their own part.
Pixels -> mm via the model depth (metres per pixel = depth / f). Thin edge noise is removed by a 2 px opening.
usage: discrepancy-rank.py MODEL.npz frames..."""
import re, sys, json, numpy as np, pathlib, importlib.util, collections
from PIL import Image
from scipy import ndimage as ndi
here = pathlib.Path(__file__).parent
spec = importlib.util.spec_from_file_location('vd', here / 'valencia-diff.py')
sys.argv, argv = [sys.argv[0], sys.argv[1], '/dev/null'], sys.argv      # import helpers without running the main block
src = (here / 'valencia-diff.py').read_text().split('m = load_model(sys.argv[1])')[0]
g = {'__file__': str(here / 'valencia-diff.py')}; exec(compile(src, 'vd', 'exec'), g)
from common import load_model
m = load_model(argv[1]); f = g['CAM']['focal_px']; SR = g['SR']
def root(n):
    while m['parents'].get(n) and not m['parents'][n].startswith('BR_ZT125'):
        p = m['parents'][n]
        if p.startswith('BR_') and p not in ('BR_STEERING', 'BR_FORK_UPPER', 'BR_BODY', 'BR_CHASSIS'): return p
        n = p
    return n
miss = collections.defaultdict(float); extra = collections.defaultdict(float); thick = collections.defaultdict(float); where = collections.defaultdict(list)
for i in map(int, argv[2:]):
    o = g['raster'](m, i); r = o >= 0
    R, C, _, c = g['cam'](i); depth = np.linalg.norm(C - [0, -0.68, 0.55]); mpp = depth / f
    mk = np.array(Image.open(SR / f'fit/mask-{i:02}.png')).astype(bool)
    st = np.ones((3, 3), bool)
    for kind, D in (('miss', ndi.binary_opening(mk & ~r, st, 2)), ('extra', ndi.binary_opening(r & ~mk, st, 2))):
        if kind == 'miss':
            _, (iy, ix) = ndi.distance_transform_edt(~r, return_indices=True); own = o[iy, ix]
        else: own = o
        dt = ndi.distance_transform_edt(D)
        for k in np.unique(own[D]):
            sel = D & (own == k); a = sel.sum() * mpp * mpp * 1e6
            name = re.sub(r'\.\d{3}$', '', m['names'][k]) if m['parents'].get(m['names'][k]) not in ('BR_FRONT_WHEEL', 'BR_REAR_WHEEL', 'BR_MIRRORS') else m['parents'][m['names'][k]]; (miss if kind == 'miss' else extra)[name] += a / len(argv[2:])
            thick[(kind, name)] = max(thick[(kind, name)], 2 * dt[sel].max() * mpp * 1000)
            where[(kind, name)].append(i)
rows = [('miss', n, a, thick[('miss', n)]) for n, a in miss.items()] + [('extra', n, a, thick[('extra', n)]) for n, a in extra.items()]
rows.sort(key=lambda r: -r[2])
print('kind   mean-area-mm2/view  max-thickness-mm  part')
for k, n, a, t in rows[:40]: print('%-6s %9.0f %8.1f  %s' % (k, a, t, n))
json.dump(rows, open(str(pathlib.Path(argv[1]).with_suffix('')) + '-rank.json', 'w'), indent=0)

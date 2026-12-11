"""Visual hull of a box region from the calibrated Valencia masks (fit frames only; validation frames excluded).
usage: visual-hull.py OUT.npz xmin xmax ymin ymax zmin zmax voxel [min_views_missing]"""
import sys, json, numpy as np, pathlib
from PIL import Image
here = pathlib.Path(__file__).parent
src = (here / 'valencia-diff.py').read_text().split('m = load_model(sys.argv[1])')[0]
g = {'__file__': str(here / 'valencia-diff.py')}; exec(compile(src, 'vd', 'exec'), g)
out = sys.argv[1]; x0, x1, y0, y1, z0, z1, h = map(float, sys.argv[2:9]); tol = int(sys.argv[9]) if len(sys.argv) > 9 else 0
HOLD = {3, 8, 14, 18, 23, 27, 32, 36}
frames = [int(k) for k in g['CAM']['views'] if int(k) not in HOLD and pathlib.Path(g['SR'] / f'fit/mask-{int(k):02}.png').exists()]
xs, ys, zs = np.arange(x0, x1, h), np.arange(y0, y1, h), np.arange(z0, z1, h)
G = np.stack(np.meshgrid(xs, ys, zs, indexing='ij'), -1).reshape(-1, 3)
miss = np.zeros(len(G), 'i2')
for i in frames:
    R, C, f, c = g['cam'](i); a = (G - C) @ R.T; uv = a[:, :2] / -a[:, 2:] * [f, -f] + c
    mk = np.array(Image.open(g['SR'] / f'fit/mask-{i:02}.png')).astype(bool)
    u = np.round(uv[:, 0]).astype(int); v = np.round(uv[:, 1]).astype(int); ok = (u >= 0) & (u < 1200) & (v >= 0) & (v < 800)
    inside = np.zeros(len(G), bool); inside[ok] = mk[v[ok], u[ok]]; miss += ~inside
occ = (miss <= tol).reshape(len(xs), len(ys), len(zs))
np.savez_compressed(out, occ=occ, origin=[x0, y0, z0], h=h, frames=frames)
print('frames', len(frames), 'occupied voxels', occ.sum(), 'of', occ.size)

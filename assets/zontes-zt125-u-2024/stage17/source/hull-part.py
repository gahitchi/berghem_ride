"""Mesh a region of a visual hull as a measured part (symmetrised, smoothed marching cubes).
Region spec JSON: {"hull": npz, "model": npz, "exclude_parts": [prefixes], "exclude_margin": m,
 "boxes": [[x0,x1,y0,y1,z0,z1], ...] (union), "below_line": [[y0,z0],[y1,z1]] (optional: keep z <= line(y)),
 "torus": [y,z,r] (optional: drop voxels with (y,z) inside radius r of this axle), "decimate_to": n}
usage: hull-part.py SPEC.json OUT.npz"""
import sys, json, numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from skimage import measure
sys.path.insert(0, __import__('os').path.dirname(__file__)); from common import load_model
S = json.load(open(sys.argv[1])); H = np.load(S['hull']); occ = H['occ'].copy(); o = H['origin']; h = float(H['h'])
occ &= occ[::-1]                                                     # bilateral symmetry (grid is symmetric in x)
idx = np.indices(occ.shape).reshape(3, -1).T; P = idx * h + o
keep = np.zeros(len(P), bool)
for x0, x1, y0, y1, z0, z1 in S['boxes']:
    keep |= (P[:, 0] >= x0) & (P[:, 0] <= x1) & (P[:, 1] >= y0) & (P[:, 1] <= y1) & (P[:, 2] >= z0) & (P[:, 2] <= z1)
if 'below_line' in S:
    (ya, za), (yb, zb) = S['below_line']; keep &= P[:, 2] <= za + (P[:, 1] - ya) * (zb - za) / (yb - ya)
if 'torus' in S:
    y, z, r = S['torus']; keep &= np.hypot(P[:, 1] - y, P[:, 2] - z) > r
if S.get('exclude_parts'):
    m = load_model(S['model']); k = [i for i, n in enumerate(m['names']) if n.startswith(tuple(S['exclude_parts']))]
    T = m['V'][m['F'][np.isin(m['owner'], k)]]; w = np.random.default_rng(0).dirichlet([1, 1, 1], (len(T), 8))
    Q = np.einsum('fkj,fjd->fkd', w, T).reshape(-1, 3); d, _ = cKDTree(Q).query(P[keep]); kk = np.nonzero(keep)[0]; keep[kk[d < S['exclude_margin']]] = False
sel = (occ.reshape(-1) & keep).reshape(occ.shape)
lab, n = ndi.label(sel); sizes = np.bincount(lab.ravel()); sizes[0] = 0
sel = np.isin(lab, np.nonzero(sizes >= S.get('min_voxels', 200))[0])
print('voxels', sel.sum(), 'components', (sizes >= S.get('min_voxels', 200)).sum())
f = ndi.gaussian_filter(np.pad(sel, 2).astype('f'), 0.9)
Vv, F, _, _ = measure.marching_cubes(f, 0.5, step_size=S.get('step', 1))
V = (Vv - 2) * h + o
np.savez_compressed(sys.argv[2], V=V.astype('f4'), F=F.astype('i4'), sel=sel, origin=o, h=h)
print('mesh', len(V), 'verts', len(F), 'faces; bbox', V.min(0).round(3), V.max(0).round(3))

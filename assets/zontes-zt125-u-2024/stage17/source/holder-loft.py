"""Measured number-plate holder: side silhouette from the Valencia visual hull, lateral half-width from a
provisional width field (the hull cannot carve x where no end-on view sees the part).
Solid = {(x,y,z): (y,z) inside side silhouette S, |x| <= w(y,z)}, meshed as a smoothed implicit surface.
usage: holder-loft.py HULLPART.npz SPEC.json OUT.npz
SPEC: {"extend_root_to_y": y, "width": {"beam_y_max": y, "beam": w, "hanger_z": [...], "hanger_w": [...]},
       "grid": metres, "round": metres}"""
import sys, json, numpy as np
from scipy import ndimage as ndi
from scipy.interpolate import RegularGridInterpolator as RGI
from skimage import measure

H = np.load(sys.argv[1]); S = json.load(open(sys.argv[2])); h = float(H['h'])
if 'side' in H:                                                       # side-profile.py output (y-z plane, side views)
    side = H['side']; o = np.array([0, H['ys'][0], H['zs'][0]])
else:                                                                 # hull-part.py output (3D selection)
    side = H['sel'].any(0); o = H['origin']
side = ndi.binary_closing(np.pad(side, 8), iterations=max(1, round(0.0075 / h)))[8:-8, 8:-8]    # bridge exclusion-margin gaps (<= 15 mm)
side = ndi.binary_fill_holes(side)                                    # cut-outs left by excluded parts are solid head material
lab, n = ndi.label(side); sz = np.bincount(lab.ravel()); sz[0] = 0; side = np.isin(lab, np.nonzero(sz * h * h >= 0.00025)[0])
ys = o[1] + h * np.arange(side.shape[0]); zs = o[2] + h * np.arange(side.shape[1])

# Extend the beam root forward into the tail body (hull box started at the tail underside).
y_ext = S.get('extend_root_to_y')
if y_ext is not None:
    j0 = np.nonzero(side.any(1))[0][0]; side = side[j0:]; ys = ys[j0:]; q = max(1, round(0.005 / h)); ref = side[q]
    zc = lambda j: (zs[side[j]]).mean()
    slope = (zc(5 * q) - zc(q)) / (ys[5 * q] - ys[q])
    nadd = int(np.ceil((ys[0] - y_ext) / h)); ys = np.concatenate([ys[0] - h * np.arange(nadd, 0, -1), ys])
    add = np.zeros((nadd, side.shape[1]), bool)
    for k in range(nadd):
        sh = int(round(slope * (ys[k] - ys[nadd + q]) / h)); add[k] = np.roll(ref, sh)
    side = np.concatenate([add, side], 0)

# Signed 2D distance (m), negative inside; smoothed to remove voxel stair-steps.
d2 = (ndi.distance_transform_edt(~side) - ndi.distance_transform_edt(side)) * h
d2 = ndi.gaussian_filter(d2, 0.0025 / h)
f2 = RGI((ys, zs), d2, bounds_error=False, fill_value=0.05)

W = S['width']
def half_width(Y, Z):
    hz = np.interp(Z, W['hanger_z'], W['hanger_w'])
    t = np.clip((Y - W['beam_y_max']) / 0.03, 0, 1); t = t * t * (3 - 2 * t)        # blend beam -> head/hanger
    return W['beam'] * (1 - t) + hz * t

g = S.get('grid', 0.0015); r = S.get('round', 0.004)
X = np.arange(-0.09, 0.09 + g, g); Y = np.arange(ys[0] - 0.01, ys[-1] + 0.01, g); Z = np.arange(zs[0] - 0.01, zs[-1] + 0.01, g)
YY, ZZ = np.meshgrid(Y, Z, indexing='ij'); a = f2(np.stack([YY, ZZ], -1)); wv = half_width(YY, ZZ)
b = np.abs(X)[:, None, None] - wv[None]                               # lateral distance (m)
A = np.broadcast_to(a[None], b.shape)
# rounded intersection (smooth max with radius r)
u = np.maximum(A + r, 0); v = np.maximum(b + r, 0)
F3 = np.minimum(np.maximum(A, b), -r) + np.sqrt(u * u + v * v)
Vv, Fc, _, _ = measure.marching_cubes(F3, 0.0, spacing=(g, g, g))
V = Vv + [X[0], Y[0], Z[0]]
np.savez_compressed(sys.argv[3], V=V.astype('f4'), F=Fc.astype('i4'))
print('holder mesh', len(V), 'verts', len(Fc), 'faces; bbox', V.min(0).round(3), V.max(0).round(3))

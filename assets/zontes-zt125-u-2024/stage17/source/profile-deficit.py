"""Signed silhouette deficits (mm) along the model outline, attributed to parts and 3D positions.

For each calibrated Valencia fit view, every model outline pixel gets the signed distance to the photo
silhouette (positive: photo extends beyond the model = model too small; negative: model extra), converted to
metres at that pixel's depth, plus its owner part, 3D point and image-plane outward normal.
usage: python profile-deficit.py MODEL.npz OUT.npz frames..."""
import sys, json, numpy as np, pathlib
from PIL import Image
from scipy import ndimage as ndi
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import load_model, ROOT
import ctypes
SR = ROOT.parent / 'studio-refinement'
CAM = json.loads((SR / 'fit/cameras.json').read_text())
draw = ctypes.CDLL(str(ROOT / 'runtime/triangles.so')).draw


def cam(i):
    c = CAM['views'][str(i)]
    return np.asarray(c['rotation_rows']), np.asarray(c['location']), CAM['focal_px'], np.asarray(c['principal_px'])


def raster(m, i):
    R, C, f, c = cam(i); a = (m['V'] - C) @ R.T; z = -a[:, 2]
    uv = a[:, :2] / z[:, None] * np.array([f, -f]) + c
    p = np.c_[uv, 1 / z].astype('f'); d = np.zeros((800, 1200), 'f'); o = np.zeros((800, 1200), 'i')
    ptr = lambda a: a.ctypes.data_as(ctypes.c_void_p)
    F = np.ascontiguousarray(m['F'], 'i'); own = np.ascontiguousarray(m['owner'] + 1, 'i')
    draw(ptr(p), ptr(F), ptr(own), len(F), 1200, 800, ptr(d), ptr(o)); return o - 1, d


def backproject(i, u, v, invz):
    R, C, f, c = cam(i); z = 1 / invz
    a = np.c_[(u - c[0]) / f * z, -(v - c[1]) / f * z, -z]
    return a @ R + C


if __name__ == '__main__':
    m = load_model(sys.argv[1]); out = sys.argv[2]; rows = []
    for i in map(int, sys.argv[3:]):
        o, d = raster(m, i); r = o >= 0
        mk = np.array(Image.open(SR / f'fit/mask-{i:02}.png')).astype(bool)
        sd = np.where(mk, ndi.distance_transform_edt(mk), -ndi.distance_transform_edt(~mk))   # + inside photo
        edge = r & ~ndi.binary_erosion(r)
        vv, uu = np.nonzero(edge)
        # outward image normal from the smoothed model mask gradient
        g = ndi.gaussian_filter(r.astype('f'), 2.0); gy, gx = np.gradient(g)
        nx, ny = -gx[vv, uu], -gy[vv, uu]; nn = np.hypot(nx, ny) + 1e-9
        P = backproject(i, uu + .0, vv + .0, d[vv, uu])
        R, C, f, c = cam(i); depth = np.linalg.norm(P - C, axis=1)
        dm = sd[vv, uu] * depth / f
        rows.append(np.c_[np.full(len(vv), i), uu, vv, o[vv, uu], P, nx / nn, ny / nn, dm])
    A = np.vstack(rows)
    np.savez_compressed(out, A=A, names=np.array(m['names']),
                        cols=np.array(['view', 'u', 'v', 'owner', 'x', 'y', 'z', 'nu', 'nv', 'deficit_m']))
    print('samples', len(A))

"""Shared helpers for Stage 17: model loading, SfM cameras, projection, rasterization, similarity transforms."""
import json, ctypes, pathlib, numpy as np, cv2

ROOT = pathlib.Path(__file__).resolve().parents[1]
_draw = None


def load_model(npz):
    d = np.load(npz)
    meta = json.load(open(str(npz).replace('.npz', '.json')))
    return dict(V=d['V'].astype(float), F=d['F'], owner=d['owner'], names=list(d['names']),
                parents=meta['parents'], mw={k: np.array(v) for k, v in meta['matrix_world'].items()})


def under(m, root):
    """Names of mesh objects in the subtree of `root`."""
    out = []
    for n in m['names']:
        x = n
        while x:
            if x == root: out.append(n); break
            x = m['parents'].get(x)
    return out


def mask_of(m, names):
    idx = [m['names'].index(n) for n in names]
    tri = np.isin(m['owner'], idx)
    vert = np.zeros(len(m['V']), bool); vert[np.unique(m['F'][tri])] = True
    return tri, vert


class Cam:
    """Pinhole/OPENCV camera: world (bike or SfM frame) -> pixels."""
    def __init__(self, K, dist, R, t, W, H, name=''):
        self.K, self.dist, self.R, self.t, self.W, self.H, self.name = K, np.asarray(dist, float), R, np.asarray(t, float), W, H, name

    @property
    def centre(self): return -self.R.T @ self.t

    def project(self, P):
        uv, _ = cv2.projectPoints(np.asarray(P, float).reshape(-1, 3), cv2.Rodrigues(self.R)[0], self.t, self.K, self.dist)
        return uv.reshape(-1, 2)

    def depth(self, P): return (np.asarray(P) @ self.R.T + self.t)[:, 2]

    def transformed(self, s, Rw, tw):
        """Camera expressed in a frame where X_old = s*Rw@X_new + tw (e.g. bike frame -> SfM frame)."""
        R = self.R @ Rw; t = (self.R @ tw + self.t) / s
        return Cam(self.K, self.dist, R, t, self.W, self.H, self.name)


def load_rec(path):
    import pycolmap
    rec = pycolmap.Reconstruction(str(path)); cams = {}
    for iid, im in rec.images.items():
        c = rec.cameras[im.camera_id]; p = c.params
        if c.model.name == 'OPENCV':
            K = np.array([[p[0], 0, p[2]], [0, p[1], p[3]], [0, 0, 1]]); dist = [p[4], p[5], p[6], p[7]]
        elif c.model.name in ('SIMPLE_RADIAL',):
            K = np.array([[p[0], 0, p[1]], [0, p[0], p[2]], [0, 0, 1]]); dist = [p[3], 0, 0, 0]
        else:
            K = np.array([[p[0], 0, p[1]], [0, p[0], p[2]], [0, 0, 1]]); dist = [0, 0, 0, 0]
        T = im.cam_from_world() if callable(getattr(im, 'cam_from_world', None)) else im.cam_from_world
        M = T.matrix()
        cams[im.name] = Cam(K, dist, M[:, :3], M[:, 3], c.width, c.height, im.name)
    pts = np.array([p.xyz for p in rec.points3D.values()]) if rec.num_points3D() else np.zeros((0, 3))
    return rec, cams, pts


def raster(cam, V, F, owner, W=None, H=None):
    global _draw
    if _draw is None:
        _draw = ctypes.CDLL(str(ROOT / 'runtime/triangles.so')).draw
    W = W or cam.W; H = H or cam.H
    z = cam.depth(V); uv = cam.project(V)
    ok = z > 0.02
    tri = F[ok[F].all(1)]; own = owner[ok[F].all(1)].astype('i') + 1
    p = np.c_[uv, 1 / np.where(ok, z, 1)].astype('f')
    d = np.zeros((H, W), 'f'); o = np.zeros((H, W), 'i')
    ptr = lambda a: a.ctypes.data_as(ctypes.c_void_p)
    tri = np.ascontiguousarray(tri, 'i'); own = np.ascontiguousarray(own, 'i')
    _draw(ptr(p), ptr(tri), ptr(own), len(tri), W, H, ptr(d), ptr(o))
    return o - 1, d       # owner index (-1 background), reciprocal depth


def umeyama(src, dst, scale=True):
    """dst ~ s R src + t."""
    mu_s, mu_d = src.mean(0), dst.mean(0); a, b = src - mu_s, dst - mu_d
    U, S, Vt = np.linalg.svd(b.T @ a / len(src)); D = np.eye(3)
    if np.linalg.det(U @ Vt) < 0: D[2, 2] = -1
    R = U @ D @ Vt; s = (S * np.diag(D)).sum() / a.var(0).sum() if scale else 1.0
    return s, R, mu_d - s * R @ mu_s


def triangulate(cams, uvs):
    """Linear (DLT) triangulation of one point from several (Cam, uv) pairs, undistorting first."""
    A = []
    for c, uv in zip(cams, uvs):
        n = cv2.undistortPoints(np.array(uv, float).reshape(1, 1, 2), c.K, c.dist).reshape(2)
        P = np.c_[c.R, c.t]
        A += [n[0] * P[2] - P[0], n[1] * P[2] - P[1]]
    X = np.linalg.svd(np.array(A))[2][-1]
    return X[:3] / X[3]


def outline(img, own, col_in=(0, 255, 255), col_sil=(255, 0, 255)):
    """Thin part boundaries (cyan) and thick outer silhouette (magenta) over the untouched photo."""
    from scipy import ndimage as ndi
    out = img.copy(); m = own >= 0
    e = np.zeros(own.shape, bool); e[:-1] |= own[:-1] != own[1:]; e[:, :-1] |= own[:, :-1] != own[:, 1:]
    out[e & m] = col_in
    sil = m & ~ndi.binary_erosion(m, iterations=2); out[sil] = col_sil
    return out


def overlay(img, own, colours=None, alpha=0.45, edges=True):
    out = img.copy().astype('f')
    m = own >= 0
    if colours is None:
        rng = np.random.default_rng(3); colours = rng.integers(40, 255, (own.max() + 2, 3))
    out[m] = out[m] * (1 - alpha) + colours[own[m]] * alpha
    if edges:
        e = np.zeros(own.shape, bool)
        e[:-1] |= own[:-1] != own[1:]; e[:, :-1] |= own[:, :-1] != own[:, 1:]
        out[e] = (0, 255, 255)
    return out.astype('u1')

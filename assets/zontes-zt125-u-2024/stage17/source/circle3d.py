"""Multi-view 3D circle fitting (rim flanges) in an SfM frame.

A circle is (centre c, unit normal n, radius r). For each calibrated view the current circle is projected,
image edges are searched along the projected normals, and the circle parameters are refined so that the
projected circle passes through the found edge points (robust loss). Radius can be fixed (known metric
frame) or free (SfM frame, unknown scale)."""
import numpy as np, cv2
from scipy.optimize import least_squares
from scipy.spatial import cKDTree


def basis(n):
    n = n / np.linalg.norm(n); a = np.array([1, 0, 0]) if abs(n[0]) < .9 else np.array([0, 1, 0])
    u = np.cross(n, a); u /= np.linalg.norm(u); return u, np.cross(n, u)


def circle_pts(c, n, r, k=360):
    u, v = basis(n); a = np.linspace(0, 2 * np.pi, k, endpoint=False)
    return c + r * (np.outer(np.cos(a), u) + np.outer(np.sin(a), v))


def edge_search(gray_grad, cam, P, band=14, step=0.5, min_mag=10, valid=None):
    """Along the image normal of the projected polyline, find the strongest gradient. Returns pts (N,2), idx."""
    gx, gy = gray_grad; uv = cam.project(P); out = []; idx = []
    d = np.roll(uv, -1, 0) - np.roll(uv, 1, 0); nrm = np.c_[-d[:, 1], d[:, 0]]
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-9
    ds = np.arange(-band, band + step, step)
    for i, (q, nv) in enumerate(zip(uv, nrm)):
        if valid is not None and not valid[i]: continue
        X = q[0] + ds * nv[0]; Y = q[1] + ds * nv[1]
        if X.min() < 2 or Y.min() < 2 or X.max() > gx.shape[1] - 3 or Y.max() > gx.shape[0] - 3: continue
        mag = np.abs(cv2.remap(gx, X.astype('f')[None], Y.astype('f')[None], cv2.INTER_LINEAR)[0] * nv[0] +
                     cv2.remap(gy, X.astype('f')[None], Y.astype('f')[None], cv2.INTER_LINEAR)[0] * nv[1])
        j = int(np.argmax(mag))
        if mag[j] > min_mag and 0 < j < len(ds) - 1: out.append((X[j], Y[j])); idx.append(i)
    return np.array(out).reshape(-1, 2), np.array(idx, int)


def grad(img, blur=1.5):
    g = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype('f'), (0, 0), blur)
    return cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)


def fit(views, c0, n0, r0, fix_r=False, rounds=4, band=(20, 12, 8, 6), visible=None):
    """views: list of (cam, grad). visible(cam, P) -> bool mask of unoccluded circle samples (optional)."""
    x = np.r_[c0, n0 / np.linalg.norm(n0), r0]
    for it in range(rounds):
        c, n, r = x[:3], x[3:6] / np.linalg.norm(x[3:6]), x[6]
        P = circle_pts(c, n, r, 720); obs = []
        for cam, gg in views:
            vis = visible(cam, P) if visible else None
            pts, idx = edge_search(gg, cam, P, band=band[min(it, len(band) - 1)], valid=vis)
            if len(pts) > 30: obs.append((cam, pts))

        def res(p):
            cc, nn, rr = p[:3], p[3:6] / np.linalg.norm(p[3:6]), (r0 if fix_r else p[6])
            Q = circle_pts(cc, nn, rr, 720); out = []
            for cam, pts in obs:
                out.append(cKDTree(cam.project(Q)).query(pts)[0])
            out.append([10 * (np.linalg.norm(p[3:6]) - 1)])
            return np.concatenate(out)
        sol = least_squares(res, x, loss='soft_l1', f_scale=1.5, x_scale='jac')
        x = sol.x
    c, n, r = x[:3], x[3:6] / np.linalg.norm(x[3:6]), (r0 if fix_r else x[6])
    rr = res(x)[:-1]
    return dict(c=c, n=n, r=r, n_views=len(obs), n_pts=int(len(rr)), median_px=float(np.median(np.abs(rr))),
                rms_px=float(np.sqrt(np.mean(rr ** 2))), obs=obs)

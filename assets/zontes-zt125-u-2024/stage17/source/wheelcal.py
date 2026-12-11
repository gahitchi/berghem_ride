"""Independent-landmark camera calibration for a single photograph of a (possibly steered) ZT125-U.

Landmarks (all independent of the bodywork being reconstructed):
  * near-side rim-flange circle of the rear wheel  (chassis frame, axle (0,0,.3069), r=0.226, x=-0.048)
  * near-side rim-flange circle of the front wheel (steered about the steering axis by delta)
  * near-side axle-nut centres, constrained to lie on the projected axle lines
Unknowns: focal f (principal point at the image centre, no distortion), camera rotation/translation,
steer angle delta and steering-axis angle theta from vertical (the rake).  The axis passes through the
model pivot line at the model's perpendicular distance from the front axle (fork offset), so theta is
measured by the steered front-wheel orientation, not assumed.

usage: python wheelcal.py ANNOT.json OUT.json   (ANNOT gives image, rough ellipses, axle nut pixels)
"""
import sys, json, numpy as np, cv2
from scipy.optimize import least_squares
from scipy.spatial import cKDTree

REAR_AXLE = np.array([0, 0, .3069]); FRONT_AXLE = np.array([0, -1.355, .2929])
PIVOT = np.array([0, -1.165, .745])          # Stage 16 BR_STEERING origin
R_FLANGE = 0.226
X_REAR, X_FRONT = -0.048, -0.042             # right (near) side flange planes; +X is left


def rotmat(axis, ang):
    return cv2.Rodrigues(np.asarray(axis, float) / np.linalg.norm(axis) * ang)[0]


def axis_dir(theta):          # steering axis, pointing up and rearward (+Y is rearward)
    return np.array([0, np.sin(theta), np.cos(theta)])


MODEL_AXIS = np.array([0, 0.35, 0.937])     # Stage 16 BR_STEERING local +Z in world (hierarchy.json)


def model_theta():
    return np.arctan2(MODEL_AXIS[1], MODEL_AXIS[2])


def front_frame(theta, delta):
    """Return (centre, rotation) of the front wheel after steering by delta about an axis of angle theta
    that keeps the model's perpendicular distance from the (unsteered) front axle."""
    k0 = axis_dir(model_theta()); d0 = PIVOT - FRONT_AXLE
    off = d0 - k0 * (d0 @ k0)                                  # perpendicular offset vector (model)
    k = axis_dir(theta); n = np.cross([1, 0, 0], k)            # in-plane normal to the new axis
    n = n if n @ off > 0 else -n
    p = FRONT_AXLE + n * np.linalg.norm(off)                   # a point on the new axis
    R = rotmat(k, delta)
    return p + R @ (FRONT_AXLE - p), R


def circle(c, R, x, r, n=720):
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    loc = np.c_[np.full(n, x), r * np.cos(a), r * np.sin(a)]
    return c + loc @ R.T


def project(P, f, rvec, tvec, cx, cy):
    uv, _ = cv2.projectPoints(P.astype(float), rvec, tvec, np.array([[f, 0, cx], [0, f, cy], [0, 0, 1.]]), None)
    return uv.reshape(-1, 2)


def refine_edges(gray, ell, band=22, step=0.5):
    """Sample normals of a rough ellipse; keep the strongest gradient along each normal."""
    (cx, cy), (A, B), ang = ell
    t = np.deg2rad(ang); ca, sa = np.cos(t), np.sin(t)
    g = cv2.GaussianBlur(gray.astype('f'), (0, 0), 1.5)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0); gy = cv2.Sobel(g, cv2.CV_32F, 0, 1)
    pts = []
    for s in np.linspace(0, 2 * np.pi, 1440, endpoint=False):
        ex, ey = A / 2 * np.cos(s), B / 2 * np.sin(s)
        x, y = cx + ex * ca - ey * sa, cy + ex * sa + ey * ca
        nx, ny = (np.cos(s) / A * ca - np.sin(s) / B * sa), (np.cos(s) / A * sa + np.sin(s) / B * ca)
        nn = np.hypot(nx, ny); nx, ny = nx / nn, ny / nn
        ds = np.arange(-band, band + step, step)
        X, Y = x + ds * nx, y + ds * ny
        ok = (X > 2) & (Y > 2) & (X < gray.shape[1] - 3) & (Y < gray.shape[0] - 3)
        if ok.sum() < len(ds): continue
        mag = np.abs(cv2.remap(gx, X.astype('f')[None], Y.astype('f')[None], cv2.INTER_LINEAR)[0] * nx +
                     cv2.remap(gy, X.astype('f')[None], Y.astype('f')[None], cv2.INTER_LINEAR)[0] * ny)
        j = int(np.argmax(mag))
        if mag[j] > 12: pts.append((X[j], Y[j], mag[j]))
    return np.array(pts)


def robust_ellipse(pts, iters=6, tol=3.0):
    P = pts[:, :2].astype('f'); keep = np.ones(len(P), bool)
    for _ in range(iters):
        e = cv2.fitEllipseDirect(P[keep])
        (cx, cy), (A, B), ang = e; t = np.deg2rad(ang)
        d = P - [cx, cy]; u = d @ [np.cos(t), np.sin(t)]; v = d @ [-np.sin(t), np.cos(t)]
        r = np.sqrt((u / (A / 2)) ** 2 + (v / (B / 2)) ** 2); res = np.abs(r - 1) * (A + B) / 4
        keep = res < max(tol, 2.5 * np.median(res[keep]))
    return e, keep, res


def solve(an, edges, nuts, W, H, x0, fix_f=None):
    cx, cy = W / 2, H / 2
    trees = {k: cKDTree(v) for k, v in edges.items()}

    def proj_circles(p):
        f, rv, tv, delta, theta = p[0], p[1:4], p[4:7], p[7], p[8]
        cf, Rf = front_frame(theta, delta)
        rear = project(circle(REAR_AXLE, np.eye(3), X_REAR, R_FLANGE), f, rv, tv, cx, cy)
        front = project(circle(cf, Rf, X_FRONT, R_FLANGE), f, rv, tv, cx, cy)
        ra = project(np.array([REAR_AXLE + [-.2, 0, 0], REAR_AXLE + [.2, 0, 0]]), f, rv, tv, cx, cy)
        fa = project(np.array([cf + Rf @ [-.2, 0, 0], cf + Rf @ [.2, 0, 0]]), f, rv, tv, cx, cy)
        return rear, front, ra, fa

    def line_dist(q, ab):
        a, b = ab; d = b - a
        return (d[0] * (q - a)[1] - d[1] * (q - a)[0]) / np.linalg.norm(d)

    def res(q):
        p = q if fix_f is None else np.r_[fix_f, q]
        rear, front, ra, fa = proj_circles(p)
        out = []
        for name, poly in (('rear', rear), ('front', front)):
            out.append(cKDTree(poly).query(edges[name])[0])           # edge point -> projected circle
        out.append(np.atleast_1d(line_dist(nuts['rear'], ra)) * 3)
        out.append(np.atleast_1d(line_dist(nuts['front'], fa)) * 3)
        return np.concatenate(out)

    if fix_f is not None: x0 = x0[1:]
    sol = least_squares(res, x0, loss='soft_l1', f_scale=2.0, x_scale='jac', max_nfev=4000)
    if fix_f is not None:
        sol.x = np.r_[fix_f, sol.x]; sol.jac = np.c_[np.zeros(len(sol.fun)), sol.jac]
    J = sol.jac; r = sol.fun; dof = max(1, len(r) - len(x0))
    s2 = (r @ r) / dof
    try: cov = np.linalg.pinv(J.T @ J) * s2
    except np.linalg.LinAlgError: cov = np.full((len(x0), len(x0)), np.nan)
    return sol, cov, proj_circles(sol.x)


def init_pose(an, W, H):
    """PnP initial pose from the axle nuts and the top/bottom of each rough rim ellipse."""
    f = an.get('f0', 0.9 * W)
    obj, img = [], []
    for k, c, x in (('rear', REAR_AXLE, X_REAR), ('front', FRONT_AXLE, X_FRONT)):
        (ex, ey), (A, B), ang = an['ellipses'][k]
        obj += [c + [x, 0, 0], c + [x, 0, R_FLANGE], c + [x, 0, -R_FLANGE], c + [x, -R_FLANGE, 0], c + [x, R_FLANGE, 0]]
        h = max(A, B) / 2; v = min(A, B) / 2
        sgn = an.get('front_is_right', True)
        img += [an['nuts'][k], [ex, ey - v], [ex, ey + v], [ex + (h if sgn else -h), ey], [ex - (h if sgn else -h), ey]]
    K = np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1.]])
    ok, rv, tv = cv2.solvePnP(np.array(obj, float), np.array(img, float), K, None, flags=cv2.SOLVEPNP_SQPNP)
    return f, rv.ravel(), tv.ravel()


if __name__ == '__main__':
    an = json.load(open(sys.argv[1])); out = sys.argv[2]
    im = cv2.imread(an['image']); H, W = im.shape[:2]; gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    edges, report = {}, {'image': an['image'], 'size': [W, H]}
    for k in ('rear', 'front'):
        pts = refine_edges(gray, an['ellipses'][k], band=an.get('band', 22))
        if 'arc' in an and k in an['arc']:                       # keep only unoccluded arcs (deg, image polar about rough centre)
            (cx, cy), _, _ = an['ellipses'][k]
            ang = np.degrees(np.arctan2(pts[:, 1] - cy, pts[:, 0] - cx)) % 360
            m = np.zeros(len(pts), bool)
            for a0, a1 in an['arc'][k]: m |= (ang >= a0) & (ang <= a1)
            pts = pts[m]
        e, keep, r = robust_ellipse(pts)
        edges[k] = pts[keep, :2]
        report[f'{k}_ellipse'] = dict(fit=[list(e[0]), list(e[1]), e[2]], inliers=int(keep.sum()), of=len(pts),
                                      rms_px=float(np.sqrt(np.mean(r[keep] ** 2))))
    nuts = {k: np.array(v, float) for k, v in an['nuts'].items()}
    f0, rv0, tv0 = init_pose(an, W, H)
    best = None
    for d0 in np.radians(an.get('delta0', [-30, -15, 0, 15, 30])):
        sol, cov, pr = solve(an, edges, nuts, W, H, np.r_[f0, rv0, tv0, d0, model_theta()])
        if best is None or sol.cost < best[0].cost: best = (sol, cov, pr)
    sol, cov, (rear, front, ra, fa) = best
    p = sol.x; sd = np.sqrt(np.clip(np.diag(cov), 0, None))
    R = cv2.Rodrigues(p[1:4])[0]; C = -R.T @ p[4:7]
    nr = len(edges['rear']); nf = len(edges['front'])
    rr = cKDTree(rear).query(edges['rear'])[0]; rf = cKDTree(front).query(edges['front'])[0]
    report.update(f_px=p[0], f_sd=sd[0], camera_centre_m=C.tolist(), camera_elevation_deg=float(np.degrees(np.arcsin(-(R[2] @ [0, 0, 1])))),
                  delta_deg=float(np.degrees(p[7])), delta_sd_deg=float(np.degrees(sd[7])),
                  theta_deg=float(np.degrees(p[8])), theta_sd_deg=float(np.degrees(sd[8])),
                  model_theta_deg=float(np.degrees(model_theta())),
                  residual_rear_px=dict(median=float(np.median(rr)), rms=float(np.sqrt(np.mean(rr ** 2))), n=nr),
                  residual_front_px=dict(median=float(np.median(rf)), rms=float(np.sqrt(np.mean(rf ** 2))), n=nf),
                  params=p.tolist(), cov=cov.tolist(), cost=float(sol.cost), status=sol.message)
    json.dump(report, open(out, 'w'), indent=1)
    vis = im.copy()
    for pts, col in ((edges['rear'], (0, 255, 255)), (edges['front'], (0, 255, 255))):
        for x, y in pts.astype(int): cv2.circle(vis, (x, y), 2, col, -1)
    for poly in (rear, front): cv2.polylines(vis, [poly.astype(np.int32)], True, (255, 0, 255), 2)
    for ab in (ra, fa): cv2.line(vis, tuple(ab[0].astype(int)), tuple(ab[1].astype(int)), (0, 128, 255), 2)
    for v in nuts.values(): cv2.drawMarker(vis, tuple(v.astype(int)), (0, 255, 0), cv2.MARKER_CROSS, 30, 3)
    cv2.imwrite(out.replace('.json', '.jpg'), vis)
    print(json.dumps({k: v for k, v in report.items() if k not in ('cov', 'params')}, indent=1))

"""Register the model (bike frame, metres) into an SfM reconstruction by robust similarity ICP.

Independence: the alignment uses only chassis-rigid mechanical parts (wheels, tyres, engine, frame, swingarm,
exhaust, rear shock) - never the steering assembly or the bodywork being reconstructed.
usage: python register-sfm.py SPARSE_DIR MODEL.npz OUT.json AXLES.npy"""
import sys, json, numpy as np, pathlib
from scipy.spatial import cKDTree
from scipy.optimize import least_squares
import cv2
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import load_rec, load_model, under

RIGID_ROOTS = ['BR_SWINGARM', 'BR_EXHAUST', 'BR_REAR_SHOCK', 'Engine and transmission', 'Tubular chassis and rear subframe',
               'Final drive and chain', 'Cooling pack']


def sample_surface(V, F, n=60000, seed=0):
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2
    rng = np.random.default_rng(seed); k = rng.choice(len(F), n, p=area / area.sum())
    r1, r2 = np.sqrt(rng.random(n)), rng.random(n)
    return a[k] * (1 - r1)[:, None] + b[k] * (r1 * (1 - r2))[:, None] + c[k] * (r1 * r2)[:, None]


def rigid_points(m, n=60000):
    names = set()
    for r in RIGID_ROOTS: names |= set(under(m, r))
    idx = [m['names'].index(x) for x in names]
    tri = np.isin(m['owner'], idx)
    return sample_surface(m['V'], m['F'][tri], n)


def ransac_plane(P, iters=6000, tol=None, seed=1, up=None, max_deg=25):
    rng = np.random.default_rng(seed); best = (0, None)
    tol = tol or 0.004 * np.ptp(P, 0).max()
    for _ in range(iters):
        a, b, c = P[rng.choice(len(P), 3, replace=False)]
        n = np.cross(b - a, c - a); nn = np.linalg.norm(n)
        if nn < 1e-12: continue
        n /= nn
        if up is not None and abs(n @ up) < np.cos(np.radians(max_deg)): continue
        inl = np.abs((P - a) @ n) < tol
        if inl.sum() > best[0]: best = (inl.sum(), (n, a, inl))
    return best[1]


def rays_point(cams):
    A = np.zeros((3, 3)); b = np.zeros(3)
    for c in cams:
        d = c.R.T @ np.linalg.inv(c.K) @ np.array([c.K[0, 2], c.K[1, 2], 1.]); d /= np.linalg.norm(d)
        M = np.eye(3) - np.outer(d, d); A += M; b += M @ c.centre
    return np.linalg.solve(A, b)


def sim_apply(x, P):
    s = np.exp(x[6]); R = cv2.Rodrigues(x[:3])[0]; return s * P @ R.T + x[3:6]


if __name__ == '__main__':
    sparse, mfile, out = sys.argv[1:4]
    rec, cams, _ = load_rec(sparse)
    P = []; err = []; trk = []
    for p in rec.points3D.values():
        P.append(p.xyz); err.append(p.error); trk.append(p.track.length())
    P, err, trk = np.array(P), np.array(err), np.array(trk)
    good = (err < 1.5) & (trk >= 4); P = P[good]
    C = np.array([c.centre for c in cams.values()])
    down = np.mean([c.R[1] for c in cams.values()], 0); down /= np.linalg.norm(down)   # image +y in world
    centre = rays_point(list(cams.values()))
    # floor: dominant plane whose normal is close to "up", below the centre
    cand = P[(np.linalg.norm(P - centre, axis=1) < 1.5 * np.median(np.linalg.norm(C - centre, axis=1))) & ((P - centre) @ down > 0)]
    n, a, inl = ransac_plane(cand, up=-down)
    if n @ (-down) < 0: n = -n
    h_cam = (C - a) @ n; h_ctr = (centre - a) @ n
    print('floor inliers', inl.sum(), 'normal.up', float(n @ -down), 'median camera height (sfm units)', np.median(h_cam), 'centre height', h_ctr)
    m = load_model(mfile); Q = rigid_points(m)
    # scale guess: the bike's rear axle is 0.31 m and its saddle 0.79 m above the floor; use the height of the
    # 90th-percentile point near the centre (~ the tank/mirrors, ~1.0 m) as the rough metric anchor
    near = P[np.linalg.norm(P - centre - np.outer((P - centre) @ n, n), axis=1) < 0.25 * np.median(np.linalg.norm(C - centre, axis=1))]
    s0 = 1.0 / np.percentile((near - a) @ n, 90)
    print('scale guess m/unit', s0)
    # bike points: above floor, near centre (horizontal radius 1.4 m), below 1.3 m
    hp = (P - a) @ n; horiz = P - centre - np.outer((P - centre) @ n, n)
    bike = P[(hp > 0.03 / s0) & (hp < 1.3 / s0) & (np.linalg.norm(horiz, axis=1) < 1.4 / s0)]
    # long axis by PCA in the floor plane
    hb = bike - np.outer((bike - a) @ n, n); hb -= hb.mean(0)
    ev = np.linalg.eigh(hb.T @ hb)[1][:, -1]; ev -= n * (ev @ n); ev /= np.linalg.norm(ev)
    print('bike points', len(bike))
    steer = set(under(m, 'BR_STEERING'))
    allidx = [i for i, nme in enumerate(m['names']) if nme not in steer]
    Qall = sample_surface(m['V'], m['F'][np.isin(m['owner'], allidx)], 250000)
    rig = set()
    for r_ in RIGID_ROOTS: rig |= set(under(m, r_))
    Qrig = sample_surface(m['V'], m['F'][np.isin(m['owner'], [m['names'].index(x) for x in rig])], 150000)
    T_all, T_rig = cKDTree(Qall), cKDTree(Qrig)

    def to_model(z, X):              # inverse similarity: model = R^T (X - t) / s
        R = cv2.Rodrigues(z[:3])[0]; return (X - z[3:6]) @ R / np.exp(z[6])

    ax = np.load(sys.argv[4]) if len(sys.argv) > 4 else None     # [front_nut, rear_nut] in SfM units (left side)
    upm = np.linalg.norm(ax[0] - ax[1]) / 1.355                   # SfM units per metre from the wheelbase
    yv = ax[1] - ax[0]; yv -= n * (yv @ n); yv /= np.linalg.norm(yv)   # model +Y (rearward)
    xv = np.cross(yv, n); R0 = np.c_[xv, yv, n]                  # columns: model X, Y, Z in SfM frame
    nut = np.array([0.09, 0.0, 0.3069])                           # left rear axle nut, approx (model frame)
    t0 = ax[1] - upm * R0 @ nut
    x = np.r_[cv2.Rodrigues(R0)[0].ravel(), t0, np.log(upm)]
    lp = np.log(upm)
    rng = np.random.default_rng(0)
    for tree, fs in ((T_all, 0.03), (T_all, 0.012), (T_all, 0.006)):
        sub = bike[rng.choice(len(bike), min(len(bike), 15000), replace=False)]
        f = lambda z6: tree.query(to_model(np.r_[z6, lp], sub))[0]
        sol = least_squares(f, x[:6], loss='cauchy', f_scale=fs, x_scale='jac', max_nfev=300); x = np.r_[sol.x, lp]
        print('stage f_scale', fs, 'median %.1f mm' % (1000 * np.median(tree.query(to_model(x, sub))[0])), 'm/unit %.4f' % (1 / np.exp(x[6])))
    # fine: rigid parts only, points that lie near them
    d_all = T_rig.query(to_model(x, bike))[0]; near_rig = bike[d_all < 0.02]
    for fs in (0.006, 0.003):
        sol = least_squares(lambda z6: T_rig.query(to_model(np.r_[z6, lp], near_rig))[0], x[:6], loss='cauchy', f_scale=fs, x_scale='jac', max_nfev=300)
        x = np.r_[sol.x, lp]
    dm = T_rig.query(to_model(x, near_rig))[0]
    J = sol.jac; cov = np.linalg.pinv(J.T @ J) * np.median(dm) ** 2
    print('rigid points', len(near_rig), 'median %.2f mm' % (1000 * np.median(dm)))
    s = np.exp(x[6]); R = cv2.Rodrigues(x[:3])[0]; t = x[3:6]
    res = dict(sfm=str(sparse), model=str(mfile), model_to_sfm=dict(s=float(s), R=R.tolist(), t=t.tolist()),
               metres_per_unit=float(1 / s), floor=dict(n=n.tolist(), a=a.tolist()),
               rigid_parts=RIGID_ROOTS, median_mm=float(1000 * np.median(dm)), p75_mm=float(1000 * np.percentile(dm, 75)),
               inlier_frac_5mm=float((dm < 0.005).mean()), n_bike_points=int(len(bike)), n_rigid_points=int(len(near_rig)), sd_params=np.sqrt(np.clip(np.diag(cov), 0, None)).tolist())
    json.dump(res, open(out, 'w'), indent=1); print(json.dumps({k: v for k, v in res.items() if k != 'model_to_sfm'}, indent=1))

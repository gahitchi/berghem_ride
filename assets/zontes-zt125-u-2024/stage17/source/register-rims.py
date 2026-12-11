"""Refine a model->SfM similarity with rim-flange circles seen in many calibrated views (independent landmarks).

Unknowns: rotation, translation, log-scale, front steer angle delta (about the Stage 16 steering axis; the front
axle offset from the axis is small so the axis hypothesis has little influence on the wheel circles).
usage: register-rims.py SPARSE MODEL.npz REG_IN.json REG_OUT.json [every_nth=8]"""
import sys, json, numpy as np, pathlib, cv2
from scipy.optimize import least_squares
from scipy.spatial import cKDTree
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import load_rec, load_model, raster, under
from circle3d import edge_search, grad

REAR_C = np.array([0, 0, .3069]); FRONT_C = np.array([0, -1.355, .2929]); PIVOT = np.array([0, -1.165, .745])
AXIS = np.array([0, .35, .937]); AXIS /= np.linalg.norm(AXIS); R_FL = 0.226


def circles(delta, k=240):
    a = np.linspace(0, 2 * np.pi, k, endpoint=False); ring = np.c_[np.zeros(k), R_FL * np.cos(a), R_FL * np.sin(a)]
    Rf = cv2.Rodrigues(AXIS * delta)[0]; cf = PIVOT + Rf @ (FRONT_C - PIVOT)
    out = []
    for x in (-0.048, 0.048): out.append(REAR_C + ring + [x, 0, 0])
    for x in (-0.042, 0.042): out.append(cf + (ring + [x, 0, 0]) @ Rf.T)
    return out


def main():
    sparse, mfile, rin, rout = sys.argv[1:5]; nth = int(sys.argv[5]) if len(sys.argv) > 5 else 8
    rec, cams, _ = load_rec(sparse); m = load_model(mfile); reg = json.load(open(rin))['model_to_sfm']
    x = np.r_[cv2.Rodrigues(np.array(reg['R']))[0].ravel(), reg['t'], np.log(reg['s']), 0.0]
    imgdir = pathlib.Path(sparse).parents[1] / 'images'
    names = sorted(cams)[::nth]
    wheel = set(under(m, 'BR_FRONT_WHEEL')) | set(under(m, 'BR_REAR_WHEEL'))
    wheel_idx = np.array([m['names'].index(n) for n in wheel])
    grads = {n: grad(cv2.imread(str(imgdir / n))) for n in names}

    def cam_of(z, n):
        return cams[n].transformed(np.exp(z[6]), cv2.Rodrigues(z[:3])[0], z[3:6])

    for rnd, band in enumerate((14, 9, 6, 4)):
        obs = []
        for n in names:
            c = cam_of(x, n); own, _ = raster(c, m['V'], m['F'], m['owner'])
            for ci, P in enumerate(circles(x[7])):
                uv = c.project(P); ok = (c.depth(P) > 0.05)
                ui = np.clip(uv.round().astype(int), [0, 0], [c.W - 1, c.H - 1])
                inside = (uv[:, 0] > 5) & (uv[:, 1] > 5) & (uv[:, 0] < c.W - 5) & (uv[:, 1] < c.H - 5)
                vis = ok & inside & np.isin(own[ui[:, 1], ui[:, 0]], wheel_idx)
                if vis.sum() < 40: continue
                pts, idx = edge_search(grads[n], c, P, band=band, valid=vis)
                if len(pts) > 30: obs.append((n, ci, pts))

        def res(z):
            out = []
            C = circles(z[7], 720)
            for n, ci, pts in obs:
                c = cam_of(z, n); out.append(cKDTree(c.project(C[ci])).query(pts)[0])
            return np.concatenate(out)
        sol = least_squares(res, x, loss='soft_l1', f_scale=1.5, x_scale='jac', max_nfev=60)
        x = sol.x; r = sol.fun
        print('round', rnd, 'views', len({o[0] for o in obs}), 'arcs', len(obs), 'pts', len(r), 'median px %.2f' % np.median(np.abs(r)),
              'm/unit %.4f' % (1 / np.exp(x[6])), 'steer %.1f deg' % np.degrees(x[7]))
    J = sol.jac; cov = np.linalg.pinv(J.T @ J) * np.median(np.abs(r)) ** 2 * 2.2
    sd = np.sqrt(np.clip(np.diag(cov), 0, None))
    R = cv2.Rodrigues(x[:3])[0]
    outj = json.load(open(rin)); outj.update(model_to_sfm=dict(s=float(np.exp(x[6])), R=R.tolist(), t=x[3:6].tolist()),
        metres_per_unit=float(1 / np.exp(x[6])), steer_deg=float(np.degrees(x[7])), steer_sd_deg=float(np.degrees(sd[7])),
        scale_rel_sd=float(sd[6]), rim_fit=dict(views=len({o[0] for o in obs}), arcs=len(obs), points=int(len(r)),
        median_px=float(np.median(np.abs(r))), rms_px=float(np.sqrt(np.mean(r ** 2)))), method='rim-flange circles r=0.226 m, multi-view edge alignment')
    json.dump(outj, open(rout, 'w'), indent=1)


if __name__ == '__main__':
    main()

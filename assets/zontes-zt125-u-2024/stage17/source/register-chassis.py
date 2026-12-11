"""Chassis-frame pose: fixed metric scale (from rim registration), robust point-to-surface ICP of SfM points onto
parts rigidly bolted to the frame (engine, frame/subframe, cooling pack, exhaust). Suspension-mounted parts are
excluded so stand/suspension state does not bias the body evaluation.
usage: register-chassis.py SPARSE MODEL.npz REG_RIMS.json OUT.json"""
import sys, json, numpy as np, pathlib, cv2
from scipy.spatial import cKDTree
from scipy.optimize import least_squares
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import load_rec, load_model, under
import importlib.util
spec = importlib.util.spec_from_file_location('rs', pathlib.Path(__file__).parent / 'register-sfm.py'); rs = importlib.util.module_from_spec(spec); spec.loader.exec_module(rs)
ROOTS = ['Engine and transmission', 'Tubular chassis and rear subframe', 'Cooling pack', 'BR_EXHAUST']
sparse, mfile, rin, outf = sys.argv[1:5]
rec, cams, _ = load_rec(sparse); m = load_model(mfile); reg = json.load(open(rin)); r0 = reg['model_to_sfm']
P = np.array([p.xyz for p in rec.points3D.values()]); err = np.array([p.error for p in rec.points3D.values()]); trk = np.array([p.track.length() for p in rec.points3D.values()])
P = P[(err < 1.5) & (trk >= 4)]
names = set()
for r in ROOTS: names |= set(under(m, r))
tri = np.isin(m['owner'], [m['names'].index(n) for n in names])
Q = rs.sample_surface(m['V'], m['F'][tri], 200000); T = cKDTree(Q)
s = r0['s']; x = np.r_[cv2.Rodrigues(np.array(r0['R']))[0].ravel(), r0['t']]
def to_model(z, X): R = cv2.Rodrigues(z[:3])[0]; return (X - z[3:6]) @ R / s
Pm = to_model(x, P); box = (Pm[:, 1] > -1.2) & (Pm[:, 1] < 0.1) & (Pm[:, 2] > 0.1) & (Pm[:, 2] < 0.9) & (np.abs(Pm[:, 0]) < 0.3)
Pb = P[box]
for gate, fs in ((0.04, 0.012), (0.02, 0.006), (0.012, 0.003)):
    d = T.query(to_model(x, Pb))[0]; sel = Pb[d < gate]
    sol = least_squares(lambda z: T.query(to_model(z, sel))[0], x, loss='cauchy', f_scale=fs, x_scale='jac', max_nfev=300); x = sol.x
    dd = T.query(to_model(x, sel))[0]; print('gate %.3f pts %d median %.2f mm' % (gate, len(sel), 1000 * np.median(dd)))
J = sol.jac; cov = np.linalg.pinv(J.T @ J) * np.median(dd) ** 2
R = cv2.Rodrigues(x[:3])[0]
dR = np.degrees(np.linalg.norm(cv2.Rodrigues(R @ np.array(r0['R']).T)[0])); dt = (x[3:6] - np.array(r0['t'])) / s
out = dict(reg); out.update(model_to_sfm=dict(s=s, R=R.tolist(), t=x[3:6].tolist()), method='chassis-rigid ICP (engine, frame, cooling, exhaust), scale from rims',
           chassis_icp=dict(points=int(len(sel)), median_mm=float(1000 * np.median(dd)), sd=np.sqrt(np.clip(np.diag(cov), 0, None)).tolist()),
           change_vs_rims=dict(rot_deg=float(dR), trans_m_sfm_frame=dt.tolist()))
json.dump(out, open(outf, 'w'), indent=1); print('rotation change vs rims %.2f deg' % dR, 'translation change (m)', np.round(dt, 4))

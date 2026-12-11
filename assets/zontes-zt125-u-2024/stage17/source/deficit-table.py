"""Summarise profile-deficit samples: top, front and rear silhouettes per station (mm). usage: deficit-table.py A.npz [B.npz]"""
import sys, json, numpy as np, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
CAM = json.load(open(ROOT.parent / 'studio-refinement/fit/cameras.json'))
def fwd(i):
    R = np.asarray(CAM['views'][str(int(i))]['rotation_rows']); return np.sign((np.array([0, -1, 0]) @ R.T)[0])
def extreme(A, kind):
    keep = []
    for i in np.unique(A[:, 0]):
        s = np.nonzero(A[:, 0] == i)[0]; u, v = A[s, 1], A[s, 2]
        if kind == 'top': o = np.lexsort((v, u)); key = u[o]
        else:
            sg = fwd(i) * (1 if kind == 'front' else -1); o = np.lexsort((-sg * u, v)); key = v[o]
        keep.extend(s[o][np.r_[True, key[1:] != key[:-1]]])
    return A[keep]
def table(A, kind, lo, hi, step):
    T = extreme(A, kind); c = 5 if kind == 'top' else 6; out = {}
    for x0 in np.arange(lo, hi, step):
        s = (T[:, c] >= x0) & (T[:, c] < x0 + step)
        if s.sum() >= 10: out[round(x0 + step / 2, 4)] = 1000 * np.median(T[s, 9])
    return out
runs = [np.load(f)['A'] for f in sys.argv[1:]]
for kind, lo, hi, st in (('top', -1.3, 0.4, 0.05), ('front', 0.5, 1.3, 0.05), ('rear', 0.55, 1.0, 0.05)):
    tabs = [table(A, kind, lo, hi, st) for A in runs]
    print(kind.upper(), '(mm, + = photo beyond model)')
    for k in sorted(set().union(*tabs)):
        print('  %+.3f ' % k + '  '.join('%+6.1f' % t[k] if k in t else '   -  ' for t in tabs))

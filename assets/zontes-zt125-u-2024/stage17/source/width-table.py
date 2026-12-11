"""Lateral (left/right) silhouette deficits by height in end-on views. usage: width-table.py MODEL_A.npz [MODEL_B.npz] -- views"""
import sys, subprocess, numpy as np, pathlib
here = pathlib.Path(__file__).parent; py = sys.executable
a = sys.argv[1:]; k = a.index('--'); models, views = a[:k], a[k + 1:]
tabs = []
for mf in models:
    out = str(pathlib.Path(mf).with_suffix('')) + '-endon.npz'
    subprocess.run([py, '-I', str(here / 'profile-deficit.py'), mf, out, *views], check=True, capture_output=True)
    A = np.load(out)['A']; names = list(np.load(out)['names'])
    T = {}
    for side, sg in (('L(+X)', 1), ('R(-X)', -1)):
        keep = []
        for i in np.unique(A[:, 0]):
            s = np.nonzero((A[:, 0] == i) & (np.sign(A[:, 4]) == sg))[0]
            # extreme laterally: max |x| per image row
            v = A[s, 2]; ax = np.abs(A[s, 4]); o = np.lexsort((-ax, v)); key = v[o]
            keep.extend(s[o][np.r_[True, key[1:] != key[:-1]]])
        B = A[keep]
        for z0 in np.arange(0.1, 1.15, 0.05):
            m = (B[:, 6] >= z0) & (B[:, 6] < z0 + .05)
            if m.sum() >= 6:
                own = B[m, 3].astype(int); top = max(set(own), key=list(own).count)
                T[(side, round(z0 + .025, 3))] = (1000 * np.median(B[m, 9]), names[top][:24], np.median(np.abs(B[m, 4])))
    tabs.append(T)
print('lateral deficit mm (+ = photo wider than model); |x| of model edge; dominant part')
for key in sorted(set().union(*tabs), key=lambda t: (t[0], t[1])):
    print('%s z %.3f ' % key + ' | '.join('%+6.1f |x| %.3f %s' % (t[key][0], t[key][2], t[key][1]) if key in t else '   -' for t in tabs))

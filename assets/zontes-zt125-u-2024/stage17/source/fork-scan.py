"""Fore-aft scans of fork sub-groups against image edges in calibrated SfM views.
Groups are shifted along +Y (rearward) in the model frame; score = mean truncated distance (px) of the group's
visible outline to Canny edges. usage: fork-scan.py SPARSE MODEL.npz REG.json OUT.json"""
import sys, json, numpy as np, pathlib, cv2
from scipy import ndimage as ndi
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import load_rec, load_model, raster
GROUPS = {'upper tubes+clamps': ('Upper fork barrel', 'Fork cap', 'Fork collar', 'Fork dust lip', 'Forged triple clamp'),
          'lower sliders': ('Chromed fork slider', 'Amber fork reflector', 'Reflector mount')}
sparse, mfile, regf, outf = sys.argv[1:5]
rec, cams, _ = load_rec(sparse); m = load_model(mfile); reg = json.load(open(regf))['model_to_sfm']
s, R, t = reg['s'], np.array(reg['R']), np.array(reg['t'])
imgdir = pathlib.Path(sparse).parents[1] / 'images'
res = {}
for gname, prefixes in GROUPS.items():
    gidx = np.array([i for i, n in enumerate(m['names']) if n.startswith(prefixes)])
    vsel = np.unique(m['F'][np.isin(m['owner'], gidx)])
    views = []
    for n in sorted(cams):
        c = cams[n].transformed(s, R, t)
        if abs(c.centre[0]) < 0.6 * np.linalg.norm(c.centre[:2] - [0, -0.7]): continue     # side-ish views only
        own, _ = raster(c, m['V'], m['F'], m['owner'])
        if np.isin(own, gidx).sum() < 2500: continue
        views.append((n, c))
    views = views[::max(1, len(views) // 20)]
    dts = {}
    for n, c in views:
        img = cv2.imread(str(imgdir / n), cv2.IMREAD_GRAYSCALE)
        dts[n] = ndi.distance_transform_edt(cv2.Canny(cv2.GaussianBlur(img, (0, 0), 1.2), 30, 80) == 0).astype('f')
    rows = []
    for dy in np.arange(-0.03, 0.0701, 0.01):
        V = m['V'].copy(); V[vsel] += [0, dy, 0]; sc = []
        for n, c in views:
            own, _ = raster(c, V, m['F'], m['owner']); g = np.isin(own, gidx)
            e = g & ~ndi.binary_erosion(g); vv, uu = np.nonzero(e)
            if len(vv) > 150: sc.append(np.minimum(dts[n][vv, uu], 10).mean())
        rows.append((round(float(dy), 3), float(np.mean(sc)), len(sc)))
        print(gname, 'dy %+.3f score %.3f (%d views)' % rows[-1], flush=True)
    res[gname] = dict(views=[v[0] for v in views], scan=rows, best_dy=min(rows, key=lambda r: r[1])[0])
json.dump(res, open(outf, 'w'), indent=1)

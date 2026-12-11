"""Steering-assembly pose search against image edges in calibrated SfM views (EICMA, rim-registered).

The fork group (BR_FORK_UPPER/LOWER parts excluding wheel-side parts) is rotated about the X axis through a pivot
by alpha (positive = top rearward) and translated by dy (positive = rearward). Score: mean truncated distance from
the group's visible outline pixels to Canny edges, over many views.
usage: fork-search.py SPARSE MODEL.npz REG.json OUT.json [nth]"""
import sys, json, numpy as np, pathlib, cv2
from scipy import ndimage as ndi
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import load_rec, load_model, raster, under

KEEP = ('Axle clamp', 'Front axle', 'Front caliper', 'Front brake hose', 'Front mudguard', 'Mudguard', 'Back mudguard', 'Rear splash tongue')


def main():
    sparse, mfile, regf, outf = sys.argv[1:5]; nth = int(sys.argv[5]) if len(sys.argv) > 5 else 6
    rec, cams, _ = load_rec(sparse); m = load_model(mfile); reg = json.load(open(regf))
    s, R, t = reg['model_to_sfm']['s'], np.array(reg['model_to_sfm']['R']), np.array(reg['model_to_sfm']['t'])
    imgdir = pathlib.Path(sparse).parents[1] / 'images'
    grp = [n for n in under(m, 'BR_FORK_UPPER') if n not in set(under(m, 'BR_FRONT_WHEEL')) and not n.startswith(KEEP)]
    gidx = np.array([m['names'].index(n) for n in grp])
    tri = np.isin(m['owner'], gidx); vsel = np.unique(m['F'][tri])
    pivot = np.array([0, -1.355, 0.2929])
    views = []
    for n in sorted(cams)[::nth]:
        c = cams[n].transformed(s, R, t)
        own, _ = raster(c, m['V'], m['F'], m['owner'])
        if np.isin(own, gidx).sum() < 3000: continue          # fork barely visible
        img = cv2.imread(str(imgdir / n), cv2.IMREAD_GRAYSCALE)
        e = cv2.Canny(cv2.GaussianBlur(img, (0, 0), 1.2), 30, 80)
        dt = ndi.distance_transform_edt(e == 0).astype('f')
        # occluders: everything that is not the group and not behind it - approximate with the full raster depth
        views.append((n, c, dt))
    print('views', len(views))

    def score(alpha, dy, dz=0.0):
        Rx = cv2.Rodrigues(np.array([-np.radians(alpha), 0, 0]))[0]
        V = m['V'].copy(); V[vsel] = (V[vsel] - pivot) @ Rx.T + pivot + [0, dy, dz]
        tot = [];
        for n, c, dt in views:
            own, _ = raster(c, V, m['F'], m['owner'])
            g = np.isin(own, gidx)
            edge = g & ~ndi.binary_erosion(g, iterations=1)
            vv, uu = np.nonzero(edge)
            if len(vv) < 200: continue
            tot.append(np.minimum(dt[vv, uu], 12).mean())
        return float(np.mean(tot)), len(tot)

    grid = []
    for alpha in np.arange(-1.0, 6.01, 1.0):
        for dy in np.arange(-0.01, 0.041, 0.01):
            sc, k = score(alpha, dy); grid.append((sc, alpha, dy)); print('alpha %+.1f dy %+.3f  score %.3f (%d)' % (alpha, dy, sc, k), flush=True)
    grid.sort(); b = grid[0]
    fine = []
    for alpha in np.arange(b[1] - 0.75, b[1] + 0.76, 0.25):
        for dy in np.arange(b[2] - 0.0075, b[2] + 0.0076, 0.0025):
            sc, k = score(alpha, dy); fine.append((sc, alpha, dy))
    fine.sort(); print('best', fine[:5])
    json.dump(dict(views=[v[0] for v in views], pivot=pivot.tolist(), coarse=grid, fine=fine[:20], best=dict(score=fine[0][0], alpha_deg=fine[0][1], dy_m=fine[0][2]),
                   baseline=dict(zip(('score', 'n'), score(0, 0)))), open(outf, 'w'), indent=1)


if __name__ == '__main__':
    main()

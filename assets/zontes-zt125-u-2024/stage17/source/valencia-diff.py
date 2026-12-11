"""Whole-bike discrepancy maps in the calibrated Valencia views (cheap triage). usage: python valencia-diff.py MODEL.npz OUTDIR frames..."""
import sys, json, ctypes, numpy as np, pathlib
from PIL import Image
from scipy import ndimage as ndi
sys.path.insert(0, str(pathlib.Path(__file__).parent)); from common import load_model, ROOT
SR = ROOT.parent / 'studio-refinement'
CAM = json.loads((SR / 'fit/cameras.json').read_text())
draw = ctypes.CDLL(str(ROOT / 'runtime/triangles.so')).draw
def cam(i):
    c = CAM['views'][str(i)]; return np.asarray(c['rotation_rows']), np.asarray(c['location']), CAM['focal_px'], np.asarray(c['principal_px'])
def raster(m, i):
    R, C, f, c = cam(i); a = (m['V'] - C) @ R.T; z = -a[:, 2]
    uv = a[:, :2] / z[:, None] * np.array([f, -f]) + c
    p = np.c_[uv, 1 / z].astype('f'); d = np.zeros((800, 1200), 'f'); o = np.zeros((800, 1200), 'i')
    ptr = lambda a: a.ctypes.data_as(ctypes.c_void_p); F = np.ascontiguousarray(m['F'], 'i'); own = np.ascontiguousarray(m['owner'] + 1, 'i')
    draw(ptr(p), ptr(F), ptr(own), len(F), 1200, 800, ptr(d), ptr(o)); return o - 1
m = load_model(sys.argv[1]); out = pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
mirrors = set()
for n in m['names']:
    x = n
    while x:
        if x == 'BR_MIRRORS': mirrors.add(m['names'].index(n)); break
        x = m['parents'].get(x)
rep = {}
for i in map(int, sys.argv[3:]):
    o = raster(m, i); r = o >= 0
    mk = np.array(Image.open(SR / f'fit/mask-{i:02}.png')).astype(bool)
    ph = np.array(Image.open(SR / 'local/rotation' / f'{i:02}.webp').convert('RGB')).astype('f')
    a = ph * .6 + 255 * .4
    a[mk & ~r] = a[mk & ~r] * .3 + np.array([0, 140, 255]) * .7      # photo only: model missing (blue)
    a[r & ~mk] = a[r & ~mk] * .3 + np.array([235, 30, 60]) * .7      # model only: extra (red)
    e = np.zeros_like(r); e[:-1] |= o[:-1] != o[1:]; e[:, :-1] |= o[:, :-1] != o[:, 1:]; a[e] = (40, 40, 40)
    Image.fromarray(a.astype('u1')).save(out / f'{i:02}.jpg', quality=90)
    extra = np.bincount(o[r & ~mk], minlength=len(m['names']))
    top = sorted([(int(extra[k]), m['names'][k]) for k in range(len(extra)) if extra[k] > 150 and k not in mirrors], reverse=True)[:8]
    lab, n = ndi.label(mk & ~r); sizes = np.bincount(lab.ravel())[1:]
    rep[i] = dict(iou=float((r & mk).sum() / (r | mk).sum()), extra_by_part=top, missing_blobs=[int(s) for s in sorted(sizes)[::-1][:6]])
(out / 'report.json').write_text(json.dumps(rep, indent=1)); print(json.dumps(rep, indent=0)[:3000])

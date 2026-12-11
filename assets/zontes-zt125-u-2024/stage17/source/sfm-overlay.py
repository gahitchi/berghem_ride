"""Overlay the model in registered SfM frames. usage: sfm-overlay.py SPARSE MODEL.npz REG.json OUTDIR names... [--scale 0.5]"""
import sys, json, numpy as np, pathlib, cv2
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import load_rec, load_model, raster, overlay, outline
a = sys.argv[1:]; sc = 0.5; mode = 'fill'
if '--outline' in a: a.remove('--outline'); mode = 'outline'
if '--scale' in a: i = a.index('--scale'); sc = float(a[i + 1]); del a[i:i + 2]
sparse, mfile, regf, outd = a[:4]; names = a[4:]
rec, cams, _ = load_rec(sparse); m = load_model(mfile); reg = json.load(open(regf))['model_to_sfm']
s, R, t = reg['s'], np.array(reg['R']), np.array(reg['t'])
out = pathlib.Path(outd); out.mkdir(parents=True, exist_ok=True)
imgdir = pathlib.Path(sparse).parents[1] / 'images'
for n in names:
    c = cams[n].transformed(s, R, t)          # camera in model frame
    own, _ = raster(c, m['V'], m['F'], m['owner'])
    img = cv2.imread(str(imgdir / n))
    ov = outline(img, own) if mode == 'outline' else overlay(img, own, alpha=0.35)
    cv2.imwrite(str(out / n), cv2.resize(ov, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA))
print('ok', len(names))

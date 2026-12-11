"""Sequential-video SfM with pycolmap (SIFT, sequential matching, incremental mapping). usage: python sfm.py WORKDIR [exhaustive]"""
import pycolmap, sys, pathlib, json
w = pathlib.Path(sys.argv[1]); db = w / 'database.db'; img = w / 'images'; out = w / 'sparse'; out.mkdir(exist_ok=True)
if db.exists(): db.unlink()
ro = pycolmap.ImageReaderOptions(); ro.camera_model = 'OPENCV'
if (w / 'masks').exists(): ro.mask_path = str(w / 'masks')
ext = pycolmap.FeatureExtractionOptions(); ext.max_image_size = 1920; ext.num_threads = 14
pycolmap.extract_features(db, img, camera_mode=pycolmap.CameraMode.SINGLE, reader_options=ro, extraction_options=ext)
if 'exhaustive' in sys.argv[2:]:
    pycolmap.match_exhaustive(db)
else:
    so = pycolmap.SequentialPairingOptions(); so.overlap = 12; so.loop_detection = False
    pycolmap.match_sequential(db, pairing_options=so)
recs = pycolmap.incremental_mapping(db, img, out)
rep = {}
for k, r in recs.items():
    rep[k] = dict(images=r.num_reg_images(), points=r.num_points3D(), mre=r.compute_mean_reprojection_error(), summary=r.summary())
    r.write(out / str(k))
(w / 'report.json').write_text(json.dumps(rep, indent=1))
print(json.dumps({k: {a: b for a, b in v.items() if a != 'summary'} for k, v in rep.items()}, indent=1))

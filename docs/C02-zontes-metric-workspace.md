# C02 — Metric reconstruction workspace and part references

The exact U model assembly breakdown is recorded in profiles/bikes/zontes-zt125-u-2024-assembly-reference.json, based on the U-specific 2021–2025 Motor-X exploded catalogue, not the distinct U1 catalogue. It links the 12 authoring groups to relevant drawing IDs; no copyrighted illustrations or part images copied. Exact year fitment, colors and geometry remain unresolved. The nominal tire radii derived from the size notation are front .2929 m and rear .3069 m (17-inch bead diameter .4318 m); these are guide envelopes, not actual unloaded measurements or loaded rolling radii. Rear brake disc sources differ 220/230 mm; retain both guides.

## Actual geometry workflow

Use Blender plus OpenCV rather than create a custom camera solver or pretend a guessed silhouette is an exact replica. The workspace creates empty mechanical authoring groups and separate visible metric guides; guides do not export as the bike. It can import sparse candidate landmarks reconstructed by the OpenCV tool. The current guide scene intentionally fails the full-asset exporter until actual meshes and approved mounting landmarks are authored.

The reconstruction tool accepts local calibrated camera intrinsics and distortion, independent measured noncoplanar metric controls in the motorcycle coordinate frame, and explicit landmark pixel observations in at least two views. Solve camera pose with solvePnP, reject poor control reprojection and planar controls, triangulate normalized rays using DLT, refine in distorted pixel space with OpenCV projectPoints Jacobians, reject weak intersection angles or large reprojection errors. Output all accepted and rejected candidates and provenance. No global fit to wheelbase, no inferred focal length, no claim of absolute metric accuracy from pixel residual. Source image SHA256 declarations identify reference images; tool does not read or authenticate image bytes. Actual image measurements, calibration, correspondence quality, and independent scale remain required.

Input structure (schematic only, not a usable measurement set):
```json
{"schema_version":1,"coordinate_frame":"BR_X_LEFT_Y_UP_Z_FORWARD_METRES","control_measurement_reference":"actual measured rig reference","controls_m":{"control_id":[0,0,0]},"views":[{"id":"left","image_sha256":"actual lowercase SHA256","image_size_px":[4000,3000],"camera_matrix":[[3000,0,2000],[0,3000,1500],[0,0,1]],"distortion":[0,0,0,0,0],"calibration_reference":"actual calibrated camera session","controls_px":{"control_id":[2000,1500]},"landmarks_px":{"BR_LEFT_GRIP":[1000,1200]}}]}
```
At least six noncoplanar known controls per view, at least two calibrated observations per independent landmark. Values in example are illustrative, not phone calibration. No source measurements supplied by project yet. Initial numerical budgets are engineering defaults, not accuracy certification.

```sh
# In an isolated environment with NumPy and OpenCV (4.x):
python3 tools/reconstruct-zontes-landmarks.py annotations.json --output output/landmarks.json
# Start an empty Blender scene before invoking the script:
blender -b --python-expr "import bpy; bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)" --python tools/prepare-zontes-workspace.py -- --output output/zt125u-workspace.blend --landmarks output/landmarks.json
```
Omit --landmarks to create only the guide workspace. Continue authoring meshes in Blender; export using previous export-zontes-replica.py. Do not copy reference geometry into asset groups as a substitute for reconstructed surfaces.

No factory CAD, photogrammetry captures, complete 3D model or actual geometry measurements acquired on this commit. No build, tests or Blender execution performed under MVP-first policy. Next meaningful input is manufacturer CAD/orthographic dimensioned drawings, or calibrated photographs of the actual stock motorcycle. Continue game integration independently while asset evidence is gathered.

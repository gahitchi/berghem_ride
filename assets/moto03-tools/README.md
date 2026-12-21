# Reconstruction 03 toolchain qualification

**The synthetic pipeline passed with CAD on GitHub Actions and the remaining stages on the Arch laptop.** Local CAD installation remains unverified because DNS was unavailable to the shell. No new motorcycle candidate was built. No production, physics, damage or environment data was changed.

[Rendered comparison](plate.jpg) · [Measurements and hashes](summary.json) · [Assembly contract](components.json) · [CAD receipt](cad.log.txt) · [Pinned CAD job](https://github.com/gahitchi/berghem_ride/actions/runs/50830615865/job/156876557963)

![Cycles and Eevee coupons, coatings and a withheld view before and after optimisation](plate.jpg)

## Reproduction on the owner laptop

Use the isolated worktree based on `motorcycle/reconstruction-02` at `5e41348`. These commands exercise the frozen CAD transfer and run the entire downstream pipeline. The archive stays local.

```bash
cd ~/BergamoRide/moto03-tools
bash tools/moto03/bootstrap.sh replay
bash tools/moto03/health.sh replay
bash tools/moto03/qualify.sh replay
```

For fresh CAD on a host with PyPI access or a populated uv cache, use the same commands without `replay`. The default fails if the kernel is missing. The [CAD workflow](../../.github/workflows/moto03-cad.yml) independently runs the kernel on pushes to this branch, checks mass properties, datums and tessellation, and uploads STEP, BREP, the portable mesh and package versions as `cad-coupons`. The original [transfer](cad.json.gz) is a 54 KiB compressed, source-checked fixture from the pinned job. Replay verifies its decompressed SHA-256 and the recorded hashes of the CAD program and lock before use. Replay alone cannot qualify changes to the kernel.

The bootstrap reuses the existing Godot, system Blender, Noto Sans, CPython, uv, micromamba and archive. It checks free space first. It installs missing Python sets in sibling cache environments and can restore COLMAP with the explicit Linux lock. No global pip writes. A new machine needs those host programs, the licensed local inputs and the same project layout. Overrides are `ARCHIVE`, `GODOT`, `COLMAP` and `VISION`. The latter selects an existing interpreter when no dedicated cache environment exists. See [paths](../../tools/moto03/env.sh).

Each invocation prints a fresh directory under ignored `output/moto03/`. The recorded run is `20261221T151425Z.uUh8`. Inspect `master.blend`, `rig2.glb`, `rig1.glb`, `components.json`, `*.collision.res`, `*.damage.res`, `history.json`, `archive-registration.png`, the individual PNGs, stage logs and `SHA256SUMS` there. Verify from the run directory with `sha256sum -c SHA256SUMS`. Preserve the directory with its receipt. Numerical agreement is the reproducibility criterion. STEP metadata, packed Blender paths, rendering and process statistics can vary between runs.

## What passed

All dimensions, densities, strengths of visual effects and joint travel in these fixtures are synthetic test inputs. None are Zontes specifications.

| Test | Result |
| --- | --- |
| [CAD solids](../../tools/moto03/cad.py) | 100 × 48 × 8 mm extruded plate, R6 vertical fillets, two Ø10 cuts at ±34 mm. A quarter-circle annular sweep has a 35 mm bend radius and 12 mm OD. A revolved and chamfered bushing and a circular section loft also passed volume checks. |
| Analytic and exchange checks | Plate 36,896.142 mm³, tube 2,720.310 mm³. Maximum absolute STEP volume residual 1.97 × 10⁻¹⁰ mm³, BREP residual zero at reported precision. Both reimports passed OCCT validity. STEP assembly retained both labels and positions. |
| Mass properties | Test densities 2,700 and 7,850 kg/m³ give 99.620 and 21.354 g. Positive principal inertias, centroids and full symmetric tensors are recorded in the component file. |
| Tessellation and transfer | Coarse to fine counts were 300 → 868 and 644 → 5,320. Largest coordinate discrepancy after Blender conversion was 0.0000052 mm. Mesh volume bias was under 0.27%. Mid-bend section radii were 4.500 and 6.000 mm, giving 1.500 mm wall. Hole centres remained ±34 mm. |
| [Panel](../../tools/moto03/fixture.py) | 8 sections of 11 controls, 70 editable quads, 1 mm solidify, 8.524 mm sampled crown, 0.00084 mm mirror discrepancy. Maximum absolute profile curvature 0.02572/mm at 1 mm spacing. Synthetic paired samples recovered 2.00 mm gap and 0.20 mm flush error. Shrinkwrapped marking clearance 0.271–0.349 mm at level 2. |
| Mesh checks | No open, inconsistent, degenerate or non-adjacent crossing faces reported on the CAD coupons or panel solids. An intentionally overlapping copy triggered BVH overlap. Analysis excludes incident faces from self-intersection counts. Closed containment without surface contact requires a separate inside test. |
| [Camera tests](../../tools/moto03/vision.py) | 63 image corners detected. Fourteen simulated distorted calibration views gave 0.0483 px RMS and 853.53 px focal length against 853.33 px. PnP RMS 0.0697 px. Undistorted two-view pycolmap triangulation and known-span scaling gave 0.0220 mm 3D RMS on 50 noisy synthetic points. |
| Archive | All eight [existing poses](../../tools/moto01/poses.json) and corresponding Scan 03 frames loaded. CPU COLMAP found 18,786 features and three verified image pairs. A known crop and resize gave 516 SIFT/RANSAC inliers and 0.139 px maximum coordinate error. The Bessone legacy registration has 17.55 px RMS over 12 old controls. |
| [Automatic fitting](../../tools/moto03/fit.py) | Starting at 84 × 56 × 12 mm, 11 SciPy function evaluations recovered 100.029 × 48.073 × 8.088 mm. Cost convergence stopped the run. The untouched fourth camera improved from 73.11% to 98.38% IoU, 13.36 to 0.607 px mean symmetric boundary distance and 25.25 to 0.317 px landmark RMS. GrabCut independently reached 99.04% IoU on a synthetic coloured background. |
| [Runtime](../../tools/moto03/verify.gd) | Godot 4.4.1 loaded nine identified nodes at both levels, 12,592 and 9,096 total triangles. Four texture slots resolved. Across six poses within ±20° the swivel reported zero residual at engine precision. Plate hit 7.999994 mm, open bore remained clear. The outlet stayed attached during tube separation. Panel and decal deflection moved 661 and 492 vertices with unchanged connectivity. |

### Panel reduction

The master has 18,464 triangles. The reduction changes only the panel subdivision level. The [comparison](../../tools/moto03/surfaces.py) queries vertices and polygon centres against the opposite BVH in both directions. These are sample maxima, with no continuous Hausdorff guarantee.

| GLB | Panel triangles | Samples | RMS mm | 95th percentile mm | Max mm |
| --- | ---: | ---: | ---: | ---: | ---: |
| rig2 | 4,752 | 23,220 | 0.0213 | 0.0470 | 0.0956 |
| rig1 | 1,256 | 19,724 | 0.0938 | 0.2088 | 0.3531 |

## Component and export contract

1. Edit individual Python solids in mm. Keep CAD bodies in local coordinates and give attachment frames stable names. Export STEP assembly and per-part STEP/BREP. Keep analytic mass properties separate from mesh estimates. `cad.json` contains part-local triangles, assembly positions and local mounts. Weld only coincident seams of the same solid.
2. Build the [Blender master](../../tools/moto03/fixture.py) using [mesh and curve helpers](../../tools/moto03/surfaces.py). The datum is the bracket lower face centre. CAD and Blender use +X left, −Y forward and +Z up. Blender uses metres. Put a joint origin on an empty parent and leave its child vertices local. The tube inherits the swivel and carries its outlet. Independent IDs survive export as node names and glTF extras.
3. [Generate materials](../../tools/moto03/finishes.py) with linear colour, roughness, metallic, bump, coat, transmission and emission controls. The strip shows flake paint, cast and machined aluminium, steel, rubber, textured and smooth plastic, vinyl, lens, lamp and marking. Use the three rectangular softboxes, perspective assembly and orthographic detail cameras for controlled comparisons. Geometry scoring uses alpha and projected landmarks independently of shading.
4. Bake the evaluated shell into a procedural front, back and rim layout. The UV checks require in-range coordinates and positive signed triangle areas. The three charts cover 83.06% of the square. Cycles baked 256² base colour, tangent normal, roughness and metallic maps. glTF packs roughness into G and metal into B. The exporter warned about multiple image samplers, which use matching settings. The test checks embedded channel values and Godot material slots. The procedural clearcoat, transparent and luminous swatches are studio evaluations. Headless checks do not establish device appearance.
5. [Validate both GLBs](../../tools/moto03/contract.py) and generate a matching sidecar. Each component has a stable ID, name, parent, local translation in mm, XYZW rotation, provenance and confidence. Dimensions, material, COM in mm, mass in kg, inertia at COM in local kg·m², mounts, joint axis, travel, collision and damage links apply by component. Unknown uncertainty stays null. Store the source and artifact hashes with every generation. The glTF/Godot mapping is `(x,z,-y)/1000` from mm. Apply it once. These tests cover identity rest rotations and a moving axis. Arbitrary rest orientations still need examples.
6. Generate static concave collision shapes separately for the plate, tube and shell. Verify by reloading shape resources and casting rays. Coarse damage samples retain region association by ID. The 2 mm peak test displacement generates geometry-only resources. A real deformation renderer must update shading frames. Dynamic convex proxies, collision through full joint travel, joint forces, stress, fracture energy and crash response remain outside this qualification.

## Fitting and evidence discipline

`vision.photo` reads a full gate. The archived EICMA frames already have square-pixel correction. Apply lens correction once on raw images. Archive camera translations are in metres. `fit.reference` converts the projection for a model in mm and accepts a reviewed mask and corresponding XY annotations. Pass training views only to `optimize`. Its callback returns parameterised vertices, indexed faces and landmarks. Validate the returned parameters against independent views using `silhouette` and `compare`.

The test varies a tessellated envelope along three axes. It does not infer a feature history. The robust objective uses continuous outer support distances and landmark residuals. Every evaluation also rasterises the triangles for overlap. Internal boundaries need explicit landmarks or separate masks. The fourth Cycles view is withheld from optimisation. The archive checks exercise ingestion and existing registration only. No unseen real-world dimensional accuracy follows from the synthetic tests. Register perspective and stance first, mask occlusions, and keep shadows, reflections and graphics out of physical edge constraints. Use symmetry only on known symmetric components.

## Environment, provenance and cost

- [CAD lock](../../tools/moto03/cad.txt) comes from an isolated Python 3.12.13 environment. [build123d 0.10.0](https://github.com/gumyr/build123d/blob/v0.10.0/pyproject.toml) uses [cadquery-ocp 7.8.1.1.post1](https://pypi.org/project/cadquery-ocp/7.8.1.1.post1/) as its binding. The package metadata excludes Python 3.14. CAD passed without adding CadQuery or FreeCAD. The dependency set includes the transitive nanocct wheel. No external framework source was vendored.
- Reused Python 3.14.10, [vision pins](../../tools/moto03/vision.txt), 345 MiB reconstruction venv and the existing MIT-licensed trimesh 4.11.1 cache. [COLMAP lock](../../tools/moto03/colmap.lock) records installed conda-forge files and SHA-256 values for micromamba 2.10.0. The COLMAP prefix occupies about 4.6 GiB and uses the existing 4.2.1 CUDA build on CPU. Existing photos remain in `../assets/zontes-zt125-u-2024/scan03/references`. Only hashes, pose links and residuals ship. No new rights are inferred.
- System Blender 5.3.1 build `6dba84d904e6`, Godot `4.4.1.stable.official.49a5bc7b6` checked by binary hash, uv 0.14.0, Noto Sans Bold and the existing headless launch conventions. No external executable service was opened. The Blender Lab MCP setup record documents missing live access. A loopback socket probe returned EPERM here. Direct Python handled all required operations.
- On the i7-13620H, 16 logical CPUs, about 15 GiB RAM and 27 GiB free disk, the replay stages totalled 16.589 s excluding report writing. Blender used 10.906 s wall, 74.11 CPU seconds, 680% CPU and 2,320,256 KiB peak RSS. The run occupied 8.6 MiB and the new local cache about 6.2 MiB. The pinned Ubuntu CAD environment used 1.4 GiB, 3.11 s wall, 122% CPU and 727,768 KiB peak RSS for the test. Installation time is excluded. Resource figures are per-stage Linux child statistics.
- The RTX 4050 Laptop GPU and 620.85.02 kernel driver were visible in procfs. No GPU device nodes were exposed and NVIDIA-SMI failed. The stated 6 GB budget could not be queried or profiled. Cycles used CPU and Eevee used surfaceless software OpenGL. No CUDA, PyTorch or nvdiffrast benchmark was possible. The CPU fit stage took 0.74 s including startup and segmentation. Require equal held-out accuracy, lower end-to-end time and measured memory headroom before adopting a GPU path.
- The optional Blender MeshOptimizer bridge was missing. xatlas was unavailable. Native selective subdivision and the deterministic UV charts passed for this shell. General-purpose decimation and arbitrary atlas packing remain untested. A supplementary Sculta pipe probe reported a watertight 12 mm OD, 9 mm bore and 35 mm length. It is independent of the required pipeline.

Reconstruction 01 and 02 manifests were rechecked. Their branch tips, Physics 03, Damage 01B and the existing environment branches remain unchanged. The next design decision should address reference quality and part-specific tolerances before any candidate work.

# Zontes ZT125-U • Cycle 02

[Studio](studio.jpg) · [Six views](views.jpg) · [Assembly and cockpit](assembly.jpg) · [Bodywork comparisons](bodywork.jpg) · [Component comparisons](details.jpg) · [Clay](clay.jpg) · [Wire cages](cages.jpg) · [Reflection lines](reflections.jpg)

This is the isolated visual candidate on `motorcycle/reconstruction-02`. Cycle 01, the production motorcycle, environment, physics and audio are unchanged. Visual approval is pending.

## Inspection

Run each command separately from the checkout. The packed Blender master opens in solid texture shading. Use F12 for the Cycles camera or switch to Rendered shading for the finishes. To inspect a control net, select a panel, enable overlays with the viewport overlay button, then enter Edit Mode. The separate Godot viewer loads the GLB directly. Use 1–5 for cameras, Space to articulate and H to hide the legend.

```bash
cd ~/BergamoRide/repo
PATH=/usr/bin:/bin blender assets/moto02/ZT125-U.blend
../toolchain/Godot_v4.4.1-stable_linux.x86_64 --path game --resolution 1600x900 --script ../tools/moto02/review.gd
```

## Surface review

The two columns of each matched comparison use the same camera, lighting and framing. The stripe test uses the reflected view vector on isolated skins. The wire sheet shows unsubdivided cages against the evaluated surfaces. Retained parts appear in clay.

- The tank sides and spine, radiator blades, belly, seat cushions, strap, tail skins, valances and carrier use new section curves and quad strips. The [construction script](../../tools/moto02/skin.py) keeps editable subdivision and return modifiers on the master. The broad ripples on the old shoulder and visor are gone in the stripe views. Tight lines remain at the folded edges, knee transition and corners.
- The six new UV layouts use side elevation in millimetres. [Original paint masks](../../tools/moto02/graphics.py) register the numerals, tapered tail flashes and full belly wordmark independently on each side. The curved ends foreshorten in oblique views. The small side badge, ABS and duct markings retain their earlier maps.
- The mask has a channelled visor, separate cheek surfaces and a pair of metallised bowls behind convex covers. Rounded shells, rims, boots and separate glass replace the faceted mirrors. The clutch and alternator use turned profiles with cast webs and recessed hardware. The hanging bolt and washer below each tail panel moved to the hanger. The revised materials separate coated paint, moulded polymers, vinyl, alloy and optics.

The [archived EICMA camera poses](../../tools/moto01/poses.json) guide the side, front and rear comparisons. In the local overlays cyan traces the rendered silhouette and amber marks internal edges. Photographs stay in the local archive. Open `output/moto02/register-side.jpg` and `output/moto02/register-detail.jpg` on the owner laptop. The side views line up best at the knee, tank graphics and duct. Pillion curvature, visor depth, mirror attitude, the plate support and lower spoiler still differ across views. Steering, perspective and unloaded stance account for some uncertainty. Exact panel radii, gaps, optics and finish values remain estimates. Some tight junctions at the shoulder insert, lamp trims and tail liner need close inspection. The controls, wheels, exhaust and much of the running gear carry over.

## Verification and limits

The [Italian specification record](../../profiles/bikes/zontes-zt125-u-2024-italian-manual.json) gives a 1,355 mm wheelbase, 845 mm width, 2,000 mm length, 790 mm seat and 185 mm clearance. At rest the candidate measures 1,355 mm between axles, 845 mm across, 1,998.1 mm long and 790.8 mm to the seat at station 450. The collector pressing sits at 187.9 mm. Overall height with mirrors is 1,226.8 mm. The convention for the documented 1,105 mm height is unresolved.

The [GLB](ZT125-U.glb) uses at most two subdivision levels on rebuilt panels and keeps them out of the triangle reduction pass. [Export metrics](metrics.json) count evaluated geometry at export settings. The GLB has 646,299 triangles in 49 meshes and 211 surfaces with 15 embedded images. All 54 non-mesh nodes preserve the original parents and transforms. The [Godot 4.4.1 headless check](pivot-check.txt) exercised wheel, fork, steering and swingarm motion. GLB finishes were reviewed by reimport in Blender. Godot lighting, device performance, hose deformation and full-travel clearances remain unqualified. The GLB approximates refractive covers with alpha blending. The optional MeshOptimizer bridge was unavailable.

## Reproduction

Run `sha256sum -c assets/moto02/SHA256SUMS` to verify the delivered outputs. The [rebuild script](../../tools/moto02/rebuild.sh) uses Blender 5.3.1, the [Cycle 01 master and camera inputs](inputs.sha256), Python with Pillow, Noto Sans and the pinned Godot binary. Run `bash tools/moto02/rebuild.sh build` for the packed model and export. Running without arguments also regenerates all comparisons, including photographic overlays using the existing local archive at `../assets/zontes-zt125-u-2024/scan03/references`.

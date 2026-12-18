# Zontes ZT125-U • Cycle 01

**Visual review candidate** on `motorcycle/reconstruction-01`, based on `336ba25`. The current bike, ride scene, physics, audio and world remain unchanged.

[Studio](studio.jpg) · [Six views](views.jpg) · [Cockpit and component details](details.jpg) · [Scan 02 versus Cycle 01](changes.jpg) · [Model metrics](metrics.json)

## Inspect on the owner laptop

Run these commands separately from the checkout. Blender opens the packed master. F12 renders the assembled model. The Godot script loads the GLB directly outside the production asset tree.

```bash
cd ~/BergamoRide/repo
PATH=/usr/bin:/bin blender assets/moto01/ZT125-U.blend
../toolchain/Godot_v4.4.1-stable_linux.x86_64 --path game --resolution 1600x900 --script ../tools/moto01/review.gd
xdg-open output/moto01/reference-body.jpg
xdg-open output/moto01/reference-detail.jpg
```

Godot keys 1–5 select three-quarter, right, front, rear and rider views. Drag to orbit, scroll to zoom, press Space to exercise pivots, H to hide the legend and Escape to quit. The LCD uses the existing vector controller with synthetic values. Blender shows a static neutral display. The eye point is illustrative.

## Evidence and dimensions

The [Italian manual record](../../profiles/bikes/zontes-zt125-u-2024-italian-manual.json) sets the datums. The [Portuguese LCD manual](https://zontes.motor7.pt/wp-content/uploads/2023/08/manual-125u-lcd-pt.pdf) corroborates the model family. The [Italian May 2024 delivery](https://www.motobessone.com/zontes-zt-125-u-blu-disponibile/), [ExpoMoto walkaround](https://www.youtube.com/watch?v=WSiaY-DBZBc), archived Valencia turntable and [125U parts catalogue](https://recambiooriginalzontes.com/pages/125u) guide visible shapes and component separation. Photographs stay in the local review archive. Rendered graphics use project-authored artwork.

The rear contact is the origin. Blender uses metres, +X left, −Y forward and +Z up. Godot uses +X left, +Z forward and +Y up.

| Dimension | Manual | Candidate at rest |
|---|---:|---:|
| Axle spacing | 1,355 mm | 1,355 mm |
| Length | 2,000 mm | 1,991.9 mm |
| Width | 845 mm | 845 mm |
| Height | 1,105 mm | 1,229.1 mm including mirrors |
| Rider seat | 790 mm | 790 mm marker, 794.3 mm skin at 450 mm forward |
| Clearance | 185 mm | 187.9 mm at collector pressing |
| Front / rear tyres | 110/70-17, 130/70-17 | 110 / 130 mm nominal carcasses, 292.9 / 306.9 mm nominal radii |

Height measurement convention, tyre loading and exact seat station remain unresolved. The dimensions above describe the unloaded digital assembly. No VIN-specific survey was available.

## What changed

- Scan 02 supplied the calibrated exterior envelope through Scan 04's spline-fitted shoulder, saddle and tail repairs. Retained the frame, cast wheels, drilled rotors, fork, final drive, underbody exhaust, radiator and separate mounting hierarchy. No new dense solve. The earlier Valencia reconstruction provides useful skin coverage while reflective optics, moving steering and thin cables need direct modelling.
- Used original vector redraws on the registered UVs. Rebuilt directional tread with swept sections, added a caliper outer casting, clutch webs and actuator, revised the visor finish, and added signal dividers. Retained the inherited tank outline, panel returns and separate pads.
- Replaced the blank LCD and generic grip ribs. Added a four-bolt bridge, shaped levers, switch faces, sight glass, reservoir cap and cable loops. The existing LCD logic approximates the rectangular family. Exact icon masks, switch legends, redline segmentation and backlight colour remain provisional.

## Visual findings and limits

The [camera data](../../tools/moto01/poses.json) reproduces the earlier registrations. The local sheets pair eight undistorted views with common crops. The delivery bike lacks mirrors. The show bike differs in stance, steering and plate. Profile wheel placement and tank-to-seat progression track the photos. The head-on mask still reads flatter and darker, the mirrors and stalk mounts look more angular, and the rear plate carrier and under-tail need further contour work. The EICMA right-side detail shows more exposed hardware, a brighter clutch casting and a smaller-looking outlet. Tread pitch, cable paths, graphics edges, vinyl and paint response are visual estimates. The LCD close-up now shows the two indicator columns and angled gauges. Lighting and specular highlights vary substantially between sources.

The GLB reduces 761,031 source triangles to 547,223, grouped into 49 meshes and 201 surfaces. Fifteen images would use about 66 MiB as RGBA8 with mipmaps. Geometry buffers occupy about 15 MiB in glTF. No GPU memory or frame-time measurement was possible. The master has 882 visible geometry objects and packed images. The export batches rigid siblings and keeps articulation parents. The demo exercises steering, wheel rotation, fork, swingarm and throttle. Flexible hose and chain deformation, animated lighting, full travel clearance, rider contact, live telemetry and mobile performance remain unqualified.

Godot 4.4.1 imported the real file and passed [rest and pose checks](pivot-check.txt) and a headless viewer startup. X11 could not bind a display in the sandbox. GLB graphics were inspected in a Blender round trip after fixing the active UV layer. The optional MeshOptimizer bridge was unavailable. The exported GLB uses standard uncompressed geometry.

## Reproduction

`sha256sum -c assets/moto01/SHA256SUMS` verifies the outputs. The packed files suffice for inspection. Rebuilding with `bash tools/moto01/rebuild.sh` uses Blender 5.3.1, Python with Pillow, Noto Sans Bold, the pinned Godot executable and the existing local archive at `../assets/zontes-zt125-u-2024`. See [input hashes](inputs.sha256) for the geometry and artwork. Rebuild regenerates the candidate and review images. Local logs and comparison photographs are under `output/moto01`.

# Godot brake candidate admission fixture

Owner terminal reported the Sculta/Blender brake envelope generation pass at repo/output/zontes-brakes-01 on the Arch laptop. Detailed receipt and meshes are still needed to independently confirm the result. The initial cylinder toolchain receipt remains separate.

Use the existing project clone and output directory (no extra directories):

    cd "$HOME/BergamoRide/repo"
    godot --headless --path game --script res://qualify_zontes_brake_assets.gd -- "$PWD/output/zontes-brakes-01"

Godot 4.4 GLTFDocument supports runtime GLB import from bytes; reuse built-in MIT engine API rather than a new parser or importer. See https://docs.godotengine.org/en/4.4/classes/class_gltfdocument.html . Checks passed Blender receipt, matches SHA-256 on all four actual buffers, requires GLB header and embedded resources, checks exactly one plain visual mesh, metric AABB and centered Y-axis wheel geometry, and verifies rigid wheel parent transform. Receipt written alongside original qualification; existing receipt never intentionally overwritten. No native build needed for this script itself; project may log missing optional GDExtension if native library not built.

Khronos glTF-Validator (https://github.com/KhronosGroup/glTF-Validator) remains complementary full format-validation candidate; this gate is not a full validator, authentication check, or sandbox. Only use trusted local generated assets. No runtime scene changes or OEM fitment claim. Owner terminal reported GODOT_BRAKE_ASSETS pass using verified 4.4.1.stable.official.49a5bc7b6 on 2026-12-10; detailed JSON and GLBs not yet independently reviewed. The 45 mm fixture mount offset is not an OEM measurement. New root policy in AGENTS.md applies to Codex and local tasks; normal system packages and global settings remain outside project root.

## Preview integration

The shared importer is reused by both qualification and the optional candidate viewer. Append --brake-assets=/absolute/path/to/output/zontes-brakes-01 to the existing road-preview and powertrain-candidate launch flags. Both receipts must match and the original GLBs are rehashed and rechecked at load; no flag means unchanged procedural discs. Explicit requested invalid assets fail rather than silently falling back. Only the rotating visual rotor is replaced; offsets, hubs, spokes and calipers remain provisional. No force or physics changes. New integration not yet executed.

Run the independent visual integration fixture using the pinned binary:

    "$HOME/BergamoRide/toolchain/Godot_v4.4.1-stable_linux.x86_64" --headless --path game --script res://qualify_zontes_brake_preview.gd -- "$PWD/output/zontes-brakes-01"

No new directories or assets are created. The fixture checks actual BikeVisual mounting and procedural default without native physics.

## Presentation compile regression

Owner run on 1a8c5cf failed before geometry attachment: zontes_lcd.gd:260 inferred a type from Variant-valued dictionary lookups. Explicit bool predicates and a typed local fix that source error, leaving warning conditions unchanged for boolean inputs. Other dependent scripts reviewed for the same inference pattern. No new asset generation needed. Use the pinned-engine presentation runner from the existing checkout:

    python3 tools/qualify_zontes_presentation.py output/zontes-brakes-01

It checks parsing of the LCD, visual and viewer dependency trees, runs warnings and preview fixtures only after clean parses, and rejects engine errors even if exit code is zero. It retains a fresh timestamped receipt inside the existing output directory. New runner and corrected GDScript not yet executed on owner hardware. No new dependencies or physics changes.

## Local qualification checkpoint

Owner terminal at 5c9a6ad on pinned Godot 4.4.1 on 2026-12-10: six parse checks, warning logic, and actual BikeVisual brake attachment passed. PRESENTATION_GATE pass; raw receipt retained locally at output/zontes-brakes-01/presentation-20261210T205542929127Z.json. Raw file not independently received here. No road or physics qualification implied.

## Tyre envelope candidate

New candidate-only indexed Godot SurfaceTool tyre geometry uses documented 110/70-17 and 130/70-17 nominal widths and radii, corroborated 3.00 and 3.50 inch bead-seat widths; see wheel evidence profile. A closed elliptic section through bead seats replaces generic toruses. Rim outer width is a provisional bead width plus 10 mm, not an OEM spec. No tread, true rim profile or tyre deformation inferred. Synthetic comparison unchanged; physics untouched. Reuse built-in MIT Godot SurfaceTool (https://docs.godotengine.org/en/4.4/classes/class_surfacetool.html); no third-party mesh dependency. Existing Sculta remains appropriate for detailed rims. New standalone geometry gate checks metric AABB, indexed edge incidence/winding, unit normals, crown orientation and bead locations and is included in consolidated presentation runner. New implementation not yet executed.

## Tyre gate ordering regression

Owner terminal at dd3848d on 4.4.1: seven parse checks, warning and brake preview passed; tyre geometry dimensions, counts, topology and unit normals passed, fixed-index crown and negative bead probes failed for both tyres. Original failed receipt retained: presentation-20261210T205820534464Z.json. Upstream pinned Godot source (https://github.com/godotengine/godot/blob/4.4.1-stable/scene/resources/surface_tool.cpp) shows generate_normals() calls deindex() and index(); index() assigns indices in triangle encounter order. Plane's default clockwise normal confirmed in https://github.com/godotengine/godot/blob/4.4.1-stable/core/math/plane.h. Independent double-precision numerical reconstruction of the current generator and Godot's indexing/normal accumulation found old probe 16 maps to original vertex 8 (sidewall), and old probe 32 maps to original vertex 16 (crown), not the intended bead. Front/rear clockwise volumes 0.01113447/0.01594248 m3; 128 crown vertices each, minimum radial crown normal dot ~1, minimum corner/face dot .93687/.93925. This is a mathematical reproduction, not engine execution. Fix only qualifier: locate all 128 vertices on each physical ring, require outward crown normals, positive clockwise volume and face/corner normal agreement. No geometry change or relaxation of dimension, topology or normal thresholds. Retest pending on pinned Godot. No new dependencies.

Owner retest of 255ba66 failed at parse line 52 (one missing closing parenthesis in nested minf). Split the expression into three sequential minima; equivalent to minimum over all three corner normals and the running minimum. Static delimiter audit reproduces old imbalance and passes corrected entire script; not a Godot parse or runtime execution. Preserve failed receipt presentation-20261210T210143544962Z.json. No mesh changes or threshold relaxation.

## Tyre qualification passed / rim candidate

Owner terminal at 659163b on 4.4.1: all ten presentation checks passed. Both tyres 4224 vertices, 8448 triangles; full 128 crown and two 128 bead rings; min crown dot 0.99999988079071, min corner dot .936851859/.939231038, volumes .0111344695607/.01594248183375 m3. Receipt presentation-20261210T210708042876Z.json retained locally; raw JSON not independently inspected. Nominal visual geometry only.

Spanish 125U catalogue lists a different front rim part (1094200-026000) from earlier OEM fitment (1091200-032000), same 3.00x17. Rear 1091200-023000 corroborated. Earlier U service manual lists 60-tooth ABS ring 1274200-058000 at both axles, not a verified 2024 BOM. Evidence retained rather than fabricating exact casting/slot geometry. Candidate rim now uses a revolved closed bead seat/drop-well profile; 128 radial samples, 14 section vertices, dimensions sourced only for bead seats. Flange heights, well depth, material shading and inner radius are engineering visualization assumptions. Existing provisional hub and spokes remain unchanged; no OEM fit, spoke, caliper, or ABS geometry admission. Reuse Godot SurfaceTool MIT API and proven clockwise convention; Sculta/Blender retained for later non-axisymmetric casting. No new dependency. Consolidated runner adds rim parse/runtime checks; unexecuted here. All output under existing project root.

## Rim gate passed / batch development cadence

Owner terminal at 12e98f4: all 12 presentation checks passed on Godot 4.4.1. Front/rear rim bounds 0.4518 x 0.0862/0.0989 x 0.4518 m; 128 vertices on each bead ring; clockwise volumes .00111182389158/.0011921468296 m3. Local receipt presentation-20261210T210950322838Z.json; raw receipt not independently inspected. Owner requests no further small-piece manual test interruptions. AGENTS.md now specifies milestone-batched qualification, without removing existing gates.

Candidate-only rotating hub and 60-slot ABS ring implemented. Earlier U service manual https://www.manualslib.com/manual/2149168/Zontes-Zt125-U.html corroborates tooth count on both axles but does not establish exact 2024 geometry. Original polar-grid mesh has actual holes; ring size, placement, slot duty and thickness assumed. Stepped hub and axle caps provisional. Existing spokes and disc options retained. No wheel-speed or brake-control changes. Open-source sweep: built-in Godot SurfaceTool remains suitable; reviewed https://docs.godotengine.org/en/4.4/classes/class_multimesh.html for future repeated component batching, no new dependency or optimization pass. No individual owner test requested. Next qualification is larger assembly or playable integration checkpoint. New geometry unexecuted in Godot.
Independent polar-grid topology calculation: 1920 used vertices, 4080 triangles, Euler -120 (annulus plus 60 through holes), positive clockwise volume 0.000011364983877346082 m3 and every undirected edge twice with opposite direction. Not a Godot test.
